"""Project-wide settings for the KADER pipeline.

Every threshold that changes a number in the dashboard lives here, so a
change is one edit plus a rerun, and it shows up in the git history.
"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("KADER_DATA", ROOT / "data"))   # override for tests
RAW = DATA / "raw"
CANDIDATES = DATA / "candidates"
PROCESSED = DATA / "processed"
SEEDS = ROOT / "data" / "seeds" / "channel_seeds.csv"
CHANNEL_MASTER = DATA / "channel_master.xlsx"
LOGS = ROOT / "logs"

# ---- analysis window -------------------------------------------------------
WINDOW_START = date(2026, 1, 1)
MATURITY_DAYS = 14          # videos younger than this at freeze are left out
RECENT_DAYS = 90            # "recent" block used by Momentum

# ---- video rules -----------------------------------------------------------
SHORT_MAX_SECONDS = 180     # YouTube Shorts can be up to 3 minutes

# ---- eligibility -----------------------------------------------------------
MIN_VIDEOS = 8              # long, complete-stats videos in the window -> ranked
# Momentum needs both blocks; without them M is NULL for that channel and its
# weight is shared over the other components (same as S). Many big creators
# post mostly Shorts lately, so their recent long videos are few.
MIN_RECENT_VIDEOS = 3
MIN_OLDER_VIDEOS = 3
MIN_VALID_COMMENTS = 50     # below this, S is NULL for the channel

# ---- comment sample --------------------------------------------------------
COMMENT_VIDEOS_PER_CHANNEL = 10
COMMENTS_PER_ORDER = 50     # taken once by relevance and once by time

# ---- channel discovery -----------------------------------------------------
MIN_SUBSCRIBERS = 100_000
ACTIVE_SINCE = date(2026, 8, 1)   # last upload on or after this date
MIN_ARABIC_SHARE = 0.30
PICK_TOP = 7                # per category, by subscribers
PICK_MID = 3                # per category, from the 100K-1M band

CATEGORIES = {
    "S1": {"name_en": "Podcasts & Talk", "name_ar": "بودكاست وحوارات",
           "queries": ["بودكاست", "بودكاست حواري عربي"]},
    "S2": {"name_en": "Education, Science & Culture", "name_ar": "تعليم وعلوم وثقافة",
           "queries": ["تبسيط العلوم بالعربي", "قناة تعليمية بالعربي",
                       "وثائقي تاريخ بالعربي", "برمجة بالعربي", "ثقافة عامة ومعلومات"]},
    "S3": {"name_en": "Tech & Reviews", "name_ar": "تقنية ومراجعات",
           "queries": ["مراجعة هاتف", "تقنية بالعربي"]},
    "S4": {"name_en": "Entertainment, Comedy & Vlogs", "name_ar": "ترفيه وكوميديا وفلوجات",
           "queries": ["فلوج يومي", "كوميدي مقالب"]},
    "S5": {"name_en": "Business, Economy & Self-development", "name_ar": "أعمال واقتصاد وتطوير ذات",
           "queries": ["اقتصاد واستثمار", "ريادة الأعمال وتطوير الذات",
                       "تطوير الذات", "بيزنس بالعربي", "تمويل شخصي وادخار",
                       "تسويق ومبيعات بالعربي"]},
    "S6": {"name_en": "Gaming", "name_ar": "ألعاب",
           "queries": ["قيمنق", "ألعاب فيديو بالعربي"]},
}

# Words that point to channels the methodology leaves out
# (music, news, kids, religion, politics, TV networks).
EXCLUDE_KEYWORDS = [
    "music", "records", "أغاني", "اغاني", "كليب", "news", "أخبار", "اخبار",
    "kids", "أطفال", "اطفال", "كرتون", "cartoon", "spacetoon", "سبيستون",
    "quran", "قرآن", "قران", "تلاوة", "دعاء", "خطبة", "fatwa", "فتوى",
    "tv channel", "قناة فضائية", "mbc", "rotana", "روتانا",
]

SIZE_TIERS = [  # (upper bound exclusive, label)
    (100_000, "Nano"), (500_000, "Micro"), (2_000_000, "Mid"),
    (10_000_000, "Macro"), (float("inf"), "Mega"),
]

# Components that enter KII. S (sentiment) failed the accuracy gate in step 5c
# (macro-F1 below 0.60 against the gold set), so it is reported on its own and
# its weight is spread over the other four in proportion. See data/gold/sentiment_report.md.
KII_COMPONENTS = ["E", "R", "M", "C"]

PROFILES = {  # design weights in percent; components missing from KII_COMPONENTS or NULL drop out
    "Balanced":              {"E": 30, "R": 20, "M": 15, "C": 15, "S": 20},
    "Brand Awareness":       {"E": 15, "R": 40, "M": 25, "C": 10, "S": 10},
    "Community Trust":       {"E": 30, "R": 10, "M": 10, "C": 15, "S": 35},
    "Long-term Partnership": {"E": 20, "R": 15, "M": 10, "C": 35, "S": 20},
}

# Approximate Ramadan 2026 dates; check against an official calendar.
RAMADAN_2026 = (date(2026, 2, 18), date(2026, 3, 19))


def size_tier(subscribers: int | None) -> str | None:
    if subscribers is None:
        return None
    for bound, label in SIZE_TIERS:
        if subscribers < bound:
            return label
    return None
