"""La Cabana Beach & Spa · Guest Insights dashboard.

Run locally:   python app.py            (http://127.0.0.1:8050)
Production:    gunicorn app:server      (Linux)  /  waitress-serve --port=8050 app:server  (Windows)
"""
from __future__ import annotations

import os

import pandas as pd
from dash import Dash, Input, Output, State, dash_table, dcc, html, no_update
from flask import session

from lacabana import charts as ch
from lacabana import config, nlp
from lacabana.auth import init_auth
from lacabana.upload import init_upload
from lacabana.data import load
from lacabana.schema import PLATFORMS, REVIEW_SITES, SOCIAL_SITES

DATA = load()
V_ALL, M_ALL, P_ALL = DATA.verbatims, DATA.mentions, DATA.posts
S_ALL = DATA.staff if DATA.staff is not None else pd.DataFrame(
    columns=["id", "staff", "team", "date", "year", "rating", "tone", "snippet", "others"])
YEARS = sorted(int(y) for y in V_ALL.year.dropna().unique())
Y_MIN, Y_MAX = YEARS[0], YEARS[-1]

app = Dash(__name__, title="La Cabana · Guest Insights", suppress_callback_exceptions=True,
           update_title=None)
server = app.server
init_auth(server)
init_upload(server)

app.index_string = """<!DOCTYPE html>
<html lang="en"><head>{%metas%}<title>{%title%}</title>
<link rel="icon" href="/assets/favicon.svg">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
{%css%}</head><body>{%app_entry%}<footer>{%config%}{%scripts%}{%renderer%}</footer></body></html>"""

NAV = [
    ("/", "Overview"),
    ("/trends", "Trends over time"),
    ("/drivers", "Experience drivers"),
    ("/pain", "Pain points"),
    ("/social", "Social & demand"),
    ("/segments", "Guest segments"),
    ("/staff", "Staff recognition"),
    ("/explorer", "Review explorer"),
]


# Which data each page uses. None = all sources, controlled by the sources filter.
REVIEWS, SOCIAL = REVIEW_SITES, SOCIAL_SITES
PAGE_SCOPE = {"/": None, "/trends": None, "/drivers": REVIEWS, "/pain": REVIEWS, "/social": SOCIAL,
              "/segments": REVIEWS, "/staff": REVIEWS, "/explorer": None}
SCOPE_TEXT = {
    None: "All sources: reviews from Google, TripAdvisor, MakeMyTrip, Booking.com, Agoda and Goibibo, "
          "plus Instagram and Facebook comments (use the sources filter)",
    "reviews": "Review sites only (Google, TripAdvisor, MakeMyTrip, Booking.com, Agoda, Goibibo): "
               "star ratings are the main measure here",
    "social": "Instagram and Facebook only: comments, enquiries and post engagement",
}


def scope_for(path):
    return PAGE_SCOPE.get(path or "/")


def scope_label(path, platforms=None):
    scope = scope_for(path)
    if scope is None:
        chosen = [p for p in PLATFORMS if p in (platforms or PLATFORMS)]
        if chosen and len(chosen) < len(PLATFORMS):
            return f"Selected sources: {', '.join(chosen)}"
        return SCOPE_TEXT[None]
    return SCOPE_TEXT["reviews" if scope == REVIEWS else "social"]


# ------------------------------------------------------------------ helpers
def filtered(years, platforms):
    y0, y1 = years or (Y_MIN, Y_MAX)
    platforms = platforms or PLATFORMS
    v = V_ALL[V_ALL.year.between(y0, y1) & V_ALL.platform.isin(platforms)]
    m = M_ALL[M_ALL.year.between(y0, y1) & M_ALL.platform.isin(platforms)]
    in_range = P_ALL.posted.dt.year.between(y0, y1)
    if (y0, y1) == (Y_MIN, Y_MAX):          # undated feed posts count only when all years are shown
        in_range |= P_ALL.posted.isna()
    p = P_ALL[in_range & P_ALL.platform.isin(platforms)]
    return v, m, p


def card(title, body, sub=None, cls=""):
    head = [html.H3(title)]
    if sub:
        head.append(html.P(sub, className="card-sub"))
    return html.Div([html.Div(head, className="card-head"), body], className=f"card {cls}")


def graph(fig, gid=None):
    kw = {"id": gid} if gid else {}
    return dcc.Graph(figure=fig, config=ch.CONFIG, **kw)


