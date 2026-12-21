"""Brand palette, Plotly template and chart builders."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from plotly.subplots import make_subplots

from .schema import CHANNELS, REVIEW_SITES

# Brand colours: Goa beach (deep sea teal, sand, coral). Categorical slots validated for colour-blind separation.
OCEAN, CORAL, INDIGO, GOLD = "#00809A", "#E0703E", "#5B57B5", "#B8860B"
INK, INK_SOFT, MUTED, GRID, SAND = "#17323A", "#4B6168", "#8A9A9E", "#E8E2D6", "#F7F3EC"
POS, NEU, NEG = "#0F7C8C", "#B9B4AA", "#C8553D"
PLATFORM_COLORS = {"Google": OCEAN, "Instagram": CORAL, "Facebook": INDIGO}
# Colour by channel (4 hues, colour-blind safe in CHANNELS order): Google, the other review sites, Facebook, Instagram.
CHANNEL_COLORS = {"Google": OCEAN, "Travel sites": GOLD, "Instagram": CORAL, "Facebook": INDIGO}
SENTIMENT_COLORS = {"Positive": POS, "Neutral": NEU, "Negative": NEG}
SENTIMENT_ORDER = ["Negative", "Neutral", "Positive"]

pio.templates["lacabana"] = go.layout.Template(layout=dict(
    font=dict(family="Inter, Segoe UI, sans-serif", size=13, color=INK_SOFT),
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    colorway=[OCEAN, CORAL, INDIGO, GOLD],
    margin=dict(l=56, r=20, t=10, b=44),
    xaxis=dict(showgrid=False, linecolor=GRID, ticks="", zeroline=False, title=None, automargin=True),
    yaxis=dict(gridcolor=GRID, zeroline=False, linecolor="rgba(0,0,0,0)", title=None, automargin=True),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None, traceorder="normal",
                font=dict(size=12)),
    hoverlabel=dict(bgcolor="white", bordercolor=GRID, font=dict(color=INK, size=12)),
    bargap=0.28,
))
pio.templates.default = "lacabana"
CONFIG = {"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"],
          "toImageButtonOptions": {"format": "png", "scale": 2}}


def empty(msg: str = "No data for these filters") -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text=msg, showarrow=False, font=dict(color=MUTED, size=14))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def _bar_style(fig: go.Figure) -> go.Figure:
    fig.update_traces(marker_line_color="white", marker_line_width=2, selector=dict(type="bar"))
    return fig


# ------------------------------------------------------------------ overview
def volume_by_year(v: pd.DataFrame) -> go.Figure:
    d = v.groupby(["year", "channel"]).size().rename("n").reset_index()
    if d.empty:
        return empty()
    fig = go.Figure()
    for p in CHANNELS:
        s = d[d.channel == p]
        if len(s):
            fig.add_bar(x=s.year, y=s.n, name=p, marker_color=CHANNEL_COLORS[p],
                        hovertemplate=f"<b>{p}</b> %{{x}}<br>%{{y:,}} voices<extra></extra>")
    fig.update_layout(barmode="stack", height=300, xaxis=dict(dtick=1))
    return _bar_style(fig)


def rating_by_year(v: pd.DataFrame) -> go.Figure:
    g = v[(v.platform.isin(REVIEW_SITES)) & v.rating.notna()]
    d = g.groupby("year").agg(avg=("rating", "mean"), n=("rating", "size")).reset_index()
    d = d[d.n >= 10]
    if d.empty:
        return empty("Not enough reviews in this range")
    fig = go.Figure(go.Scatter(
        x=d.year, y=d.avg, mode="lines+markers", line=dict(color=OCEAN, width=2.5),
        marker=dict(size=9, color=OCEAN, line=dict(color="white", width=2)),
        customdata=d.n, hovertemplate="<b>%{x}</b><br>Average %{y:.2f} ★<br>%{customdata:,} reviews<extra></extra>"))
    overall = g.rating.mean()
    fig.add_hline(y=overall, line=dict(color=MUTED, dash="dot", width=1),
                  annotation_text=f"All years {overall:.2f}", annotation_position="bottom right",
                  annotation_font=dict(color=MUTED, size=11))
    lo = min(3.5, d.avg.min() - 0.15)
    fig.update_layout(height=300, xaxis=dict(dtick=1), yaxis=dict(range=[lo, 5], tickformat=".1f"))
    return fig


def rating_by_site(v: pd.DataFrame, min_n: int = 10) -> go.Figure:
    """Average stars per review site, one hue, review count in the label."""
    g = v[v.platform.isin(REVIEW_SITES) & v.rating.notna()]
    d = g.groupby("platform").rating.agg(["mean", "size"])
    d = d[d["size"] >= min_n].sort_values("mean")
    if d.empty:
        return empty("No reviews in this range")
    overall = g.rating.mean()
    fig = go.Figure(go.Bar(
        y=d.index, x=d["mean"], orientation="h", marker_color=OCEAN, customdata=d["size"],
        text=[f"{m:.2f} ★ · {n:,}" for m, n in zip(d["mean"], d["size"])], textposition="outside", cliponaxis=False,
        textfont=dict(color=INK_SOFT),
        hovertemplate="<b>%{y}</b><br>%{x:.2f} ★ average<br>%{customdata:,} reviews<extra></extra>"))
    fig.add_vline(x=overall, line=dict(color=MUTED, dash="dot", width=1.5))
    fig.add_annotation(x=overall, y=1, yref="paper", yanchor="bottom", text=f"All sites {overall:.2f}",
                       showarrow=False, font=dict(size=11, color=MUTED))
    fig.update_layout(height=60 + 40 * len(d), margin=dict(l=96, r=90, t=26, b=40),
                      xaxis=dict(range=[1, 5], gridcolor=GRID), yaxis=dict(gridcolor="rgba(0,0,0,0)"))
    return _bar_style(fig)


def sentiment_mix(v: pd.DataFrame, by: str = "platform", order: list | None = None) -> go.Figure:
    d = v.groupby([by, "sentiment"]).size().unstack(fill_value=0)
    if d.empty:
        return empty()
    d = d.reindex(columns=SENTIMENT_ORDER, fill_value=0)
    if order:
        d = d.reindex([o for o in order if o in d.index])
    share = d.div(d.sum(axis=1), axis=0)
    fig = go.Figure()
    for s in SENTIMENT_ORDER:
        fig.add_bar(y=share.index, x=share[s], name=s, orientation="h", marker_color=SENTIMENT_COLORS[s],
                    customdata=d[s], text=[f"{x:.0%}" if x >= 0.07 else "" for x in share[s]],
                    textposition="inside", insidetextanchor="middle",
                    textfont=dict(color="white" if s != "Neutral" else INK, size=12),
                    hovertemplate=f"<b>%{{y}}</b><br>{s}: %{{x:.0%}} (%{{customdata:,}})<extra></extra>")
    fig.update_layout(barmode="stack", height=60 + 52 * len(share), xaxis=dict(tickformat=".0%", range=[0, 1]),
                      yaxis=dict(gridcolor="rgba(0,0,0,0)", autorange="reversed"))
    return _bar_style(fig)


def rating_distribution(v: pd.DataFrame) -> go.Figure:
    g = v[(v.platform.isin(REVIEW_SITES)) & v.rating.notna()]
    if g.empty:
        return empty("No reviews in this range")
    stars = (g.rating + 0.5).clip(1, 5).astype(int)    # 4.5 (9/10 on Booking.com) counts as 5
    d = stars.value_counts().reindex([5, 4, 3, 2, 1], fill_value=0)
    colors = [POS, POS, NEU, NEG, NEG]
    fig = go.Figure(go.Bar(
        y=[f"{int(s)} ★" for s in d.index], x=d.values, orientation="h", marker_color=colors,
        text=[f"{n / d.sum():.0%}" for n in d.values], textposition="outside", cliponaxis=False,
        textfont=dict(color=INK_SOFT),
        hovertemplate="<b>%{y}</b><br>%{x:,} reviews<extra></extra>"))
    fig.update_layout(height=260, yaxis=dict(autorange="reversed", gridcolor="rgba(0,0,0,0)"),
                      xaxis=dict(gridcolor=GRID), margin=dict(l=56, r=48, t=10, b=44))
    return _bar_style(fig)


# ------------------------------------------------------------------- drivers
def theme_butterfly(m: pd.DataFrame) -> go.Figure:
    if m.empty:
        return empty()
    d = m.groupby(["theme", "tone"]).size().unstack(fill_value=0).reindex(columns=SENTIMENT_ORDER, fill_value=0)
    d["total"] = d.sum(axis=1)
    d = d.sort_values("total")
    fig = go.Figure()
    fig.add_bar(y=d.index, x=-d["Negative"], name="Negative mentions", orientation="h", marker_color=NEG,
                customdata=d["Negative"], hovertemplate="<b>%{y}</b><br>Negative: %{customdata:,}<extra></extra>")
    fig.add_bar(y=d.index, x=d["Positive"], name="Positive mentions", orientation="h", marker_color=POS,
                customdata=d["Positive"], hovertemplate="<b>%{y}</b><br>Positive: %{customdata:,}<extra></extra>")
    mx = max(d["Positive"].max(), d["Negative"].max()) * 1.1
    step = _nice_step(mx)
    ticks = [t for t in range(-int(mx // step) * step, int(mx // step) * step + 1, step)]
    fig.update_layout(barmode="relative", height=440, xaxis=dict(
        range=[-mx, mx], tickvals=ticks, ticktext=[f"{abs(t):,}" for t in ticks], gridcolor=GRID, zeroline=True,
        zerolinecolor=MUTED), yaxis=dict(gridcolor="rgba(0,0,0,0)"))
    return _bar_style(fig)


def _nice_step(mx: float) -> int:
    for s in (5, 10, 20, 25, 50, 100, 200, 250, 500, 1000):
        if mx / s <= 5:
            return s
    return 2000


def theme_rating_impact(m: pd.DataFrame, overall: float) -> go.Figure:
    g = m[m.platform.isin(REVIEW_SITES)].dropna(subset=["rating"])
    if g.empty:
        return empty("Needs reviews in the selected range")
    d = g.groupby(["theme", "tone"]).rating.agg(["mean", "size"]).unstack()
    rows = []
    for theme in d.index:
        neg_n = d.loc[theme, ("size", "Negative")] if ("size", "Negative") in d.columns else 0
        pos_n = d.loc[theme, ("size", "Positive")] if ("size", "Positive") in d.columns else 0
        rows.append(dict(theme=theme,
                         neg=d.loc[theme, ("mean", "Negative")] if neg_n and neg_n >= 5 else None,
                         pos=d.loc[theme, ("mean", "Positive")] if pos_n and pos_n >= 5 else None,
                         neg_n=neg_n or 0, pos_n=pos_n or 0))
    r = pd.DataFrame(rows).dropna(subset=["neg", "pos"], how="all")
    if r.empty:
        return empty("Not enough mentions in this range")
    r["gap"] = (r["pos"].fillna(overall) - r["neg"].fillna(overall))
    r = r.sort_values("gap")
    fig = go.Figure()
    for _, row in r.iterrows():
        if pd.notna(row.neg) and pd.notna(row.pos):
            fig.add_shape(type="line", x0=row.neg, x1=row.pos, y0=row.theme, y1=row.theme,
                          line=dict(color=GRID, width=4))
    fig.add_scatter(x=r.neg, y=r.theme, mode="markers", name="When criticised",
                    marker=dict(color=NEG, size=12, line=dict(color="white", width=2)), customdata=r.neg_n,
                    hovertemplate="<b>%{y}</b><br>Criticised: %{x:.2f} ★ avg<br>%{customdata:,} reviews<extra></extra>")
    fig.add_scatter(x=r.pos, y=r.theme, mode="markers", name="When praised",
                    marker=dict(color=POS, size=12, line=dict(color="white", width=2)), customdata=r.pos_n,
                    hovertemplate="<b>%{y}</b><br>Praised: %{x:.2f} ★ avg<br>%{customdata:,} reviews<extra></extra>")
    fig.add_vline(x=overall, line=dict(color=MUTED, dash="dot", width=1),
                  annotation_text=f"Average {overall:.2f}", annotation_position="bottom left",
                  annotation_font=dict(color=MUTED, size=11))
    fig.update_layout(height=440, xaxis=dict(range=[1, 5.1], gridcolor=GRID, title="Average rating ★"),
                      yaxis=dict(gridcolor="rgba(0,0,0,0)"))
    return fig


def subratings_trend(v: pd.DataFrame) -> go.Figure:
    g = v[v.platform.isin(REVIEW_SITES)]
    cols = {"sub_rooms": "Rooms", "sub_service": "Service", "sub_location": "Location"}
    d = g.groupby("year")[list(cols)].agg(["mean", "count"])
    if d.empty or g[list(cols)].notna().sum().sum() == 0:
        return empty("No sub-ratings in this range")
    fig = make_subplots(rows=1, cols=3, shared_yaxes=True, subplot_titles=list(cols.values()), horizontal_spacing=0.05)
    for i, (c, name) in enumerate(cols.items(), start=1):
        s = d[c]
        s = s[s["count"] >= 8]
        fig.add_scatter(x=s.index, y=s["mean"], mode="lines+markers", name=name, showlegend=False,
                        line=dict(color=OCEAN, width=2.5), marker=dict(size=8, color=OCEAN, line=dict(color="white", width=2)),
                        customdata=s["count"], row=1, col=i,
                        hovertemplate=f"<b>{name}</b> %{{x}}<br>%{{y:.2f}} ★ avg<br>%{{customdata}} ratings<extra></extra>")
    fig.update_layout(height=290, margin=dict(t=34))
    fig.update_yaxes(range=[3, 5.05], gridcolor=GRID, tickformat=".1f")
    fig.update_xaxes(showgrid=False, dtick=2)
    fig.update_annotations(font=dict(size=13, color=INK))
    return fig


def highlights_impact(v: pd.DataFrame) -> go.Figure:
    g = v[(v.platform.isin(REVIEW_SITES)) & v.rating.notna()]
    tags = g.explode("highlights").dropna(subset=["highlights"])
    if tags.empty:
        return empty("No hotel highlight tags in this range")
    d = tags.groupby("highlights").rating.agg(["mean", "size"])
    d = d[d["size"] >= 15].sort_values("mean")
    overall = g.rating.mean()
    fig = go.Figure(go.Scatter(
        x=d["mean"], y=d.index, mode="markers", marker=dict(color=OCEAN, size=12, line=dict(color="white", width=2)),
        customdata=d["size"], hovertemplate="<b>%{y}</b><br>%{x:.2f} ★ avg when tagged<br>%{customdata:,} reviews<extra></extra>"))
    fig.add_vline(x=overall, line=dict(color=MUTED, dash="dot", width=1), annotation_text=f"All reviews {overall:.2f}",
                  annotation_position="top", annotation_font=dict(color=MUTED, size=11))
    fig.update_layout(height=max(220, 34 * len(d) + 80), margin=dict(t=30),
                      xaxis=dict(range=[min(4, overall - 0.2), 5.05], gridcolor=GRID),
                      yaxis=dict(gridcolor="rgba(0,0,0,0)"))
    return fig


# ---------------------------------------------------------------------- pain
def fix_first(m: pd.DataFrame, overall: float) -> go.Figure:
    neg = m[m.tone == "Negative"]
    if neg.empty:
        return empty("No negative mentions in this range")
    d = neg.groupby("theme").agg(n=("id", "size"), avg=("rating", "mean"))
    tot = m.groupby("theme").size()
    d["share"] = d.n / tot.reindex(d.index)
    d["gap"] = (overall - d.avg).clip(lower=0.1).fillna(1.0)
    d["priority"] = d.n * d.gap
    d = d.sort_values("priority").tail(10)
    fig = go.Figure(go.Bar(
        y=d.index, x=d.priority, orientation="h", marker_color=NEG,
        customdata=list(zip(d.n, d.share, d.avg.fillna(float("nan")))),
        hovertemplate="<b>%{y}</b><br>%{customdata[0]:,} negative mentions"
                      "<br>%{customdata[1]:.0%} of this theme's mentions are negative"
                      "<br>Avg rating when criticised %{customdata[2]:.2f} ★<extra></extra>"))
    fig.update_layout(height=380, xaxis=dict(gridcolor=GRID, title="Priority = negative mentions × rating drop"),
                      yaxis=dict(gridcolor="rgba(0,0,0,0)"))
    return _bar_style(fig)


def pain_trends(m: pd.DataFrame, themes: list[str]) -> go.Figure:
    if m.empty or not themes:
        return empty()
    fig = make_subplots(rows=2, cols=2, shared_xaxes=True, shared_yaxes=True, subplot_titles=themes[:4],
                        vertical_spacing=0.14, horizontal_spacing=0.06)
    for i, theme in enumerate(themes[:4]):
        t = m[m.theme == theme]
        d = t.groupby("year").agg(n=("id", "size"), neg=("tone", lambda s: (s == "Negative").sum()))
        d = d[d.n >= 8]
        d["share"] = d.neg / d.n
        fig.add_scatter(x=d.index, y=d.share, mode="lines+markers", showlegend=False, row=i // 2 + 1, col=i % 2 + 1,
                        line=dict(color=NEG, width=2.5), marker=dict(size=8, color=NEG, line=dict(color="white", width=2)),
                        customdata=list(zip(d.neg, d.n)),
                        hovertemplate=f"<b>{theme}</b> %{{x}}<br>%{{y:.0%}} negative<br>%{{customdata[0]}} of %{{customdata[1]}} mentions<extra></extra>")
    fig.update_layout(height=430, margin=dict(t=34))
    fig.update_yaxes(tickformat=".0%", gridcolor=GRID, rangemode="tozero")
    fig.update_xaxes(showgrid=False, dtick=2)
    fig.update_annotations(font=dict(size=13, color=INK))
    return fig


# -------------------------------------------------------------------- social
INTENT_COLORS = {"Booking enquiry": OCEAN, "Price enquiry": CORAL, "Location enquiry": INDIGO, "Other question": GOLD}


def demand_by_quarter(v: pd.DataFrame) -> go.Figure:
    s = v[v.intent.isin(INTENT_COLORS) & v.date.notna()].copy()
    if s.empty:
        return empty("No enquiries in this range")
    s["q"] = s.date.dt.to_period("Q").dt.start_time
    d = s.groupby(["q", "intent"]).size().rename("n").reset_index()
    fig = go.Figure()
    for intent, col in INTENT_COLORS.items():
        t = d[d.intent == intent]
        if len(t):
            fig.add_bar(x=t.q, y=t.n, name=intent, marker_color=col,
                        hovertemplate=f"<b>{intent}</b><br>%{{x|%b %Y}} quarter<br>%{{y}} comments<extra></extra>")
    fig.update_layout(barmode="stack", height=320, xaxis=dict(tickformat="%Y"))
    return _bar_style(fig)


def intent_mix(v: pd.DataFrame) -> go.Figure:
    s = v[v.intent.notna() & (v.role == "Guest")]
    if s.empty:
        return empty("No social comments in this range")
    d = s.intent.value_counts().sort_values()
    fig = go.Figure(go.Bar(y=d.index, x=d.values, orientation="h", marker_color=OCEAN,
                           text=[f"{n:,}" for n in d.values], textposition="outside", cliponaxis=False,
                           textfont=dict(color=INK_SOFT),
                           hovertemplate="<b>%{y}</b><br>%{x:,} comments<extra></extra>"))
    fig.update_layout(height=320, yaxis=dict(gridcolor="rgba(0,0,0,0)"), margin=dict(l=56, r=48, t=10, b=44))
    return _bar_style(fig)


def reel_scatter(posts: pd.DataFrame) -> go.Figure:
    r = posts[(posts.platform == "Instagram") & posts.views.notna()]
    if r.empty:
        return empty("No reels with view counts in this range")
    fig = go.Figure()
    for by, col in (("Resort's own", OCEAN), ("Creator / collab", CORAL)):
        t = r[r.by == by]
        if t.empty:
            continue
        fig.add_scatter(x=t.posted, y=t.views, mode="markers", name=by,
                        marker=dict(color=col, size=11, line=dict(color="white", width=2), opacity=0.9),
                        customdata=list(zip(t.caption.str.slice(0, 90), t.likes.fillna(0), t.comments.fillna(0))),
                        hovertemplate="<b>%{x|%d %b %Y}</b><br>%{y:,} views · %{customdata[1]:,.0f} likes · "
                                      "%{customdata[2]:,.0f} comments<br><i>%{customdata[0]}</i><extra></extra>")
    fig.update_layout(height=340, yaxis=dict(type="log", gridcolor=GRID, title="Views (log scale)",
                      tickvals=[1e3, 1e4, 1e5, 1e6, 1e7], ticktext=["1K", "10K", "100K", "1M", "10M"]))
    return fig


def posting_activity(posts: pd.DataFrame) -> go.Figure:
    p = posts[(posts.platform == "Instagram") & posts.posted.notna()].copy()
    if p.empty:
        return empty("No Instagram posts in this range")
    p["year"] = p.posted.dt.year
    d = p.groupby(["year", "format"]).size().unstack(fill_value=0)
    fig = go.Figure()
    for fmt, col in (("Photo / carousel", INDIGO), ("Reel", CORAL)):
        if fmt in d:
            fig.add_bar(x=d.index, y=d[fmt], name=fmt, marker_color=col,
                        hovertemplate=f"<b>{fmt}</b> %{{x}}<br>%{{y}} posts<extra></extra>")
    fig.update_layout(barmode="stack", height=300, xaxis=dict(dtick=1))
    return _bar_style(fig)


def median_likes(posts: pd.DataFrame) -> go.Figure:
    p = posts[(posts.platform == "Instagram") & posts.posted.notna() & posts.likes.notna()].copy()
    if p.empty:
        return empty("No like counts in this range")
    p["year"] = p.posted.dt.year
    d = p.groupby("year").likes.agg(["median", "size"])
    fig = go.Figure(go.Scatter(x=d.index, y=d["median"], mode="lines+markers", line=dict(color=CORAL, width=2.5),
                               marker=dict(size=9, color=CORAL, line=dict(color="white", width=2)), customdata=d["size"],
                               hovertemplate="<b>%{x}</b><br>Median %{y:,.0f} likes per post<br>%{customdata} posts<extra></extra>"))
    fig.update_layout(height=300, xaxis=dict(dtick=1), yaxis=dict(rangemode="tozero"))
    return fig


# ------------------------------------------------------------------ segments
def segment_rating(v: pd.DataFrame, col: str, order: list[str]) -> go.Figure:
    g = v[(v.platform.isin(REVIEW_SITES)) & v[col].notna() & v.rating.notna()]
    if g.empty:
        return empty("No tagged reviews in this range")
    d = g.groupby(col).rating.agg(["mean", "size"]).reindex([o for o in order if o in g[col].unique()])
    fig = go.Figure(go.Bar(x=d.index, y=d["mean"], marker_color=OCEAN, customdata=d["size"],
                           text=[f"{m:.2f}" for m in d["mean"]], textposition="outside", cliponaxis=False,
                           textfont=dict(color=INK_SOFT),
                           hovertemplate="<b>%{x}</b><br>%{y:.2f} ★ avg<br>%{customdata:,} reviews<extra></extra>"))
    fig.update_layout(height=280, yaxis=dict(range=[1, 5.3], gridcolor=GRID))
    return _bar_style(fig)


def segment_theme_heatmap(v: pd.DataFrame, m: pd.DataFrame) -> go.Figure:
    g = v[(v.platform.isin(REVIEW_SITES)) & v.travel_group.notna()][["id", "travel_group"]]
    j = m.merge(g, on="id")
    if j.empty:
        return empty("No tagged reviews in this range")
    d = j.groupby(["travel_group", "theme"]).size().unstack(fill_value=0)
    reviews = g.groupby("travel_group").size()
    share = d.div(reviews.reindex(d.index), axis=0)
    order = [o for o in ["Family", "Couple", "Friends", "Solo"] if o in share.index]
    share = share.reindex(order)
    share = share[share.mean().sort_values(ascending=False).index]
    fig = go.Figure(go.Heatmap(
        z=share.values, x=share.columns, y=share.index, colorscale=[[0, "#F2F7F7"], [0.5, "#5FB3BF"], [1, "#00546A"]],
        xgap=2, ygap=2, colorbar=dict(tickformat=".0%", thickness=10, outlinewidth=0),
        customdata=d.reindex(order)[share.columns].values,
        hovertemplate="<b>%{y}</b> · %{x}<br>Mentioned in %{z:.0%} of reviews (%{customdata})<extra></extra>"))
    fig.update_layout(height=300, xaxis=dict(tickangle=-30), yaxis=dict(gridcolor="rgba(0,0,0,0)"))
    return fig


# -------------------------------------------------------------------- trends
FREQ_LABEL = {"Y": "year", "Q": "quarter", "M": "month"}


def _period(dates: pd.Series, freq: str) -> pd.Series:
    return dates.dt.to_period(freq).dt.start_time


def _period_axis(freq: str) -> dict:
    return {"Y": dict(tickformat="%Y", dtick="M12"), "Q": dict(tickformat="%b %Y"), "M": dict(tickformat="%b %Y")}[freq]


def trend_volume(v: pd.DataFrame, freq: str) -> go.Figure:
    d = v[v.date.notna()].assign(p=lambda x: _period(x.date, freq)).groupby(["p", "channel"]).size().rename("n").reset_index()
    if d.empty:
        return empty()
    fig = go.Figure()
    for p in CHANNELS:
        s = d[d.channel == p]
        if len(s):
            fig.add_bar(x=s.p, y=s.n, name=p, marker_color=CHANNEL_COLORS[p],
                        hovertemplate=f"<b>{p}</b> %{{x|%b %Y}}<br>%{{y:,}} voices<extra></extra>")
    fig.update_layout(barmode="stack", height=320, xaxis=_period_axis(freq))
    return _bar_style(fig)


def trend_rating(v: pd.DataFrame, freq: str, min_n: int = 5) -> go.Figure:
    g = v[(v.platform.isin(REVIEW_SITES)) & v.rating.notna() & v.date.notna()]
    if g.empty:
        return empty("Needs review sites (switch one on)")
    d = g.assign(p=_period(g.date, freq)).groupby("p").rating.agg(["mean", "size"])
    d = d[d["size"] >= min_n]
    if d.empty:
        return empty("Not enough reviews per period")
    fig = go.Figure(go.Scatter(
        x=d.index, y=d["mean"], mode="lines+markers", line=dict(color=OCEAN, width=2.5),
        marker=dict(size=8, color=OCEAN, line=dict(color="white", width=2)), customdata=d["size"],
        hovertemplate="<b>%{x|%b %Y}</b><br>%{y:.2f} ★ average<br>%{customdata:,} reviews<extra></extra>"))
    fig.add_hline(y=g.rating.mean(), line=dict(color=MUTED, dash="dot", width=1))
    fig.update_layout(height=320, xaxis=_period_axis(freq), yaxis=dict(range=[min(3.5, d["mean"].min() - 0.15), 5], tickformat=".1f"))
    return fig


def trend_net_sentiment(v: pd.DataFrame, freq: str, min_n: int = 10) -> go.Figure:
    s = v[v.date.notna()].assign(p=lambda x: _period(x.date, freq))
    if s.empty:
        return empty()
    fig = go.Figure()
    for p in CHANNELS:
        t = s[s.channel == p]
        if t.empty:
            continue
        d = t.groupby("p").agg(n=("sentiment", "size"), pos=("sentiment", lambda x: (x == "Positive").mean()),
                               neg=("sentiment", lambda x: (x == "Negative").mean()))
        d = d[d.n >= min_n]
        if d.empty:
            continue
        d["net"] = d.pos - d.neg
        fig.add_scatter(x=d.index, y=d.net, mode="lines+markers", name=p, line=dict(color=CHANNEL_COLORS[p], width=2.5),
                        marker=dict(size=8, color=CHANNEL_COLORS[p], line=dict(color="white", width=2)),
                        customdata=list(zip(d.pos, d.neg, d.n)),
                        hovertemplate=f"<b>{p}</b> %{{x|%b %Y}}<br>Net %{{y:+.0%}}<br>Positive %{{customdata[0]:.0%}} · "
                                      f"Negative %{{customdata[1]:.0%}}<br>%{{customdata[2]:,}} voices<extra></extra>")
    if not fig.data:
        return empty("Not enough voices per period")
    fig.add_hline(y=0, line=dict(color=MUTED, width=1))
    fig.update_layout(height=320, xaxis=_period_axis(freq), yaxis=dict(tickformat="+.0%", range=[-0.3, 1]))
    return fig


def trend_theme_heatmap(m: pd.DataFrame, v: pd.DataFrame, freq: str, value: str = "share") -> go.Figure:
    """value='share': % of voices mentioning the theme; value='neg': % of the theme's mentions that are negative."""
    base = v[v.date.notna() & (v.role == "Guest")][["id", "date"]].assign(p=lambda x: _period(x.date, freq))
    j = m.merge(base[["id", "p"]], on="id")
    if j.empty:
        return empty()
    voices = base.groupby("p").size()
    if value == "share":
        z = j.groupby(["theme", "p"]).id.nunique().unstack(fill_value=0).div(voices, axis=1)
        counts = j.groupby(["theme", "p"]).id.nunique().unstack(fill_value=0)
        keep = voices[voices >= 20].index
        hover = "<b>%{y}</b> · %{x|%b %Y}<br>Mentioned by %{z:.0%} of guests (%{customdata})<extra></extra>"
        scale = [[0, "#F2F7F7"], [0.5, "#5FB3BF"], [1, "#00546A"]]
    else:
        counts = j.groupby(["theme", "p"]).size().unstack(fill_value=0)
        z = j.assign(neg=j.tone == "Negative").groupby(["theme", "p"]).neg.mean().unstack()
        z = z.where(counts >= 5)
        keep = counts.columns[counts.sum() >= 20]
        hover = "<b>%{y}</b> · %{x|%b %Y}<br>%{z:.0%} of mentions negative (%{customdata} mentions)<extra></extra>"
        scale = [[0, "#FBF1EC"], [0.5, "#E39A80"], [1, "#9E3A26"]]
    z = z.reindex(columns=[c for c in z.columns if c in keep])
    counts = counts.reindex(index=z.index, columns=z.columns).fillna(0).astype(int)
    if z.empty:
        return empty("Not enough voices per period")
    order = (z.mean(axis=1) if value == "share" else counts.sum(axis=1)).sort_values().index
    z, counts = z.reindex(order), counts.reindex(order)
    fig = go.Figure(go.Heatmap(z=z.values, x=z.columns, y=z.index, colorscale=scale, xgap=2, ygap=2,
                               zmin=0, zmax=None if value == "share" else 0.6, customdata=counts.values,
                               colorbar=dict(tickformat=".0%", thickness=10, outlinewidth=0), hovertemplate=hover))
    fig.update_layout(height=420, xaxis=_period_axis(freq), yaxis=dict(gridcolor="rgba(0,0,0,0)"))
    return fig


