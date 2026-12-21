# La Cabana Beach & Spa · Guest Insights dashboard

A client-facing voice-of-customer dashboard (Plotly Dash) for La Cabana Beach & Spa,
Ashwem, North Goa, with a sign-in page. Built from scratch, separate from `voc-platform`.

It shows reviews from Google, TripAdvisor, MakeMyTrip, Booking.com, Agoda and Goibibo, plus
Instagram and Facebook comments, posts and reels, from the social comments workbook
(`La Cabana Social Comments*.xlsx`). A review posted on several sites is counted once.

**Data flow:** workbook → `build_pickle.py` or the notebook `Notebooks/Build_and_Verify_Dashboard_Pickle.ipynb`
(where you can change the analysis) → a checked data file `lacabana_data….pkl` → uploaded by an admin
on the dashboard's Data page. The file format is in [docs/pickle-format.md](docs/pickle-format.md).

## Pages

| Page | What it answers |
|---|---|
| Overview | Volume, average rating, rating by review site, sentiment by channel, owner reply rate, social enquiries, three headline insights |
| Trends over time | Volume, rating, net sentiment and themes by year, quarter or month |
| Experience drivers | Which themes guests talk about, how far each one moves the rating, sub-ratings, Google hotel highlight tags |
| Pain points | "Fix first" ranking (negative mentions × rating drop), complaint trends, unhappy guest quotes |
| Social & demand | Booking / price / location enquiries per quarter, comment intent, reel reach, top reels, posting activity |
| Guest segments | Families, couples, friends, solo; vacation vs business; Local Guides |
| Staff recognition | Staff members guests name in reviews on any review site: mentions, stars of those reviews, praise vs criticism, quotes |
| Review explorer | Search and filter every review and comment, export to CSV |

Each page shows a **Data used** label. Experience drivers, Pain points, Guest segments and Staff recognition use
the six review sites (star ratings are the main measure); Social & demand uses Instagram and
Facebook only. On those pages the sources filter is replaced by a fixed label.
Overview, Trends and the Review explorer use all sources and keep the sources filter. The year
range applies everywhere.

## Run it (Windows)

```powershell
cd "C:\Users\Pawel Sogra\Desktop\Work\VerbatimDashboard\VOC-LA-Cabana\lacabana-dashboard"
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python set_password.py        # creates your login and a SECRET_KEY in .env
python app.py                 # open http://127.0.0.1:8050
```

The app uses the newest `data/lacabana_data*.pkl` if there is one (or `LACABANA_PICKLE` in `.env`).
Otherwise it reads the newest `La Cabana Social Comments*.xlsx` in `../data/` (that is,
`VOC-LA-Cabana\data`) or `./data/` with the built-in analysis (`LACABANA_WORKBOOK` picks another
file); those results are cached in `.cache/`.

## Build and check the data file

```powershell
python build_pickle.py                       # newest workbook -> data\lacabana_data.pkl, then checks it
python build_pickle.py --verify data\lacabana_data.pkl
python -m pytest tests                       # the test cases
```

Or open `Notebooks/Build_and_Verify_Dashboard_Pickle.ipynb`: it builds the file, shows the
column contract, has a cell to swap in your own analysis, saves, re-loads it the way the server
does and runs the tests.

For a shared server use a production server instead of `python app.py`:
`waitress-serve --port=8050 app:server` (Windows) or `gunicorn app:server` (Linux),
behind HTTPS.

## Deploy on Render

See [docs/deploy-render.md](docs/deploy-render.md). The data stays out of git: admins upload the
data file at `/admin/data` and it is kept on a Render disk. Production entry point: `gunicorn wsgi:app`.

## Sign-in

* Users live in `.env` as `DASHBOARD_USERS=name=hash;name2=hash2`. Run
  `python set_password.py` again to add a user or change a password. Only password
  hashes are stored.
* Five wrong passwords from one address pause sign-in for 5 minutes.
* Sessions end after `SESSION_MINUTES` (default 480) of inactivity, or on **Sign out**.
* `.env`, the workbook and the cache are in `.gitignore`: never commit them.

## How the analysis works

* **Sentiment**: reviews use the star rating (4–5 positive, 3 neutral, 1–2 negative; sites out of 10 are halved).
  Social comments use a word and emoji lexicon (English + Hinglish, with negation such as
  *not good* / *accha nahi*). See `lacabana/nlp.py`.
* **Themes**: 12 resort themes (Rooms & Cottages, Food & Dining, Staff & Service, Beach &
  Location, …) found by keywords. A theme's tone comes from the sentence that mentions it.
  Edit `THEMES` in `lacabana/nlp.py` to change them.
* **Staff recognition**: names are matched from `staff_roster.csv` (one row per person, spelling
  variants in `aliases` separated by `|`, a `team`, `match_case` for names that are also ordinary
  words, `ignore` for phrases to skip such as a reviewer signing with the same name). Edit it and
  restart the app to add people; `python -m lacabana.staff` lists likely names not in it yet.
  A mention is *praised* or *criticised* from the sentence that names the person (the stars decide
  when that sentence has no opinion words). A person's average is the rating of the whole stay.
* **Intent** for social comments comes from the workbook's own rule-based tags.
* Caveats: Google dates are approximate (Google shows only "3 years ago"), and rule-based
  text analysis misses sarcasm and context. Treat theme numbers as directional.

## Analysis notebook (NLP vs LLM)

`Notebooks/Dashboard_Metrics_and_LLM_vs_NLP.ipynb` recomputes every dashboard
metric and chart, labels all guest voices with Claude (`lacabana/llm.py`), saves an LLM-only dataset
to `.cache/data_llm.pkl` (the dashboard's own `.cache/data.pkl` is untouched) and compares the two.
Install `pip install -r requirements.txt` (includes `anthropic`, `ipykernel`, `nbformat`). It needs `ant auth login` or `ANTHROPIC_API_KEY` in `.env`, and sends nothing until `RUN_LLM = True`.
Labels are cached in `Notebooks/llm_cache/`.

## Files

```
app.py               Dash app, pages and callbacks
wsgi.py              server entry point (starts even before data is uploaded)
render.yaml          Render Blueprint (web service + disk)
lacabana/upload.py   /admin/data page for uploading the data file
lacabana/schema.py   data file format, checks, safe loading, save/verify helpers
build_pickle.py      builds and checks the data file from the workbook
tests/               test cases (python -m pytest tests)
docs/                deployment guide and data file format
set_password.py      creates logins in .env
lacabana/auth.py     sign-in page and session guard
lacabana/data.py     reads the workbook (all sites) into tidy tables; loads the data file
lacabana/nlp.py      sentiment, themes, intent rules
lacabana/staff.py    finds staff names in reviews (uses staff_roster.csv)
staff_roster.csv     staff names, spellings and teams
lacabana/llm.py      Claude labelling for the analysis notebook
lacabana/charts.py   brand palette and chart builders
assets/              styles, logo, favicon
```

The logo in `assets/` is a placeholder wordmark (`logo.svg` for light backgrounds,
`logo-light.svg` for the dark sidebar).
