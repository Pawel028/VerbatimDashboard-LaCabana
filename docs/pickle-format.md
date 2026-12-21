# The dashboard data file (pickle)

The dashboard reads one file, `lacabana_data….pkl`. Build it with `python build_pickle.py` or the notebook
`Notebooks/Build_and_Verify_Dashboard_Pickle.ipynb`, check it, then upload it on the dashboard's **Data** page
(admins only). The server checks it again before it replaces the current data.

## What the file holds

A Python dict (a *bundle*):

```python
{"format": "lacabana-dashboard", "version": 1, "source": "…", "built": "…", "pandas_version": "…", "notes": "…",
 "verbatims": DataFrame, "mentions": DataFrame, "posts": DataFrame, "staff": DataFrame or None}
```

Make it with `lacabana.schema.make_bundle(...)` and save it with `lacabana.schema.save_pickle(...)`, which refuses
to write a file that does not match. `staff` may be `None`: the server then finds staff names itself from
`staff_roster.csv`. Extra columns are allowed (a warning, not an error).

## Rules checked

* every column below is present, with the right type; columns marked *no* in *Empty ok* have no blanks
* values are in the allowed list or range (ratings are on a 1–5 scale; Booking.com and Agoda scores out of 10 are halved)
* `verbatims.id` is unique; every `mentions.id` and `staff.id` exists in `verbatims`
* `has_text` matches `text`, and `year` matches `date`
* for safety the server loads only the classes a pandas DataFrame needs; a pickle that asks for anything else is refused
* build the file with the same pandas version as the server, or an older one (a newer pandas can read older pickles, not the reverse)

## `verbatims`

| Column | Type | Empty ok | Allowed | Meaning |
|---|---|---|---|---|
| `id` | str | no |  | Unique id of the review or comment, e.g. GR-12, TA-5, IN-00012 |
| `platform` | str | no | Google, TripAdvisor, MakeMyTrip, Booking.com, Agoda, Goibibo, Instagram, Facebook | Site it came from |
| `channel` | str | no | Google, Travel sites, Facebook, Instagram | Google, Travel sites (the other review sites), Instagram or Facebook |
| `date` | datetime | yes |  | When it was written (approximate for Google) |
| `year` | int | yes |  | Year of date (pandas Int64) |
| `text` | str | no |  | The words, '' when the guest left only a rating |
| `rating` | float | yes | 1 to 5 | Stars on a 1-5 scale (sites out of 10 divided by 2); empty for social comments |
| `role` | str | no | Guest, Resort | Resort = the resort's own replies on social media |
| `score` | float | no | -1 to 1 | Text sentiment score, -1 (negative) to 1 (positive) |
| `sentiment` | str | yes | Positive, Neutral, Negative | Final label shown on the dashboard |
| `has_text` | bool | no |  | text is not empty |
| `words` | int | no |  | Number of words in text |
| `themes` | list | no |  | Themes found in the text, e.g. ['Food & Dining', 'Staff & Service'] |
| `intent` | str | yes |  | Social comments only: Booking enquiry, Price enquiry, Praise, ... |
| `trip_type` | str | yes | Vacation, Business | From the review site, if given |
| `travel_group` | str | yes | Family, Couple, Friends, Solo | From the review site, if given |
| `local_guide` | bool | no |  | Google Local Guide (False elsewhere) |
| `owner_response` | bool | no |  | The resort replied to the review |
| `sub_rooms` | float | yes | 1 to 5 | Sub-rating for rooms, if the site gives one |
| `sub_service` | float | yes | 1 to 5 | Sub-rating for service |
| `sub_location` | float | yes | 1 to 5 | Sub-rating for location |
| `highlights` | list | no |  | Google 'Hotel highlights' tags ([] elsewhere) |
| `likes` | float | yes |  | Likes on the review, if shown |
| `post_key` | str | yes |  | Social comments: key of the post or reel commented on |
| `link` | str | yes |  | Social comments: link to the post |

## `mentions`

| Column | Type | Empty ok | Allowed | Meaning |
|---|---|---|---|---|
| `id` | str | no |  | id of the verbatim the theme was found in |
| `platform` | str | no | Google, TripAdvisor, MakeMyTrip, Booking.com, Agoda, Goibibo, Instagram, Facebook | Same as the verbatim |
| `year` | int | yes |  | Same as the verbatim |
| `theme` | str | no |  | Theme name |
| `polarity` | float | no | -1 to 1 | Tone of the sentence mentioning the theme, -1 to 1 |
| `rating` | float | yes | 1 to 5 | Same as the verbatim |
| `tone` | str | no | Positive, Neutral, Negative | Positive / Neutral / Negative from polarity |

## `posts`

| Column | Type | Empty ok | Allowed | Meaning |
|---|---|---|---|---|
| `platform` | str | no | Instagram, Facebook | Instagram or Facebook |
| `key` | str | no |  | Post key from the workbook |
| `link` | str | yes |  | Link to the post |
| `posted` | datetime | yes |  | When it was posted |
| `format` | str | no |  | Reel or Photo / carousel |
| `by` | str | no | Resort's own, Creator / collab | Who posted it |
| `caption` | str | no |  | Caption text |
| `likes` | float | yes |  | Likes or reactions |
| `comments` | float | yes |  | Comment count |
| `shares` | float | yes |  | Shares |
| `views` | float | yes |  | Views (Instagram reels) |

## `staff` (optional)

| Column | Type | Empty ok | Allowed | Meaning |
|---|---|---|---|---|
| `id` | str | no |  | id of the review |
| `platform` | str | no | Google, TripAdvisor, MakeMyTrip, Booking.com, Agoda, Goibibo | Review site |
| `staff` | str | no |  | Name from staff_roster.csv |
| `team` | str | no |  | Team from staff_roster.csv |
| `date` | datetime | yes |  | Review date |
| `year` | int | yes |  | Review year |
| `rating` | float | yes | 1 to 5 | Review stars |
| `tone` | str | no | Praised, Neutral, Criticised | Praised / Neutral / Criticised |
| `snippet` | str | no |  | Sentences naming the person |
| `others` | int | no |  | How many other staff the same review names |

## Checking a file

```
python build_pickle.py --verify data/lacabana_data.pkl
python -m pytest tests                      # all test cases
LACABANA_TEST_PICKLE=data/lacabana_data.pkl python -m pytest tests   # also checks that file
```