def trend_theme_tone(m: pd.DataFrame, v: pd.DataFrame, theme: str, freq: str) -> go.Figure:
    j = m[m.theme == theme].merge(v[v.date.notna()][["id", "date"]], on="id")
    if j.empty:
        return empty(f"No mentions of {theme} in this range")
    j["p"] = _period(j.date, freq)
    d = j.groupby(["p", "tone"]).size().unstack(fill_value=0).reindex(columns=SENTIMENT_ORDER, fill_value=0)
    fig = go.Figure()
    fig.add_bar(x=d.index, y=-d["Negative"], name="Negative mentions", marker_color=NEG, customdata=d["Negative"],
                hovertemplate="%{x|%b %Y}<br>Negative: %{customdata}<extra></extra>")
    fig.add_bar(x=d.index, y=d["Neutral"], name="Neutral mentions", marker_color=NEU,
                hovertemplate="%{x|%b %Y}<br>Neutral: %{y}<extra></extra>")
    fig.add_bar(x=d.index, y=d["Positive"], name="Positive mentions", marker_color=POS,
                hovertemplate="%{x|%b %Y}<br>Positive: %{y}<extra></extra>")
    fig.update_layout(barmode="relative", height=320, xaxis=_period_axis(freq),
                      yaxis=dict(zeroline=True, zerolinecolor=MUTED, title="Mentions (negative below the line)"))
    return _bar_style(fig)