def kpi(label, value, note=None, tone=None):
    return html.Div([
        html.Div(label, className="kpi-label"),
        html.Div(value, className=f"kpi-value {tone or ''}"),
        html.Div(note or "", className="kpi-note"),
    ], className="kpi")


def pct(x):
    return "–" if x != x else f"{x:.0%}"


def theme_stats(m):
    if m.empty:
        return pd.DataFrame(columns=["n", "pos", "neg"])
    d = m.groupby("theme").agg(n=("id", "size"),
                               pos=("tone", lambda s: (s == "Positive").mean()),
                               neg=("tone", lambda s: (s == "Negative").mean()))
    return d


def page_header(title, lead, scope=None):
    kids = [html.H1(title), html.P(lead, className="lead")]
    if scope:
        kids.append(html.Div([html.Span("Data used", className="scope-tag"), html.Span(scope)], className="scope-badge"))
    return html.Div(kids, className="page-header")


# -------------------------------------------------------------------- pages
def page_overview(v, m, p):
    guests = v[v.role == "Guest"]
    g = guests[guests.platform.isin(REVIEW_SITES) & guests.rating.notna()]
    n = len(guests)
    pos = (guests.sentiment == "Positive").mean() if n else float("nan")
    neg = (guests.sentiment == "Negative").mean() if n else float("nan")
    avg = g.rating.mean()
    resp = g.owner_response.mean() if len(g) else float("nan")
    demand = guests.intent.isin(nlp.DEMAND_INTENTS).sum()
    sites = g.platform.nunique()

    ts = theme_stats(m[m.platform.isin(REVIEW_SITES)] if len(g) else m)
    ts_big = ts[ts.n >= 20]
    insights = []
    if len(ts_big):
        best = ts_big.sort_values("pos", ascending=False).iloc[0]
        insights.append(("Guests love", best.name,
                         f"{best.pos:.0%} of {int(best.n):,} mentions are positive."))
        worst = ts_big.assign(score=ts_big.neg * ts_big.n).sort_values("score", ascending=False).iloc[0]
        insights.append(("Fix first", worst.name,
                         f"{worst.neg:.0%} of {int(worst.n):,} mentions are negative, the largest pool of complaints."))
    if demand:
        top_intent = guests[guests.intent.isin(nlp.DEMAND_INTENTS)].intent.value_counts().index[0]
        insights.append(("Demand on social", f"{demand:,} enquiries",
                         f"Guests asking to book, for prices or for directions. Most common: {top_intent.lower()}."))

    return html.Div([
        page_header("Overview", "How guests talk about La Cabana across review sites, Instagram and Facebook."),
        html.Div([
            kpi("Guest voices", f"{n:,}", "reviews and comments"),
            kpi("Average rating", "–" if avg != avg else f"{avg:.2f} ★", f"{len(g):,} reviews on {sites} site{'s' if sites != 1 else ''}"),
            kpi("Positive", pct(pos), "of all guest voices", "pos"),
            kpi("Negative", pct(neg), "of all guest voices", "neg"),
            kpi("Owner replies", pct(resp), "of reviews answered"),
            kpi("Social enquiries", f"{demand:,}", "booking, price, location"),
        ], className="kpi-row"),
        html.Div([html.Div([html.Div(k, className="insight-kicker"), html.Div(t, className="insight-title"),
                            html.Div(b, className="insight-body")], className="insight")
                  for k, t, b in insights], className="insight-row"),
        html.Div([
            card("Guest voices per year", graph(ch.volume_by_year(guests)),
                 "Reviews and comments. Travel sites = TripAdvisor, MakeMyTrip, Booking.com, Agoda and Goibibo (2024 onwards)."),
            card("Rating over time", graph(ch.rating_by_year(guests)),
                 "Average stars per year across review sites (years with 10+ reviews). Google gives only relative dates, so years are approximate."),
        ], className="grid-2"),
        html.Div([
            card("Rating by review site", graph(ch.rating_by_site(guests)),
                 "Average stars and number of reviews. Booking.com and Agoda score out of 10, shown here out of 5."),
            card("Star rating distribution", graph(ch.rating_distribution(guests)), "All review sites"),
        ], className="grid-2"),
        card("Sentiment by channel", graph(ch.sentiment_mix(guests, "channel", ch.CHANNELS)),
             "Review sites use the star rating; social comments use the words and emoji."),
    ])


