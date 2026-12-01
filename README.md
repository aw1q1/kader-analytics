# كادِر | KADER 📊
### Arab Content Creators Analytics & Impact Intelligence

![Status](https://img.shields.io/badge/Status-Scoping%20%26%20Setup-orange)
![DEPI](https://img.shields.io/badge/DEPI-Junior%20Data%20Analyst-blue)
![Version](https://img.shields.io/badge/Version-v0.1--dev-blue)
![Code License](https://img.shields.io/badge/Code-MIT-green)
![Data License](https://img.shields.io/badge/Data-CC%20BY--NC%204.0-lightgrey)

منصة تحليلية مستقلة متخصصة في قياس وتأطير أداء صناع المحتوى والبودكاست في العالم العربي، بالاعتماد على التحليل الإحصائي وتتبع مؤشرات التأثير والنمو الفعلي لعام 2026.

---

## 📌 عن المشروع (About The Platform)
يهدف **كادِر** إلى تجاوز مقاييس المتابعة التقليدية (Vanity Metrics) من خلال صياغة نماذج تقييم كمية تزن تفاعل الجمهور العربي، جودة المحتوى، واستمرارية التأثير، لتقديم رؤى دقيقة تفيد صناع المحتوى، العلامات التجارية، والمهتمين باقتصاد صناع المحتوى.

المشروع حالياً في مرحلة **الإعداد والتأسيس الأولي (Phase 0: Scoping & Architecture)**؛ ويجري فحص مصادر البيانات وصياغة مؤشرات الأداء الأساسية (KPIs) واعتماد المعمارية الفنية للنظام.

---

## 👥 فريق العمل (Core Team)
* **Ali Eisawy** — Project Lead
* **Adham Menshawy** — Core Contributor / Analyst
* **Sara Saeed** — Core Contributor / Analyst
* **Habiba Salama** — Core Contributor / Analyst
* **Nour Abo El-Leil** — Core Contributor / Analyst
* **Marwan El-Malla** — Core Contributor / Analyst

---

## 📄 الترخيص (Licensing)
* **الكود البرمجي (Code):** مرخص بموجب **[MIT License](LICENSE)** للاستخدام والتطوير البرمجي الحر.
* **البيانات والتقارير (Data & Dashboards):** مرخصة بموجب **CC BY-NC 4.0** (للاستخدام التعليمي وغير التجاري فقط مع الإشارة للمصدر).

## Run the data pipeline

Requirements: Python 3.11+, SQL Server Express with `sqlcmd`, a YouTube Data API v3 key.

```powershell
pip install -r requirements.txt
copy .env.example .env          # then paste your key into .env
python scripts/01_discover_channels.py   # candidates -> data/candidates/channel_candidates.xlsx
# review the include column, save as data/channel_master.xlsx
python scripts/02_collect_data.py        # raw JSON -> data/raw/<freeze date>/
python scripts/03_build_tables.py        # star schema CSVs -> data/processed/
python scripts/04_compute_kii.py         # Python reference KII
.\sql\run_all.ps1                        # build the KADER database in SQL Server
python tests/test_reconciliation.py      # Python vs SQL, tolerance 0.01
```

Offline check without an API key: set `KADER_DATA` to an empty folder, run `python tests/make_fake_raw.py`, then steps 03, 04, `run_all.ps1 -DataPath <folder>\processed` and the reconciliation test.

Raw and processed data stay out of this public repo (see `.gitignore`); the team shares them through a private Drive folder.