# --------------------------------------------------------------------- staff
STAFF_TONES = ["Criticised", "Neutral", "Praised"]
STAFF_TONE_COLORS = {"Praised": POS, "Neutral": NEU, "Criticised": NEG}


def _staff_table(s: pd.DataFrame, by: str) -> pd.DataFrame:
    d = s.groupby([by, "tone"]).size().unstack(fill_value=0).reindex(columns=STAFF_TONES, fill_value=0)
    d["n"] = d.sum(axis=1)
    g = s.groupby(by)
    d["avg"] = g.rating.mean()
    d["five"] = g.rating.apply(lambda r: (r == 5).mean())
    return d


def staff_mentions(s: pd.DataFrame, top: int = 20) -> go.Figure:
    """Reviews naming each person, split by whether the review praises or criticises them."""
    if s.empty:
        return empty("No staff named in reviews for these filters")
    d = _staff_table(s, "staff").sort_values(["n", "avg"]).tail(top)
    team = s.groupby("staff").team.first()
    fig = go.Figure()
    for t in ["Praised", "Neutral", "Criticised"]:
        if d[t].sum() == 0:
            continue
        fig.add_bar(y=d.index, x=d[t], name=t, orientation="h", marker_color=STAFF_TONE_COLORS[t],
                    customdata=list(zip(team.reindex(d.index), d.n, d.avg)),
                    hovertemplate="<b>%{y}</b> · %{customdata[0]}<br>" + t + ": %{x}"
                                  "<br>Named in %{customdata[1]} reviews · avg %{customdata[2]:.2f} ★<extra></extra>")
    fig.update_layout(barmode="stack", height=max(260, 26 * len(d) + 70),
                      xaxis=dict(gridcolor=GRID, dtick=_nice_step(d.n.max()) if d.n.max() > 10 else 1),
                      yaxis=dict(gridcolor="rgba(0,0,0,0)"), margin=dict(l=130))
    return _bar_style(fig)