def page_drivers(v, m, p):
    g = v[v.platform.isin(REVIEW_SITES) & v.rating.notna()]
    overall = g.rating.mean() if len(g) else 4.0
    return html.Div([
        page_header("Experience drivers", "Which parts of the stay guests talk about, and how each one moves the rating."),
        html.Div([
            card("What guests talk about", graph(ch.theme_butterfly(m)),
                 "Mentions of each theme, split by the tone of the sentence that mentions it."),
            card("How much each theme moves the rating", graph(ch.theme_rating_impact(m, overall)),
                 "Average rating when a theme is praised vs criticised. A wide gap means it matters a lot to guests."),
        ], className="grid-2"),
        html.Div([
            card("Sub-ratings", graph(ch.subratings_trend(v)),
                 "Average Rooms, Service and Location scores per year, where guests gave them (Google and TripAdvisor)."),
            card("Hotel highlights guests tagged", graph(ch.highlights_impact(v)),
                 "Average rating of reviews tagged with each highlight on Google."),
        ], className="grid-2"),
    ])


def quotes_table(rows: pd.DataFrame, tid: str):
    data = rows.assign(
        date=rows.date.dt.strftime("%b %Y"),
        rating=rows.rating.map(lambda r: "" if r != r else "★" * int(r)),
        themes=rows.themes.map(lambda t: ", ".join(t)),
    )[["date", "platform", "rating", "themes", "text"]].to_dict("records")
    return dash_table.DataTable(
        id=tid, data=data, page_size=8, sort_action="native",
        columns=[{"name": "When", "id": "date"}, {"name": "Platform", "id": "platform"},
                 {"name": "Rating", "id": "rating"}, {"name": "Themes", "id": "themes"},
                 {"name": "What the guest said", "id": "text"}],
        style_as_list_view=True, style_cell={"textAlign": "left", "whiteSpace": "normal", "height": "auto",
                                             "fontFamily": "Inter, sans-serif", "fontSize": 13, "padding": "10px 8px",
                                             "color": ch.INK, "border": "none", "borderBottom": f"1px solid {ch.GRID}"},
        style_header={"fontWeight": 600, "backgroundColor": ch.SAND, "color": ch.INK_SOFT, "borderBottom": f"1px solid {ch.GRID}"},
        style_cell_conditional=[{"if": {"column_id": "text"}, "width": "55%"},
                                {"if": {"column_id": "rating"}, "color": ch.GOLD, "width": "80px"},
                                {"if": {"column_id": "date"}, "width": "80px"}],
    )


def page_pain(v, m, p):
    g = v[v.platform.isin(REVIEW_SITES) & v.rating.notna()]
    overall = g.rating.mean() if len(g) else 4.0
    neg = m[m.tone == "Negative"]
    top = neg.theme.value_counts().index.tolist()[:4]
    themes = sorted(neg.theme.unique())
    return html.Div([
        page_header("Pain points", "Where guests are let down, ranked by how many complain and how much it costs in stars."),
        html.Div([
            card("Fix first", graph(ch.fix_first(m, overall)),
                 "Negative mentions weighted by how far the rating falls when the theme is criticised."),
            card("Share of mentions that are negative", graph(ch.pain_trends(m, top)),
                 "The four themes with the most complaints, per year (years with 8+ mentions)."),
        ], className="grid-2"),
        card("What unhappy guests said", html.Div([
            html.Div([
                dcc.Dropdown(id="pain-theme", options=[{"label": t, "value": t} for t in themes],
                             placeholder="All themes", clearable=True, className="dd"),
            ], className="toolbar"),
            html.Div(id="pain-quotes"),
        ]), "Most recent negative reviews first (1–3 stars, or a criticised theme)."),
    ])


