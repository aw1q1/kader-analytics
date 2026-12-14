# KADER | كادِر

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB)
![SQL Server](https://img.shields.io/badge/SQL%20Server-Express-CC2927)
![Power BI](https://img.shields.io/badge/Power%20BI-Desktop-F2C811)
![Code license](https://img.shields.io/badge/Code-MIT-green)
![Data license](https://img.shields.io/badge/Data-CC%20BY--NC%204.0-lightgrey)

KADER ranks Arab YouTube creators by how their audience responds to their videos; subscriber count plays no part in the score. It collects public data through the YouTube Data API v3, scores every channel on five components and combines four of them into the KADER Impact Index (KII), a 0 to 100 score that a brand can weight toward its own campaign goal. The fifth, audience sentiment, is reported on its own.

This is the graduation project of team A7na G3anen Data w flos (Team ID 150, class group MNF5_DAT1_S1) in the DEPI Junior Data Analyst track. Python handles collection and scoring, SQL Server holds the warehouse, and Power BI carries a seven-page dashboard. The team presented it at the DEPI project discussion on 12 December 2026 and submitted the final version on 15 December 2026.

The full project documentation (planning, literature review, requirements, design, implementation, testing and a user manual for the dashboard) is in [docs/KADER_Project_Documentation.pdf](docs/KADER_Project_Documentation.pdf).

## Dashboard

The admin of the Power BI account we use has turned off Publish to web, so the report has no public link. The .pbix file is part of the submission package, and the seven pages below are screenshots of it after the data freeze.

### Overview
![Overview page](docs/img/p1_overview.png)

### Leaderboard
![Leaderboard page](docs/img/p2_leaderboard.png)

### Creator
![Creator page](docs/img/p3_creator.png)

### Categories
![Categories page](docs/img/p4_categories.png)

### Audience
![Audience page](docs/img/p5_audience.png)

### Content
![Content page](docs/img/p6_content.png)

### Methodology
![Methodology page](docs/img/p7_method.png)

## Scope

The study covers 60 channels, ten per category. In each category, the seven biggest qualifying channels by subscribers sit next to three from the 100K to 1M band. A channel qualifies when it has at least 100K subscribers, uploaded after 1 August 2026, and at least 30% of the letters in its name, description and latest video titles are Arabic. Every channel on the final list was then reviewed by hand for Arabic content and category fit.

| Code | Category |
|---|---|
| S1 | Podcasts & Talk |
| S2 | Education, Science & Culture |
| S3 | Tech & Reviews |
| S4 | Entertainment, Comedy & Vlogs |
| S5 | Business, Economy & Self-development |
| S6 | Gaming |

The data was frozen on 1 December 2026. KII uses videos published from 1 January to 17 November 2026; the last 14 days are left out so that every video has had at least two weeks to collect views. A video counts toward KII when it is longer than three minutes, was not a live stream and has complete statistics. A channel needs at least eight of these to be ranked, and all 60 qualify.

The pull holds 13,872 videos (13,274 inside the window, 3,909 of them long and not live) and 38,983 comments, of which 1,008 were flagged as spam.

## The KADER Impact Index

| Component | Raw value |
|---|---|
| E, engagement | Median of (likes + comments) / views over the channel's counted videos |
| R, reach | Median views per video |
| M, momentum | Median views of videos from the last 90 days divided by median views of older videos. Needs at least 3 of each, otherwise empty. |
| C, consistency | 0.5 × 1 / (1 + CV of days between uploads) + 0.5 × share of months with at least one upload |
| S, sentiment | (positive − negative) / classifiable comments. Needs at least 50 classifiable comments, otherwise empty. |

Each raw value is turned into a 0 to 100 score by percent rank across the ranked channels (the SQL `PERCENT_RANK` definition, times 100). KII is the weighted mean of the scores a channel has. When a component is empty, it drops out and the remaining weights are rescaled. In the current pull, 12 channels have no momentum score.

S is calculated and reported but does not count toward KII, because the sentiment model failed the accuracy check described below. Its weight is spread over E, R, M and C in proportion.

The design weights depend on what the brand wants from the campaign:

| Profile | E | R | M | C | S |
|---|---|---|---|---|---|
| Balanced | 30 | 20 | 15 | 15 | 20 |
| Brand Awareness | 15 | 40 | 25 | 10 | 10 |
| Community Trust | 30 | 10 | 10 | 15 | 35 |
| Long-term Partnership | 20 | 15 | 10 | 35 | 20 |

### Sentiment and the human check

Comments are labelled with [CAMeL-Lab/bert-base-arabic-camelbert-da-sentiment](https://huggingface.co/CAMeL-Lab/bert-base-arabic-camelbert-da-sentiment), a model trained on dialectal Arabic. Comments shorter than three words, written mostly in Latin script, or flagged as spam are marked unclassifiable and left out of S.

Before S could count, the model had to be checked against people. Two team members labelled the same 200 comments separately. Their agreement is measured with Cohen's kappa (0.61 or higher is the target), and the model is then scored by macro-F1 on the comments they agree on. At 0.70 or above S keeps its full weight; between 0.60 and 0.70 its weight drops to 10; below 0.60 it leaves KII and is shown as a separate indicator.

Result: kappa was 0.42 and the model's macro-F1 on the 120 agreed comments was 0.39, so S left KII. The model mostly fails on negative and neutral comments. Because the labellers agreed less than planned, `05c` also scores the model against each labeller alone (0.32 and 0.46) and with every disagreement settled in the model's favour (0.53). All three are under 0.60, so the decision holds either way.

## How the results are checked

- `sql/04_dq_tests.sql` runs nine pass/fail tests on the warehouse, for example that likes never exceed views, that every video has exactly one stats row and that profile weights sum to 100.
- `tests/test_reconciliation.py` compares the KII computed in Python with the KII computed by the SQL views, within 0.01. On the 1 December pull all 240 channel-profile pairs match.
- `scripts/06_monte_carlo.py` draws 10,000 weight sets around the Balanced profile (Dirichlet, concentration 20) and records how often each channel ranks first, in the top 3 and in the top 10. The Balanced leader ranks first in 65% of the draws and in the top 3 in 95%; the next two channels are close behind and swap places often.
- `scripts/05c_evaluate_sentiment.py` checks the sentiment model against the human gold set and writes the gate decision for S.

## Repository layout

```
docs/            project documentation (PDF) and dashboard screenshots
src/kader/       settings, YouTube API client, KII metrics
scripts/         numbered pipeline steps, 01 to 06
sql/             schema, load, views, data-quality tests, run_all.ps1
tests/           Python vs SQL reconciliation, fake data for offline runs
powerbi/theme/   Power BI colour theme
data/seeds/      starting list of channels for discovery
```

## Running the pipeline

You need Python 3.11 or newer, SQL Server Express with `sqlcmd`, and a YouTube Data API v3 key. The sentiment step (05b) also needs `transformers` and `torch`, both in `requirements.txt`; the CPU build of torch is enough. A full run uses about 8,200 units of the 10,000 daily quota.

```powershell
pip install -r requirements.txt
copy .env.example .env                       # then paste your key into .env

python scripts/01_discover_channels.py       # candidates -> data/candidates/
python scripts/01b_channel_review.py build   # review workbook; set include = 1 on the channels to keep
python scripts/01b_channel_review.py finalize   # -> data/channel_master.xlsx
python scripts/02_collect_data.py            # raw JSON -> data/raw/<freeze date>/
python scripts/03_build_tables.py            # star-schema CSVs -> data/processed/

$env:HF_HOME = "D:\hf_cache"                 # the sentiment model is about 450 MB
python scripts/05b_sentiment.py              # comment labels
python scripts/04_compute_kii.py             # KII in Python
python scripts/06_monte_carlo.py             # rank stability

.\sql\run_all.ps1                            # build the KADER database
python tests/test_reconciliation.py          # Python vs SQL
```

The gold set is drawn with `scripts/05_make_gold_set.py`. Once both labelled files are back in `data/gold/`, `scripts/05c_evaluate_sentiment.py` prints kappa, macro-F1 and the decision for S.

To test without an API key, point `KADER_DATA` at an empty folder, run `python tests/make_fake_raw.py`, then steps 03 and 04, `.\sql\run_all.ps1 -DataPath <folder>\processed` and the reconciliation test.

## Data and privacy

Raw API responses, comments, the gold set and the channel review files are kept out of this repository by `.gitignore`. They include text written by real people, so the team shares them in a private folder. The API key lives in `.env`, which git also ignores.

## Team

- Ali Eisawy, project lead: channel selection, data collection, KII, sentiment model, Power BI master file and merge, executive and methodology pages, documentation and presentation
- Sara Saeed: SQL Server warehouse, categories and podcasts page
- Nour Abo El-Leil: leaderboard page
- Marwan El-Malla: creator profile page with cost calculator, gold-set labelling
- Adham Menshawy: audience and sentiment page, gold-set labelling
- Habiba Salama: content strategy page

## License

Code is released under the [MIT License](LICENSE). Data and dashboards are licensed under CC BY-NC 4.0: free for education and other non-commercial use, with credit.