def staff_rating(s: pd.DataFrame, overall: float, min_n: int = 3) -> go.Figure:
    """Average stars of the reviews that name each person (people named min_n+ times)."""
    d = _staff_table(s, "staff") if len(s) else pd.DataFrame()
    d = d[d.n >= min_n] if len(d) else d
    if d.empty:
        return empty(f"Needs staff named in {min_n}+ reviews")
    d = d.sort_values(["avg", "n"])
    fig = go.Figure(go.Scatter(
        x=d.avg, y=d.index, mode="markers+text", text=[f"{a:.2f}" for a in d.avg], textposition="middle right",
        textfont=dict(color=INK_SOFT, size=12), marker=dict(size=11, color=OCEAN, line=dict(color="white", width=2)),
        customdata=list(zip(d.n, d.five, d.Criticised)),
        hovertemplate="<b>%{y}</b><br>Avg %{x:.2f} ★ across %{customdata[0]} reviews"
                      "<br>5 ★: %{customdata[1]:.0%} · criticised in %{customdata[2]}<extra></extra>"))
    fig.add_vline(x=overall, line=dict(color=MUTED, dash="dot", width=1.5))
    fig.add_annotation(x=overall, y=1, yref="paper", yanchor="bottom", text=f"All reviews {overall:.2f}",
                       showarrow=False, font=dict(size=11, color=MUTED))
    lo = min(d.avg.min(), overall)
    fig.update_layout(height=max(260, 26 * len(d) + 80), showlegend=False, margin=dict(l=130, t=26),
                      xaxis=dict(range=[max(1, lo - 0.3), 5.25], gridcolor=GRID, title="Average ★ of reviews naming them"),
                      yaxis=dict(gridcolor="rgba(0,0,0,0)"))
    return fig