def page_social(v, m, p):
    social = v[v.platform.isin(["Instagram", "Facebook"]) & (v.role == "Guest")]
    reels = p[(p.platform == "Instagram") & p.views.notna()]
    demand = social.intent.isin(nlp.DEMAND_INTENTS).sum()
    replies = v[v.platform.isin(["Instagram", "Facebook"]) & (v.role == "Resort")]
    top = reels.sort_values("views", ascending=False).head(8)
    top_rows = [html.Tr([
        html.Td(r.posted.strftime("%d %b %Y")), html.Td(r.by),
        html.Td(f"{r.views:,.0f}", className="num"), html.Td(f"{0 if r.likes != r.likes else r.likes:,.0f}", className="num"),
        html.Td(html.A((r.caption[:70] + "…") if len(r.caption) > 70 else (r.caption or "Open reel"),
                       href=r.link, target="_blank", rel="noopener")),
    ]) for r in top.itertuples()]
    return html.Div([
        page_header("Social & demand", "What Instagram and Facebook audiences say, and the booking demand hiding in the comments."),
        html.Div([
            kpi("Social comments", f"{len(social):,}", "from guests and followers"),
            kpi("Enquiries", f"{demand:,}", "booking, price, location, questions"),
            kpi("Resort replies", f"{len(replies):,}", "visible replies by La Cabana"),
            kpi("Posts tracked", f"{len(p):,}", "Instagram and Facebook posts and reels"),
            kpi("Median reel views", "–" if reels.empty else f"{reels.views.median():,.0f}", "Instagram, last 6 months"),
        ], className="kpi-row"),
        html.Div([
            card("Enquiries per quarter", graph(ch.demand_by_quarter(social)),
                 "Comments asking to book, about prices or packages, or where the resort is. Each one is a lead."),
            card("What commenters want", graph(ch.intent_mix(social)), "All guest comments by intent"),
        ], className="grid-2"),
        html.Div([
            card("Reel reach", graph(ch.reel_scatter(p)),
                 "Instagram reels from the last 6 months. Hover for the caption."),
            card("Top reels by views", html.Table([
                html.Thead(html.Tr([html.Th("Posted"), html.Th("By"), html.Th("Views", className="num"),
                                    html.Th("Likes", className="num"), html.Th("Reel")])),
                html.Tbody(top_rows)], className="simple-table") if top_rows else html.P("No reels in this range.", className="muted"),
                "Instagram, ranked by plays"),
        ], className="grid-2"),
        html.Div([
            card("Instagram posting activity", graph(ch.posting_activity(p)), "Posts per year by format"),
            card("Typical likes per post", graph(ch.median_likes(p)), "Median likes on Instagram posts per year (approximate counts)"),
        ], className="grid-2"),
    ])


def page_segments(v, m, p):
    guests = v[v.role == "Guest"]
    g = guests[guests.platform.isin(REVIEW_SITES)]
    lg = g[g.platform == "Google"].groupby("local_guide").rating.agg(["mean", "size"])
    lg_txt = ""
    if True in lg.index and False in lg.index:
        lg_txt = (f"On Google, Local Guides rate {lg.loc[True, 'mean']:.2f} ★ on average ({lg.loc[True, 'size']:,} reviews), "
                  f"other reviewers {lg.loc[False, 'mean']:.2f} ★ ({lg.loc[False, 'size']:,}).")
    tagged = g.travel_group.notna().sum()
    return html.Div([
        page_header("Guest segments", "How families, couples, friends and business travellers experience the resort."),
        html.P(f"Based on the {tagged:,} reviews where guests said who they travelled with. {lg_txt}", className="note"),
        html.Div([
            card("Rating by travel group", graph(ch.segment_rating(g, "travel_group", ["Family", "Couple", "Friends", "Solo"]))),
            card("Rating by trip type", graph(ch.segment_rating(g, "trip_type", ["Vacation", "Business"]))),
        ], className="grid-2"),
        html.Div([
            card("Sentiment by travel group", graph(ch.sentiment_mix(g[g.travel_group.notna()], "travel_group",
                                                                     ["Family", "Couple", "Friends", "Solo"]))),
            card("What each group talks about", graph(ch.segment_theme_heatmap(g, m)),
                 "Share of each group's reviews that mention the theme"),
        ], className="grid-2"),
    ])


def staff_for(v):
    return S_ALL[S_ALL.id.isin(v.id)]


