"""LLM labelling of guest voices with Claude, as an alternative to the rule-based nlp.py.

Each voice gets: sentiment (Positive / Neutral / Negative), a score in [-1, 1], the resort
themes it mentions with a tone per theme, and an intent. Voices are sent in groups of
GROUP_SIZE per request through the Message Batches API (50% cheaper than live calls),
with a JSON schema so every answer parses. Answers are cached in a JSONL file, so a re-run
only pays for voices that are not labelled yet.

Credentials: ANTHROPIC_API_KEY in the environment or .env, or `ant auth login`.
"""
from __future__ import annotations

import copy
import json
import os
import pickle
import time
from pathlib import Path

import pandas as pd

from . import nlp

MODEL = os.environ.get("LACABANA_LLM_MODEL", "claude-opus-5-5")
EFFORT = "low"              # classification: low effort is enough and keeps cost down
GROUP_SIZE = 25             # voices per request
MAX_TOKENS = 16000
PRICE_PER_MTOK = {"claude-opus-5-5": (4.00, 20.00), "claude-sonnet-5-5": (2.00, 10.00),
                  "claude-haiku-5-5": (0.10, 0.50)}

SENTIMENTS = ["Positive", "Neutral", "Negative"]
THEMES = list(nlp.THEMES)
INTENTS = ["Praise / feedback", "Complaint", "Booking enquiry", "Price enquiry", "Location enquiry",
           "Other question", "Emoji reaction", "Tag a friend"]

SYSTEM = f"""You label guest feedback for La Cabana Beach & Spa, a beach resort in Ashwem, North Goa, India.
The feedback comes from Google reviews (with a 1-5 star rating) and from Instagram and Facebook comments
on the resort's posts and reels. Text can be English, Hindi, Hinglish (Hindi in Latin letters), emoji or a mix.

For every item return:
- sentiment: the guest's overall feeling about the resort or the post: Positive, Neutral or Negative.
  Judge it from the text. If there is no text, use the star rating (4-5 Positive, 3 Neutral, 1-2 Negative).
  Questions and enquiries with no opinion are Neutral. Mixed reviews: choose what dominates.
- score: a number from -1 (very negative) to 1 (very positive); 0 for no opinion.
- themes: every resort theme the item talks about, each with the tone used for that theme
  (Positive, Neutral or Negative). Only themes from this list, and only when the text really talks about it:
{chr(10).join(f"  * {t}: e.g. {', '.join(w for w in nlp.THEMES[t][:8])}" for t in THEMES)}
  An empty list is fine.
- intent: the main purpose of the item, one of:
  * Praise / feedback: an opinion or experience (positive, mixed or neutral)
  * Complaint: mainly negative feedback or a problem
  * Booking enquiry: asks to book, for availability, contact details, a number or the booking process
  * Price enquiry: asks about prices, rates, tariffs or packages
  * Location enquiry: asks where the place is or its name
  * Other question: any other question
  * Emoji reaction: only emoji or symbols
  * Tag a friend: only @mentions of other people
Return exactly one result per input item, with the same id."""

SCHEMA = {
    "type": "object",
    "properties": {
        "results": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "sentiment": {"type": "string", "enum": SENTIMENTS},
                    "score": {"type": "number"},
                    "themes": {"type": "array", "items": {
                        "type": "object",
                        "properties": {"theme": {"type": "string", "enum": THEMES},
                                       "tone": {"type": "string", "enum": SENTIMENTS}},
                        "required": ["theme", "tone"], "additionalProperties": False}},
                    "intent": {"type": "string", "enum": INTENTS},
                },
                "required": ["id", "sentiment", "score", "themes", "intent"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["results"],
    "additionalProperties": False,
}


# ------------------------------------------------------------------ requests
def items_for(v: pd.DataFrame) -> list[dict]:
    """The voices to label: guest voices only (resort replies are not feedback)."""
    g = v[v.role == "Guest"]
    out = []
    for r in g.itertuples(index=False):
        item = {"id": r.id, "platform": r.platform, "text": r.text}
        if r.rating == r.rating and r.rating is not None:
            item["stars"] = int(r.rating)
        out.append(item)
    return out


def _params(group: list[dict]) -> dict:
    return dict(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": "Label these items:\n" +
                   "\n".join(json.dumps(it, ensure_ascii=False) for it in group)}],
    )


def groups(items: list[dict], size: int = GROUP_SIZE) -> list[list[dict]]:
    return [items[i:i + size] for i in range(0, len(items), size)]


def estimate_cost(items: list[dict], batch: bool = True) -> dict:
    """Rough cost before spending: ~4 characters per token; output ~45 tokens per item plus thinking."""
    n_req = len(groups(items))
    sys_tok = len(SYSTEM) / 4
    in_tok = sum(len(json.dumps(i, ensure_ascii=False)) for i in items) / 4 + n_req * (sys_tok + 20)
    out_tok = len(items) * 45 + n_req * 400
    p_in, p_out = PRICE_PER_MTOK.get(MODEL, (4.0, 20.0))
    usd = (in_tok * p_in + out_tok * p_out) / 1e6 * (0.5 if batch else 1.0)
    return {"items": len(items), "requests": n_req, "input_tokens": int(in_tok), "output_tokens": int(out_tok),
            "model": MODEL, "usd_estimate": round(usd, 2), "batch_discount": batch}