def staff_teams(s: pd.DataFrame) -> go.Figure:
    if s.empty:
        return empty("No staff named in reviews for these filters")
    d = _staff_table(s, "team").sort_values("n")
    people = s.groupby("team").staff.nunique()
    fig = go.Figure()
    for t in ["Praised", "Neutral", "Criticised"]:
        if d[t].sum() == 0:
            continue
        fig.add_bar(y=d.index, x=d[t], name=t, orientation="h", marker_color=STAFF_TONE_COLORS[t],
                    customdata=list(zip(people.reindex(d.index), d.n, d.avg)),
                    hovertemplate="<b>%{y}</b><br>" + t + ": %{x}<br>%{customdata[0]} people named · "
                                  "%{customdata[1]} mentions · avg %{customdata[2]:.2f} ★<extra></extra>")
    fig.update_layout(barmode="stack", height=max(240, 34 * len(d) + 70), xaxis=dict(gridcolor=GRID),
                      yaxis=dict(gridcolor="rgba(0,0,0,0)"))
    return _bar_style(fig)


def staff_share_trend(g: pd.DataFrame, s: pd.DataFrame, min_reviews: int = 20) -> go.Figure:
    """Share of written Google reviews per year that name at least one staff member."""
    g = g[g.has_text]
    if g.empty:
        return empty()
    tot = g.groupby("year").size()
    named = g[g.id.isin(s.id)].groupby("year").size().reindex(tot.index, fill_value=0)
    d = pd.DataFrame({"tot": tot, "named": named})
    d = d[d.tot >= min_reviews]
    if d.empty:
        return empty("Too few reviews per year")
    d["share"] = d.named / d.tot
    fig = go.Figure(go.Scatter(
        x=d.index.astype(int), y=d.share, mode="lines+markers", line=dict(color=OCEAN, width=2),
        marker=dict(size=8, color=OCEAN, line=dict(color="white", width=2)), customdata=list(zip(d.named, d.tot)),
        hovertemplate="<b>%{x}</b><br>%{y:.1%} of reviews name a staff member"
                      "<br>%{customdata[0]} of %{customdata[1]} written reviews<extra></extra>"))
    fig.update_layout(height=280, showlegend=False, xaxis=dict(dtick=1),
                      yaxis=dict(tickformat=".0%", rangemode="tozero"))
    return fig