def page_staff(v, m, p):
    g = v[v.platform.isin(REVIEW_SITES) & (v.role == "Guest")]
    written = g[g.has_text]
    s = staff_for(g)
    named = written[written.id.isin(s.id)]
    others = written[~written.id.isin(s.id)]
    overall = g.rating.mean() if len(g) else 4.0
    people = s.staff.value_counts()
    praised = (s.tone == "Praised").mean() if len(s) else float("nan")
    crit = int((s.tone == "Criticised").sum())
    lead_txt = ""
    if len(named) and len(others):
        lead_txt = (f"Reviews that name a staff member average {named.rating.mean():.2f} ★, "
                    f"against {others.rating.mean():.2f} ★ for written reviews that name nobody.")
    return html.Div([
        page_header("Staff recognition", "Which team members guests name in their reviews on every review site, and the stars those reviews give."),
        html.P([lead_txt, " One review can name several people, and its stars rate the whole stay, so read a person's "
                "average as the rating of the stays they were part of, not a score for them alone. "
                "Names are matched from staff_roster.csv, which lists each person's spellings."], className="note"),
        html.Div([
            kpi("Reviews naming staff", f"{len(named):,}", f"{pct(len(named) / len(written)) if len(written) else '–'} of written reviews"),
            kpi("Team members named", f"{len(people):,}", f"{int((people >= 3).sum())} named 3+ times"),
            kpi("Avg ★ when staff named", "–" if named.empty else f"{named.rating.mean():.2f} ★",
                "–" if others.empty else f"vs {others.rating.mean():.2f} ★ when not"),
            kpi("Praised", pct(praised), "of all staff mentions", "pos"),
            kpi("Criticised", f"{crit:,}", "mentions", "neg" if crit else None),
        ], className="kpi-row"),
        html.Div([
            card("Who guests name", graph(ch.staff_mentions(s)),
                 "The 20 people named most often. Praised or criticised is read from the sentence that names them."),
            card("Stars given in reviews that name them", graph(ch.staff_rating(s, overall)),
                 "Average rating of those reviews, for people named in 3+ reviews. Dotted line: all reviews."),
        ], className="grid-2"),
        html.Div([
            card("Recognition by team", graph(ch.staff_teams(s)), "All mentions of a team's members"),
            card("Share of reviews that name someone", graph(ch.staff_share_trend(g, s)),
                 "Written reviews per year, all review sites (years with 20+ reviews)"),
        ], className="grid-2"),
        card("Individual contribution", staff_leaderboard(s), "Sort by any column. Export downloads the table as CSV."),
        card("What guests said about them", html.Div([
            html.Div([dcc.Dropdown(id="staff-person", options=[{"label": f"{n} ({c})", "value": n} for n, c in people.items()],
                                   value=people.index[0] if len(people) else None, clearable=False, className="dd"),
                      dcc.Dropdown(id="staff-tone", options=ch.STAFF_TONES[::-1], multi=True, placeholder="Praised / criticised",
                                   className="dd")], className="toolbar"),
            html.Div(id="staff-quotes"),
        ]), "The sentences that name the person, newest first."),
    ])


def staff_leaderboard(s):
    if s.empty:
        return html.P("No staff named in reviews for these filters.", className="muted")
    d = s.groupby(["staff", "team"]).agg(
        n=("id", "size"), avg=("rating", "mean"), five=("rating", lambda r: (r == 5).mean()),
        praised=("tone", lambda t: int((t == "Praised").sum())), crit=("tone", lambda t: int((t == "Criticised").sum())),
        solo=("others", lambda o: int((o == 0).sum())), last=("date", "max")).reset_index()
    d = d.sort_values(["n", "avg"], ascending=False)
    data = [{"staff": r.staff, "team": r.team, "n": int(r.n), "avg": round(r.avg, 2), "five": round(r.five * 100),
             "praised": r.praised, "crit": r.crit, "solo": r.solo,
             "last": "" if pd.isna(r.last) else r.last.strftime("%b %Y")} for r in d.itertuples()]
    return dash_table.DataTable(
        id="staff-table", data=data, page_size=12, sort_action="native", export_format="csv", export_headers="display",
        columns=[{"name": "Name", "id": "staff"}, {"name": "Team", "id": "team"},
                 {"name": "Reviews naming them", "id": "n", "type": "numeric"},
                 {"name": "Avg ★", "id": "avg", "type": "numeric"}, {"name": "5 ★ %", "id": "five", "type": "numeric"},
                 {"name": "Praised", "id": "praised", "type": "numeric"},
                 {"name": "Criticised", "id": "crit", "type": "numeric"},
                 {"name": "Only person named", "id": "solo", "type": "numeric"},
                 {"name": "Last named", "id": "last"}],
        style_as_list_view=True,
        style_cell={"textAlign": "left", "fontFamily": "Inter, sans-serif", "fontSize": 13, "padding": "9px 8px",
                    "color": ch.INK, "border": "none", "borderBottom": f"1px solid {ch.GRID}"},
        style_header={"fontWeight": 600, "backgroundColor": ch.SAND, "color": ch.INK_SOFT, "whiteSpace": "normal"},
        style_data_conditional=[
            {"if": {"filter_query": "{crit} > 0", "column_id": "crit"}, "color": ch.NEG, "fontWeight": 600},
            {"if": {"column_id": "avg"}, "color": ch.GOLD, "fontWeight": 600},
        ],
    )