# --------------------------------------------------------------------- cache
def load_cache(path: Path) -> dict[str, dict]:
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                if rec.get("model") == MODEL:
                    out[rec["id"]] = rec
    return out


def _append_cache(path: Path, recs: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        for r in recs:
            fh.write(json.dumps({**r, "model": MODEL}, ensure_ascii=False) + "\n")


def _parse(message, wanted: set[str]) -> list[dict]:
    if message.stop_reason != "end_turn":
        return []          # refusal or max_tokens: these ids are retried on the next run
    text = next((b.text for b in message.content if b.type == "text"), "")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    return [r for r in data.get("results", []) if r.get("id") in wanted]


# ---------------------------------------------------------------------- runs
def label_batch(items: list[dict], cache_path: Path, client=None, poll_seconds: int = 30) -> dict[str, dict]:
    """Label every item not yet in the cache with one Message Batch. Blocks until it ends."""
    import anthropic
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    client = client or anthropic.Anthropic()
    done = load_cache(cache_path)
    todo = [i for i in items if i["id"] not in done]
    if not todo:
        print(f"All {len(items):,} items already labelled (cache: {cache_path.name}).")
        return done
    gs = groups(todo)
    by_cid = {f"g{k:05d}": g for k, g in enumerate(gs)}
    batch = client.messages.batches.create(requests=[
        Request(custom_id=cid, params=MessageCreateParamsNonStreaming(**_params(g))) for cid, g in by_cid.items()])
    print(f"Submitted batch {batch.id}: {len(todo):,} items in {len(gs)} requests. Waiting…")
    while True:
        batch = client.messages.batches.retrieve(batch.id)
        if batch.processing_status == "ended":
            break
        c = batch.request_counts
        print(f"  {time.strftime('%H:%M:%S')} processing {c.processing}, done {c.succeeded}, errored {c.errored}")
        time.sleep(poll_seconds)
    got, failed = 0, 0
    for res in client.messages.batches.results(batch.id):
        group = by_cid.get(res.custom_id, [])
        if res.result.type != "succeeded":
            failed += len(group)
            continue
        recs = _parse(res.result.message, {i["id"] for i in group})
        _append_cache(cache_path, recs)
        got += len(recs)
        failed += len(group) - len(recs)
    print(f"Labelled {got:,} items; {failed:,} missing (run again to retry them).")
    return load_cache(cache_path)


def label_live(items: list[dict], cache_path: Path, client=None) -> dict[str, dict]:
    """Same as label_batch but with live requests, one group at a time (full price, no waiting)."""
    import anthropic
    client = client or anthropic.Anthropic()
    done = load_cache(cache_path)
    todo = [i for i in items if i["id"] not in done]
    for k, g in enumerate(groups(todo), start=1):
        try:
            msg = client.messages.create(**_params(g))
        except anthropic.RateLimitError:
            time.sleep(30)
            continue
        except anthropic.APIStatusError as e:
            print(f"  request {k} failed: {e.status_code} {e.message}")
            continue
        _append_cache(cache_path, _parse(msg, {i["id"] for i in g}))
        print(f"  {k}/{len(groups(todo))} groups done")
    return load_cache(cache_path)


# ----------------------------------------------------------- LLM-only dataset
def build_llm_data(nlp_data, labels: dict[str, dict]):
    """A copy of the dashboard's Data where sentiment, score, themes, intent and theme
    mentions come only from the LLM labels. Voices without a label keep None."""
    d = copy.deepcopy(nlp_data)
    v = d.verbatims
    lab = v["id"].map(labels)
    guest = v.role == "Guest"
    v["sentiment"] = [l["sentiment"] if isinstance(l, dict) else (None if g else "Neutral") for l, g in zip(lab, guest)]
    v["score"] = [max(-1.0, min(1.0, float(l["score"]))) if isinstance(l, dict) else 0.0 for l in lab]
    v["themes"] = [sorted({t["theme"] for t in l["themes"]}) if isinstance(l, dict) else [] for l in lab]
    social = v.platform.isin(["Instagram", "Facebook"])
    v["intent"] = [l["intent"] if isinstance(l, dict) and s else (orig if s else None)
                   for l, s, orig in zip(lab, social, v["intent"])]
    pol = {"Positive": 0.5, "Neutral": 0.0, "Negative": -0.5}
    rows = []
    for r in v[guest][["id", "platform", "year", "rating"]].itertuples(index=False):
        l = labels.get(r.id)
        if not l:
            continue
        seen = set()
        for t in l["themes"]:
            if t["theme"] in seen:
                continue
            seen.add(t["theme"])
            rows.append((r.id, r.platform, r.year, t["theme"], pol[t["tone"]], r.rating, t["tone"]))
    d.mentions = pd.DataFrame(rows, columns=["id", "platform", "year", "theme", "polarity", "rating", "tone"])
    d.source = f"{nlp_data.source} · labels by {MODEL}"
    return d


def save_data(data, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        pickle.dump((f"llm-{MODEL}", data), fh)