def page_explorer(v, m, p):
    themes = list(nlp.THEMES)
    return html.Div([
        page_header("Review explorer", "Search and read every review and comment. Export what you filter."),
        card("All guest voices", html.Div([
            html.Div([
                dcc.Input(id="ex-search", type="search", placeholder="Search words, e.g. breakfast, wedding, AC",
                          debounce=True, className="search"),
                dcc.Dropdown(id="ex-sentiment", options=ch.SENTIMENT_ORDER[::-1], multi=True, placeholder="Sentiment", className="dd"),
                dcc.Dropdown(id="ex-theme", options=themes, multi=True, placeholder="Themes", className="dd"),
                dcc.Dropdown(id="ex-rating", options=[{"label": f"{i} ★", "value": i} for i in range(5, 0, -1)],
                             multi=True, placeholder="Stars", className="dd dd-small"),
            ], className="toolbar"),
            html.Div(id="ex-count", className="muted"),
            dash_table.DataTable(
                id="ex-table", page_size=15, sort_action="native", export_format="csv", export_headers="display",
                columns=[{"name": "When", "id": "date"}, {"name": "Platform", "id": "platform"},
                         {"name": "Stars", "id": "rating"}, {"name": "Sentiment", "id": "sentiment"},
                         {"name": "Themes", "id": "themes"}, {"name": "Intent", "id": "intent"},
                         {"name": "Text", "id": "text"}],
                style_as_list_view=True,
                style_cell={"textAlign": "left", "whiteSpace": "normal", "height": "auto", "fontFamily": "Inter, sans-serif",
                            "fontSize": 13, "padding": "10px 8px", "color": ch.INK, "border": "none",
                            "borderBottom": f"1px solid {ch.GRID}", "maxWidth": "560px"},
                style_header={"fontWeight": 600, "backgroundColor": ch.SAND, "color": ch.INK_SOFT},
                style_data_conditional=[
                    {"if": {"filter_query": '{sentiment} = "Negative"', "column_id": "sentiment"}, "color": ch.NEG, "fontWeight": 600},
                    {"if": {"filter_query": '{sentiment} = "Positive"', "column_id": "sentiment"}, "color": ch.POS, "fontWeight": 600},
                ],
                style_cell_conditional=[{"if": {"column_id": "text"}, "width": "45%"},
                                        {"if": {"column_id": "date"}, "width": "100px", "whiteSpace": "nowrap"}],
            ),
        ])),
    ])


def page_trends(v, m, p):
    themes = list(nlp.THEMES)
    return html.Div([
        page_header("Trends over time", "How volume, ratings, sentiment and themes move from period to period."),
        html.Div([
            html.Div([html.Label("View by", className="filter-label"),
                      dcc.RadioItems(id="trend-freq", options=[{"label": "Year", "value": "Y"}, {"label": "Quarter", "value": "Q"},
                                                               {"label": "Month", "value": "M"}],
                                     value="Y", inline=True, className="chips")], className="filter"),
            html.P("Google shows review dates only as \"a month ago\" or \"3 years ago\", so quarter and month views "
                   "are reliable for the last year; older Google reviews are placed by year only. MakeMyTrip and Goibibo "
                   "give the month of stay, not of the review. The other review sites start in 2024.",
                   className="muted trend-note"),
        ], className="toolbar trend-toolbar"),
        html.Div([
            card("Guest voices per period", dcc.Graph(id="tr-volume", config=ch.CONFIG), "Reviews and comments by channel"),
            card("Rating per period", dcc.Graph(id="tr-rating", config=ch.CONFIG),
                 "Average stars (periods with 5+ reviews). Dotted line: average over the whole range."),
        ], className="grid-2"),
        html.Div([
            card("Net sentiment per period", dcc.Graph(id="tr-net", config=ch.CONFIG),
                 "Positive share minus negative share, per channel (periods with 10+ voices)."),
            card("One theme over time", html.Div([
                dcc.Dropdown(id="trend-theme", options=themes, value="Food & Dining", clearable=False, className="dd"),
                dcc.Graph(id="tr-theme", config=ch.CONFIG)]), "Positive mentions above the line, negative below."),
        ], className="grid-2"),
        card("Themes over time", html.Div([
            dcc.RadioItems(id="trend-heat", options=[{"label": "Share of guests mentioning it", "value": "share"},
                                                     {"label": "Share of mentions that are negative", "value": "neg"}],
                           value="share", inline=True, className="chips"),
            dcc.Graph(id="tr-heat", config=ch.CONFIG)]),
            "Darker = more. Hover a cell for the numbers. Periods with too few voices are left out."),
    ])


PAGES = {"/": page_overview, "/trends": page_trends, "/drivers": page_drivers, "/pain": page_pain, "/social": page_social,
         "/segments": page_segments, "/staff": page_staff, "/explorer": page_explorer}


# ------------------------------------------------------------------- layout
def serve_layout():
    user = session.get("user", "")
    marks = {y: str(y) for y in YEARS if y % 2 == 0 or y in (Y_MIN, Y_MAX)}
    return html.Div([
        dcc.Location(id="url"),
        html.Aside([
            html.Div(html.Img(src="/assets/logo-light.svg", alt="La Cabana Beach & Spa"), className="brand"),
            html.Div("Guest Insights", className="brand-sub"),
            html.Nav(id="nav", className="nav"),
            html.Div([
                html.Div(f"Data: {DATA.source}", className="side-meta"),
                html.Div("Ashwem, North Goa", className="side-meta"),
            ], className="side-foot"),
        ], className="sidebar"),
        html.Main([
            html.Header([
                html.Div([
                    html.Label("Years", className="filter-label"),
                    dcc.RangeSlider(id="f-years", min=Y_MIN, max=Y_MAX, step=1, value=[Y_MIN, Y_MAX], marks=marks,
                                    allowCross=False),
                ], className="filter filter-years"),
                html.Div([
                    html.Label("Sources", className="filter-label"),
                    dcc.Dropdown(id="f-platforms", options=PLATFORMS, value=[], multi=True, placeholder="All sources",
                                 className="dd dd-sources"),
                ], className="filter", id="platform-filter"),
                html.Div(id="scope-chip", className="filter", style={"display": "none"}),
                html.Div([
                    html.Span(user, className="user"),
                    *([html.A("Data", href="/admin/data", className="datalink")] if user in config.ADMINS else []),
                    html.A("Sign out", href="/logout", className="signout"),
                ], className="userbox"),
            ], className="topbar"),
            dcc.Loading(html.Div(id="page"), type="dot", color=ch.OCEAN, delay_show=250),
            html.Footer(
                "Sentiment and themes come from the data file's analysis (rule-based by default); Google review dates are "
                "approximate (Google shows relative dates). A review posted on several sites is counted once. "
                "Social counts are what was visible when the data was collected.",
                className="footnote"),
        ], className="main"),
    ], className="shell")


app.layout = serve_layout


@app.callback(Output("nav", "children"), Input("url", "pathname"))
def nav(path):
    return [dcc.Link(label, href=href, className="nav-link active" if path == href else "nav-link")
            for href, label in NAV]


@app.callback(Output("page", "children"),
              Input("url", "pathname"), Input("f-years", "value"), Input("f-platforms", "value"))
def render(path, years, platforms):
    path = path or "/"
    builder = PAGES.get(path)
    if builder is None:
        return html.Div([page_header("Page not found", "Pick a page from the menu.")])
    v, m, p = filtered(years, scope_for(path) or platforms)
    page = builder(v, m, p)
    # add the "Data used" badge under the page title
    header = page.children[0]
    y0, y1 = years or (Y_MIN, Y_MAX)
    guests = v[v.role == "Guest"]
    detail = f"{len(guests):,} {'reviews' if scope_for(path) == REVIEWS else 'voices'} · {y0}–{y1}"
    header.children.append(html.Div([html.Span("Data used", className="scope-tag"),
                                     html.Span(scope_label(path, platforms)), html.Span(detail, className="scope-detail")],
                                    className="scope-badge"))
    return page


@app.callback(Output("platform-filter", "style"), Output("scope-chip", "children"), Output("scope-chip", "style"),
              Input("url", "pathname"))
def platform_toggle(path):
    scope = scope_for(path)
    if scope is None:
        return {}, "", {"display": "none"}
    text = "Review sites only" if scope == REVIEWS else "Instagram + Facebook only"
    return {"display": "none"}, [html.Span("Sources", className="filter-label"), html.Span(text, className="scope-pill")], {}


@app.callback(Output("tr-volume", "figure"), Output("tr-rating", "figure"), Output("tr-net", "figure"),
              Output("tr-theme", "figure"), Output("tr-heat", "figure"),
              Input("trend-freq", "value"), Input("trend-theme", "value"), Input("trend-heat", "value"),
              Input("f-years", "value"), Input("f-platforms", "value"))
def trends(freq, theme, heat, years, platforms):
    v, m, _ = filtered(years, platforms)
    guests = v[v.role == "Guest"]
    return (ch.trend_volume(guests, freq), ch.trend_rating(guests, freq), ch.trend_net_sentiment(guests, freq),
            ch.trend_theme_tone(m, guests, theme, freq), ch.trend_theme_heatmap(m, guests, freq, heat))


@app.callback(Output("pain-quotes", "children"),
              Input("pain-theme", "value"), State("f-years", "value"), State("f-platforms", "value"))
def pain_quotes(theme, years, platforms):
    v, m, _ = filtered(years, REVIEWS)
    neg_ids = m[m.tone == "Negative"]
    if theme:
        neg_ids = neg_ids[neg_ids.theme == theme]
    # Negative overall, or a criticised theme in a review that is not 4-5 stars.
    not_happy = v.rating.isna() | (v.rating <= 3)
    rows = v[(v.role == "Guest") & v.has_text & ((v.sentiment == "Negative") | (v.id.isin(neg_ids.id) & not_happy))]
    if theme:
        rows = rows[rows.id.isin(neg_ids.id)]
    rows = rows.sort_values(["date", "rating"], ascending=[False, True]).head(200)
    if rows.empty:
        return html.P("No negative feedback for this selection.", className="muted")
    return quotes_table(rows, "pain-table")


@app.callback(Output("staff-quotes", "children"),
              Input("staff-person", "value"), Input("staff-tone", "value"), State("f-years", "value"))
def staff_quotes(person, tones, years):
    v, _, _ = filtered(years, REVIEWS)
    s = staff_for(v)
    s = s[s.staff == person]
    if tones:
        s = s[s.tone.isin(tones)]
    if s.empty:
        return html.P("No reviews for this selection.", className="muted")
    s = s.sort_values(["date", "rating"], ascending=[False, True])
    data = [{"date": "" if pd.isna(r.date) else r.date.strftime("%b %Y"),
             "rating": "" if r.rating != r.rating else "★" * int(r.rating), "tone": r.tone,
             "others": "" if not r.others else f"+{r.others}", "text": r.snippet,
             "platform": getattr(r, "platform", "")} for r in s.itertuples()]
    return dash_table.DataTable(
        id="staff-quote-table", data=data, page_size=8,
        columns=[{"name": "When", "id": "date"}, {"name": "Site", "id": "platform"},
                 {"name": "Rating", "id": "rating"}, {"name": "Tone", "id": "tone"},
                 {"name": "Others named", "id": "others"}, {"name": "What the guest said", "id": "text"}],
        style_as_list_view=True,
        style_cell={"textAlign": "left", "whiteSpace": "normal", "height": "auto", "fontFamily": "Inter, sans-serif",
                    "fontSize": 13, "padding": "10px 8px", "color": ch.INK, "border": "none",
                    "borderBottom": f"1px solid {ch.GRID}"},
        style_header={"fontWeight": 600, "backgroundColor": ch.SAND, "color": ch.INK_SOFT},
        style_data_conditional=[
            {"if": {"filter_query": '{tone} = "Criticised"', "column_id": "tone"}, "color": ch.NEG, "fontWeight": 600},
            {"if": {"filter_query": '{tone} = "Praised"', "column_id": "tone"}, "color": ch.POS, "fontWeight": 600},
        ],
        style_cell_conditional=[{"if": {"column_id": "text"}, "width": "62%"},
                                {"if": {"column_id": "rating"}, "color": ch.GOLD, "width": "80px"},
                                {"if": {"column_id": "date"}, "width": "80px"}],
    )


@app.callback(Output("ex-table", "data"), Output("ex-count", "children"),
              Input("ex-search", "value"), Input("ex-sentiment", "value"), Input("ex-theme", "value"),
              Input("ex-rating", "value"), Input("f-years", "value"), Input("f-platforms", "value"))
def explorer(search, sentiments, themes, ratings, years, platforms):
    v, _, _ = filtered(years, platforms)
    v = v[(v.role == "Guest") & v.has_text]
    if search:
        v = v[v.text.str.contains(search, case=False, regex=False)]
    if sentiments:
        v = v[v.sentiment.isin(sentiments)]
    if themes:
        v = v[v.themes.map(lambda t: any(x in t for x in themes))]
    if ratings:
        v = v[v.rating.isin(ratings)]
    v = v.sort_values("date", ascending=False)
    data = v.assign(
        date=v.date.dt.strftime("%Y-%m-%d"),
        rating=v.rating.map(lambda r: "" if r != r else int(r)),
        themes=v.themes.map(", ".join),
        intent=v.intent.fillna(""),
    )[["date", "platform", "rating", "sentiment", "themes", "intent", "text"]].to_dict("records")
    return data, f"{len(data):,} matching reviews and comments"


if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8050")),
            debug=os.environ.get("DASH_DEBUG") == "1")
