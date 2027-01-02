# ScamShield AI — Milestone 12, Task 12.1: Dataset Source Assessment

**Date:** 2026-12-31  
**Mode:** Strictly Read-Only Research & Dataset Audit  
**Output:** `docs/reports/milestone-12/dataset-source-assessment.md`  
**Scope:** Identify, verify, compare, and audit candidate datasets for a **seven-category scam message classification model** without modifying existing datasets, annotations, ML artifacts, `.env`, MongoDB, source code, or Git state.

---

## 1. Executive Summary

- **Core Finding:** **No single publicly verified, legally usable dataset provides ground-truth labels across all seven proposed ScamShield AI scam categories.** Every verified real-world SMS dataset inspected locally or via public API uses either binary labels (`ham`/`spam` or `ham`/`scam`), 3-class labels (`ham`/`spam`/`smishing` or `safe`/`spam`/`scam`), or an orthogonal social-engineering taxonomy (`Phishing`/`Malware`/`Scareware`/`Baiting`/`Pretexting`).
- **Existing Local Baseline Limitations:**
  - **UCI SMS (`5,160` rows)** — binary only (`ham`/`spam`), ~2005 UK corpus, **`59/76` (`77.6%`)** modern scam terms missing from `message_vectorizer.joblib`, **`0.00%` INR/₹**, **`0` `https`**.
  - **Mendeley SMS Phishing (`5,971` rows, `CC BY 4.0`)** — 3-class (`ham`/`spam`/`smishing`), **`882` exact net-new vs. UCI** (`276` exact / `273` near-dup-filtered net-new `smishing`), **no 7-category labels**, heavy template duplication & unmasked Indian/UK phone numbers.
  - **Indian Telecom SMS (`2,267` raw, `MIT`)** — severe raw label noise caught in Phase 5B (official CERT-In/RBI/UIDAI/DoT advisories & OTPs labeled `spam`; WhatsApp stock-tip lures inside `ham`). Phase 5B produced `1,171` dedup high-confidence candidates (`1,166` legitimate, **only `5` scam — all job/daily-earning task lures**), `780` uncertain queue, and `104` quarantined.
  - **Phase 5C Human Annotation Status (INCOMPLETE):** `reviewer_a_annotation_completed.csv` has **`9/780` completed (`8 uncertain`, `1 legitimate`, `0 scam`; `771 pending`)**; `reviewer_b_annotation.csv` has **`0/780` completed (`780 pending`)**; Cohen's $\kappa$ is **`null` (not computed)**. **Not merged into training.**
- **Critical License & Leakage Red Flags Discovered:**
  - **ExAIS SMS Spam** — `REJECTED` (no official `LICENSE` file or grant; GitHub API `license=null`).
  - **Zenodo `10.5281/zenodo.25485809`** — pools **ExAIS SMS** (unlicensed!), UCI, and Mendeley; **do NOT adopt wholesale** without upstream license audit & strict dedup.
  - **`anmolshrivastav/scam-ham-india` (`Apache 2.0`)** — mixes real and synthetically generated examples in one file **with no per-row `is_synthetic` flag** (unusable for validation/test!).
  - **`rasheq/scam-shield-sms` (`CC BY 4.0`, `48,382` rows)** — strongest newly verified 3-class (`safe`/`spam`/`scam`) aggregator with separated real-only val/test splits, **but** requires upstream provenance audit (`github.com/Mohamedrasheq/scam-shield`) to ensure ExAIS exclusion and zero overlap with `uci_test` before any ingestion.
- **Bottom-Line Recommendation:** Do **not** train a 7-category classifier on keyword-derived pseudo-labels or unverified/mixed synthetic datasets. In **Task 12.2**, finalize a **7-category multi-class + `legitimate` + `uncertain` annotation schema**, complete the Phase 5C backlog, and execute a **provenance-verified acquisition & human dual-annotation pipeline** targeting **≥ 250–300 real, deduplicated examples per category** (separate from any train-only synthetic augmentation).

---

## 2. Existing Dataset Inventory (Verified Locally — Read-Only)

| Dataset / Artifact | Local Path | Status | Rows (Actual) | Labels | Language / Indian Context | License Status | Key Limitations |
|---|---|---|---:|---|---|---|---|
| **UCI SMS Spam Collection** (V1/V2 baseline splits) | `backend/datasets/processed/final/message/{train,validation,test}.csv` | Active V1/V2 baseline (`READ-ONLY`) | `5,160` (`train=3,611`, `val=775`, `test=774`) | Binary: `ham=4,518` (`0`), `spam=642` (`1`) — `train` is `12.18%` positive | English (UK 2005); `0.00%` INR/₹, `34.77%` GBP/£ in train spam | Existing project baseline (UCI raw MD5 `1949b64a224790d01335c2bf8a0e48b2`) | Missing `59/76` modern scam terms; zero `https`; no category labels; informal ham creates formal-alert false positives |
| **Mendeley SMS Phishing** (*Mishra & Soni, 2022*) | `backend/datasets/raw/message_v3/mendeley_smishing_2022/Dataset_5971.zip` | Acquired & verified | `5,971` (`5,831` unique lower); **`882` exact net-new vs. UCI** (`276` exact / `273` near-dup-filtered `smishing`) | 3-class: `ham=4,844`, `spam/Spam=489`, `Smishing/smishing=638` + `URL`/`EMAIL`/`PHONE` flags | English + `647` non-ASCII; regex-verified currency in `smishing`: `GBP=190`, `USD=9`, `INR/Rs=47`, `https=6` | **`CC BY 4.0`** (verified via Mendeley Public API, DOI `10.17632/f45bkkt8pr.1`) | Heavy UCI overlap (`5,086` exact); obfuscated brands (`FL1PKART`, `w0n`); template dups (`562/638` unique exact `smishing`); unmasked 10-digit Indian phone numbers; **no 7-category labels** |
| **Indian Telecom SMS** (*junioralive*) | `backend/datasets/raw/message_v3/india_spam_sms_junioralive/spam_ham_india.csv` | Acquired, Phase 5B cleaned; **Phase 5C incomplete** | `2,267` raw (`2,184` non-artifact; `1,984` net-new vs. UCI+Mendeley) | Raw binary: `ham=1,522`, `spam=745`. Phase 5B dedup: `1,166` high-conf `legitimate`, **`5` high-conf `scam`**, `780` `uncertain`, `104` quarantined | `en=2,214`, `non_latin_or_symbols=46`, `numeric_only=5`, `en_in_mixed=2`; **strong Indian telecom context** | **`MIT`** (verified via GitHub API & local `LICENSE`, SHA-256 `203AC8EB...`) | Crowdsourced GitHub repo (no peer-reviewed paper); extreme raw label noise; only `5` high-conf scam rows (**all job/daily-earning tasks**); `780` uncertain rows pending human dual review |
| **Phase 5C Dual-Annotation Workspace** | `backend/datasets/processed/message_v3/india_sms/phase5c_annotation/` | **IN PROGRESS (NOT COMPLETE)** | `780` queued rows (dedup uncertain) | Taxonomy v1: `scam (1)`, `legitimate (0)`, `uncertain (null)`; 8 scam & 8 legit subcategories | Same as Indian Telecom SMS (PII-scrubbed) | Inherits MIT | **Live verified state:** Reviewer A `9` done (`8 uncertain`, `1 legitimate`, **`0 scam`**), `771 pending`; Reviewer B `0` done, `780 pending`; Cohen's $\kappa$ = **`null`**. **NOT merged into training.** |
| **NUS SMS Corpus** (*Chen & Kan, 2013/2015*) | `backend/datasets/raw/message_v3/nus_sms_en/` (empty) | **License verified; download BLOCKED** | `~67,093` reported total *(EN + Mandarin; not downloaded)* | **Ham-only** casual SMS | English/Singlish + Mandarin (Singapore) | **`CC BY 4.0`** (verified via ScholarBank@NUS DSpace API, DOI `10.25540/WVM0-4RNX`) | DSpace Request-Access gate returns **`HTTP 401`**; casual ham only (zero scam categories); partial overlap with UCI SMS |
| **ExAIS SMS Spam** (*Abayomi-Alli et al.*) | Not downloaded | **REJECTED / PROHIBITED** | `~5,240` reported *(not acquired)* | Binary (`ham`/`spam`) | Nigerian/African-English | **UNVERIFIED** (`license=null` on official GitHub; no `LICENSE` file; README grants no license) | Must NOT download or use unless authors publish official license / written permission |
| **Modern Canary V1** | `backend/datasets/evaluation/message_modern_canary_v1.csv` | Locked evaluation smoke check ONLY | `200` (`100` scam / `100` benign) | Binary + `scam_subtype` (64+ fine-grained tags) | English + Indian/global modern terms (`UPI`, `OTP`, `KYC`, `APK`, `₹`) | Project-owned **`synthetic_canary_v1`** | **100% synthetic.** Strictly **PROHIBITED** from training and **NOT** independent real-world test evidence |

### Existing Message V1 & V2 Model Baseline Context
- **Message V1 (`MultinomialNB`, `alpha=0.01`, active default `MESSAGE_MODEL_VERSION=v1`):** Trained on UCI `train.csv` (`3,611` rows). `test.csv`: F1 `0.9189`, Recall `0.8586`, Precision `0.9884`, `100.0%` rounding `73.13%`. Synthetic Canary V1: Recall `0.45`, FPR `0.12`. Binary only.
- **Message V2 (`LogisticRegression C=10, balanced`, shadow mode, held):** Same UCI training data & `message_vectorizer.joblib`. `test.csv @ 0.42`: F1 `0.9158`, Recall `0.8788`, Precision `0.9560`, `err≥99%=0`, `100.0%` rounding `0.0%`. Passes `7/12` roadmap criteria; held specifically because **data vocabulary ceiling** (not estimator weakness) caps recall. Binary only.

---

## 3. New Dataset Candidates Evaluated

| # | Dataset Name | Official Source / URL | Authors / Org & Year | Size (Verified / Reported) | Labels & Taxonomy | Language & Indian Context | License & Verification Status | Availability | Synthetic vs. Real | Suitability Decision |
|---|---|---|---|---|---|---|---|---|---|---|
| **1** | **Scam Shield v2.0.0** (`rasheq/scam-shield-sms`) | `https://huggingface.co/datasets/rasheq/scam-shield-sms` · pipeline: `https://github.com/Mohamedrasheq/scam-shield` | Mohamed Rasheq (2026, created `2026-11-12`, updated `2026-12-01`) | **`48,382`** (`train=44,130`, `val=2,126`, `test=2,126`; train: `29,269` SMS, `9,313` email, `5,548` chat) | **3-class:** `safe`, `spam`, `scam` *(no 7-category labels)* | English (`en`); Indian coverage **not yet audited** | **`CC BY 4.0`** (verified via HF API & `README.md` card) | Direct public CSV (`train.csv`, `val.csv`, `test.csv`) | Mixed in `train` (real + translated + written); **`val` & `test` real only** | **Candidate — Audit Upstream First** (check `Mohamedrasheq/scam-shield` for ExAIS exclusion & UCI/Mendeley dedup before any download) |
| **2** | **Multiclass NLP Dataset for Phishing & Social Engineering** | `https://doi.org/10.5281/zenodo.15235123` | Engineering Ingegneria Informatica Spa / Jessica Testa (2025-04-17) | **`624`** messages (`phishing_nlp_dataset.xlsx`, `51,291` B) | **6-class:** `Phishing`, `Malware`, `Scareware`, `Baiting`, `Pretexting`, `NOT-Malicious` | English (`en`); mixed email & SMS-like; low Indian specificity | **`CC BY 4.0`** (verified via Zenodo public API `{"id":"cc-by-4.0"}`) | Public direct download | Not explicitly flagged synthetic; **verify per-row provenance on download** | **Supplementary Only** (too small & orthogonal taxonomy; useful only as seed/reference after manual mapping) |
| **3** | **A Balanced Dataset for Spam and Smishing Detection using LLMs** | `https://doi.org/10.17632/vmg875v4xs.1` | Miriam Munoz & Muhammad Islam (2025) | **`10,191`** (`Dataset_10191.csv`, `1,370,873` B; previously recorded in `source_manifest_v3.json`) | **3-class:** `Ham`, `Spam`, `Smishing` (+ `URL`/`EMAIL`/`PHONE`) | English; general/global | **`CC BY 4.0`** (verified via Mendeley API in prior manifest) | Public download (not downloaded) | **100% / explicitly LLM-generated** | **Train-Only Optional Augmentation** (`is_synthetic=true`); **PROHIBITED** from validation/test |
| **4** | **DIFrauD Benchmark** (`difraud/difraud`) | `https://huggingface.co/datasets/difraud/difraud` | Boumber et al., Univ. of Houston (2024) | SMS: `6,574`; Job Scams: `14,295` *(reported; SMS = UCI + Mendeley deduped)* | Binary per domain (`0`/`1`) | English; Job Scams = long job listings (*Employment Scam Aegean*), not SMS | **`MIT`** on HF card *(verify upstream source licenses before use)* | Public HF | Real historical public corpora | **Skip SMS** (duplicates local UCI+Mendeley); **Job Scams = Auxiliary Track Only** (long-form domain shift vs. short SMS) |
| **5** | **Zenodo Scam Conversation Corpus** | Zenodo (record DOI to verify prior to fetch) | Christoph Eder & Gábor Recski, TU Wien | File count/size **unverified** (record DOI not yet fetched) | Multi-platform Telegram/Instagram/Email scammer + victim turns | English; multi-platform | **`CC BY 4.0`** *(reported — **VERIFY exact record DOI** before download)* | Public Zenodo | **Hybrid synthetic** (GPT-4o victim turns) | **Train-Only Optional Augmentation** (extract scammer turns only; never locked test) |
| **6** | **Scam/Spam India Dataset** (`anmolshrivastav/scam-ham-india`) | `https://huggingface.co/datasets/anmolshrivastav/scam-ham-india` | Anmol Shrivastav (2026-09-06) | **`2,272`** (`ham=1,377`, `spam=895`) | **Binary only** (`ham`, `spam`/`scam`) | English only (`en`); claims India patterns (`Aadhaar`, `UPI`, `INR` lakh/crore) | **`Apache 2.0`** (verified via HF API & `README.md` card) | Direct CSV (`scam_hum_india.csv`) | **MIXED real + synthetic with NO per-row flag** | **REJECT for Evaluation / Caution for Train** — cannot separate synthetic rows or verify real provenance of `data1.csv`/`data2.csv` |
| **7** | **Dataset for Smishing Message Classification** | `https://doi.org/10.5281/zenodo.25485809` | A. Liutkevičius, A. Janavičiūtė, N. Morkevicius (KTU) | **`25,852`** (`ham=12,925`, `scam=12,927`) *(from Zenodo search; API response truncated)* | Binary (`ham`/`scam`) + `src`/`dest`/`objectID` | English / multi-source | **CC BY 4.0** *(reported in search; **API truncated — verify directly before use**)* | Public Zenodo | Pooled real corpora | **REJECT Wholesale (License Contamination & Overlap)** — description states it pools **`ExAIS_SMS`** (unlicensed!), `UCI`, and `SMS_Phishing` (Mendeley) |
| **8** | **Financial Scams Detection Dataset** | `https://doi.org/10.17632/znsk27yk3h` *(search snippet; API returned empty JSON)* | Al Rafi Ahmed & Gazi Faizul Islam *(from search snippet)* | **Unverified** (API returned `name=None, files=[]`) | Reported: binary (`scam`/`ham`), covers MFS (bKash/Nagad), lottery, loan/job, OTP, bank | English + Bangla (Bangladesh context, not primarily India) | **UNVERIFIED via API** (search snippet claims CC BY 4.0) | Needs manual browser check | Reported real crowdsourced | **HOLD — Verify Manually** (confirm DOI, license, file count & English proportion before any decision) |
| **9** | **SMS-dataset-OTP-OTP_INTENT_Phishing** (`gandharvbakshi/...`) | `https://huggingface.co/datasets/gandharvbakshi/SMS-dataset-OTP-OTP_INTENT_Phishing` | Gandharv Bakshi (`2025-12-05`) | Reported `sample_10k.csv` + balanced CSV | Reported OTP / OTP-intent / phishing | Unknown (gated) | **`MIT`** tag on HF API, **BUT README returns `HTTP 401: Unauthorized`** | Gated / auth required | **Unverified** | **HOLD — Cannot Inspect Provenance/PII** without authorized access |
| **10** | **CloveAI India Spam SMS** (`CloveAI/india-spam-sms`) | `https://huggingface.co/datasets/CloveAI/india-spam-sms` | CloveAI | **Unverified** (network unreachable during probe) | Reported Indian `ham`/`spam` (bank suspension, lottery, electricity bill) | English / India | **UNVERIFIED** | Probe failed (`WinError 10051`) | **Unverified** | **HOLD — Re-verify License & Provenance** when reachable |
| **11** | **POSTER Smishing Aggregator** (`arXiv:2505.18233`) | `https://arxiv.org/abs/2505.18233` (May 2025) | arXiv preprint authors | Reported `84,000+` (`24,000+` smishing) | Aggregated/relabeled smishing | Mixed/global | **UNVERIFIED** (paper preprint only; underlying dataset redistribution license not verified) | Research paper | Aggregated | **HOLD — Audit Paper & Underlying Source Licenses** (likely includes UCI/Mendeley/ExAIS) |
| **12** | **Indian Cyber Fraud Stats** (`10.17632/55m8md693d.1`) & **Awareness Survey** (`10.17632/tb9nnp6c5f.1`) | Mendeley Data *(search snippet)* | Sid G. (2026); Shristi Pal (2026) | Aggregate CSV stats / survey responses | **No SMS message text** | India (`NCRP`, `1930`, `RBI`) | Reported CC BY 4.0 *(not API-verified)* | Public Mendeley | Tabular statistics / survey | **NOT Suitable for NLP Classification** (useful only as domain/risk context citation) |
| **13** | **Roman Urdu Phishing SMS** | `https://doi.org/10.5281/zenodo.21810885` | Ghufran Siddiq | `1,000` (`595` legit / `405` phishing) | Binary (template-aware) | Roman Urdu / English | Reported CC BY 4.0 *(API timed out before check)* | Public Zenodo | Real | **Out of Primary Scope** (different regional language; optional future multilingual research) |

> **Verification Honesty Note:** Only licenses confirmed via official API metadata or local `LICENSE` files are marked **verified**. Entries where `data.mendeley.com` returned empty JSON, `huggingface.co` returned `HTTP 401`, or a connection timed out/failed are explicitly flagged **`UNVERIFIED` / `HOLD`**.

---

## 4. License Verification Summary

| Verification Tier | Datasets | Permitted Usage Summary |
|---|---|---|
| **Officially Verified (Local or Live API)** | **Mendeley `f45bkkt8pr.1`** (`CC BY 4.0`), **Indian Telecom SMS `junioralive`** (`MIT`), **NUS SMS `10635/137343`** (`CC BY 4.0`, download blocked by `HTTP 401`), **Mendeley `vmg875v4xs.1`** (`CC BY 4.0`, synthetic), **Zenodo `15235123`** (`CC BY 4.0`, 624 rows), **`rasheq/scam-shield-sms`** (`CC BY 4.0`, upstream audit required), **`anmolshrivastav/scam-ham-india`** (`Apache 2.0`, mixed synth/real) | Commercial & research use with attribution (`CC BY 4.0` / `MIT` / `Apache 2.0`); **must also verify upstream component licenses for any aggregator** |
| **Partially Verified / Gated** | **DIFrauD `difraud/difraud`** (`MIT` card — verify upstream sources), **`gandharvbakshi/...`** (`MIT` card tag — `HTTP 401` on README), **Zenodo `25485809`** (contains unlicensed `ExAIS_SMS`!), **Zenodo `21810885`** & **`10.17632/znsk27yk3h`** & **`CloveAI/india-spam-sms`** (not API-confirmed) | Do **not** download or ingest until authoritative license & upstream provenance are confirmed |
| **Prohibited / Rejected** | **ExAIS SMS Spam** (`AbayomiAlli/SMS-Spam-Dataset` — `license=null`, no `LICENSE` file) and **any aggregator redistributing ExAIS without permission** | **STRICTLY DO NOT USE** |

---

## 5. Seven-Category Coverage Matrix (Honest Assessment — No Keyword Auto-Labeling)

> **Rule Applied:** Categories are mapped **strictly from verified explicit dataset label schemas or human-verified annotations** — never from automated keyword matching.

| Proposed Category | Verified Real Labelled Examples Locally | Mendeley `Dataset_5971.zip` | India SMS Phase 5B/5C (Live) | Verified External Candidates | Coverage Status |
|---|---:|---|---|---|---|
| **1. OTP & verification fraud** | **`0`** | No category label (only `Smishing`/`spam`) | **`0`** human-verified scam (`7` *legitimate* OTP notices exist in Phase 5B) | No open verified category-labelled SMS set (`gandharvbakshi` gated `HTTP 401`) | **NO RELIABLE LABELLED EXAMPLES — Manual annotation required** |
| **2. Payment & UPI fraud** | **`0`** | No category label (`INR/Rs` regex hints exist in `47` `smishing` rows; unlabelled by category) | **`0`** human-verified scam | No open verified UPI-fraud SMS category dataset (tabular stats only) | **NO RELIABLE LABELLED EXAMPLES — Manual annotation + real collection required** |
| **3. Lottery & prize scams** | **`0`** | No category label (binary/3-way only; visual spot-check saw prize templates) | **`0`** human-verified scam | Mentioned inside unverified/mixed sets (`anmolshrivastav`, `znsk27yk3h`) without per-category columns | **NO RELIABLE LABELLED EXAMPLES — Manual annotation required** *(historically well-represented in UCI/Mendeley raw spam once human-annotated!)* |
| **4. Job & recruitment scams** | **`5`** *(Phase 5B high-conf rule-flagged; pending human dual review)* | No category label | **`5`** high-conf `fake_job_daily_earning_task_scam` rows (`r0900`, `r0948`, `r1382`, `r1830`, `r2104`) — **not yet dual-reviewed** | DIFrauD `job_scams` (`14,295` long job *listings*, **not SMS** — domain shift!) | **CRITICALLY LIMITED (`5` rule-flagged SMS only) — Manual annotation + collection required** |
| **5. Banking & financial scams** | **`0`** | No category label (only `Smishing`/`spam`) | **`0`** human-verified scam (`13` loan/financial marketing rows in `uncertain`) | Zenodo `15235123` uses `Phishing`/`Pretexting`, not banking category | **NO RELIABLE LABELLED EXAMPLES — Manual annotation required** |
| **6. Impersonation scams** | **`0`** | No category label | **`5`** *quarantined* suspected WhatsApp stock-impersonation lures (unverified) | Zenodo `15235123` has `Pretexting` (`624` total across 6 classes) | **NO RELIABLE LABELLED EXAMPLES — Manual annotation + collection required** |
| **7. Account suspension scams** | **`0`** | No category label | **`0`** human-verified scam | Mentioned in `CloveAI/india-spam-sms` snippet (unverified/unreachable) | **NO RELIABLE LABELLED EXAMPLES — Manual annotation + collection required** |
| *(Reference)* **Legitimate / Non-Scam** | `4,518` UCI ham + `1,166` India Phase 5B high-conf + `1` Phase 5C human (`Telecom promotions`) | `4,844` ham *(heavy UCI overlap)* | `1,166` high-conf legit (`1,237` everyday chat, `14` gov advisories, `7` legit OTPs, `6` transactional notices) | `rasheq/scam-shield-sms` (`safe` class: real val/test) | **Strong for casual chat; limited for formal Indian bank/OTP/UPI/delivery alerts** |

*(Note: `message_modern_canary_v1.csv` contains `100` synthetic scam messages tagged across fine-grained subtypes, but **MUST NOT** be counted as real labelled examples.)*

---

## 6. Dataset Quality Assessment

- **UCI SMS (`5,160` rows):** Clean structure, well-known benchmark, **but** severe temporal/geographic drift (2005 UK SMS, `12.18%` positive, `mean=70` chars ham vs `138` chars spam, zero `https`, zero INR).
- **Mendeley `Dataset_5971.zip` (`5,971` rows):** High citation value, useful `URL`/`EMAIL`/`PHONE` columns, **but** includes obfuscated brand spellings (`FL1PKART`, `w0n`), `76` internal duplicate `Smishing` texts (`562` unique of `638`), and `647` non-ASCII rows.
- **Indian Telecom SMS (`2,267` raw rows):** Authentic Indian carrier/WhatsApp noise, **but** poor raw label integrity (official advisories & OTPs labeled `spam`; stock-tip lures in `ham`), `170` mojibake rows (repaired in Phase 5B), `40` WhatsApp media/deleted artifacts, `43` punctuation/truncated rows, `260` exact duplicates, `18` template-variant groups, and `164` near-duplicate pairs (Jaccard $\ge 0.80$).
- **External Aggregators (`rasheq/scam-shield-sms`, `zenodo.25485809`, `POSTER`):** Higher volume, **but** opaque per-row source lineage until inspected. Never ingest an aggregator without verifying its exact source list, synthetic flags, and license compatibility.
- **Mixed Real + Synthetic Sets (`anmolshrivastav/scam-ham-india`):** Unusable for unbiased evaluation because synthetic text is cleaner/more grammatical than noisy real SMS and has no row-level synthetic indicator.

---

## 7. Duplicate, Overlap & Leakage Risks

| Risk Type | Confirmed Evidence | Required Control (Task 12.2+) |
|---|---|---|
| **Cross-dataset exact overlap** | Mendeley ↔ UCI: **`5,086` exact overlapping rows** (`3,567` train, `774` val, **`763` test**!). India SMS ↔ UCI+Mendeley: `5` exact overlaps. DIFrauD SMS = UCI + Mendeley! | Global SHA-256 normalized exact dedup **before splitting**; never add DIFrauD SMS |
| **Near-duplicate / template leakage** | Mendeley `smishing` repeats templates with rotated phone numbers (e.g., `6200992462` vs `6299257179`). India SMS has **`18` template-variant groups** and **`164` near-dup pairs (Jaccard ≥ 0.80)**. | Mask `<PHONE>`, `<URL>`, `<AMT>`, `<NUM>`, `<OTP>` **first**, then cluster by template hash + Jaccard ≥ `0.80` into a shared `group_key` and use `StratifiedGroupKFold` |
| **External test contamination** | If `rasheq/scam-shield-sms` or `zenodo.25485809` contains UCI `test.csv` (`n=774`), training on it silently invalidates V1/V2 backward-comparison benchmarks! | Mandatory exclusion filter vs. locked `uci_test.csv` (`n=774`) AND `message_modern_canary_v1.csv` (`n=200`) |
| **Synthetic-in-test leakage** | `anmolshrivastav/scam-ham-india` blends synthetic & real rows; `mendeley_llm_balanced_2025` is LLM-generated; `canary_v1` is synthetic. | Strict `is_synthetic ∈ {true, false}` column; assert **`0` synthetic rows** in `validation` and `test` splits |
| **Class & language imbalance** | UCI is `12.18%` positive (`GBP` heavy). India SMS Phase 5B high-conf is `1,166` legit vs `5` scam (`0.43%`!). Non-English rows (`46` non-Latin in India SMS; Bangla in `znsk27yk3h`; Mandarin in NUS) can skew TF-IDF word features. | Keep primary Milestone 12 track **English + Romanized/Hinglish tagged** explicitly; balance via stratified caps & class weights — never random oversampling before splitting |
| **Multi-label ambiguity** | Real scams often span 2 categories (e.g., *"Your bank account is suspended — share OTP via UPI link"* combines Account Suspension + OTP + Payment). | Decide explicitly in Task 12.2: **primary single-label precedence rule** vs **multi-label binary indicators**! |

---

## 8. PII & Privacy Assessment

- **Local Raw Files:**
  - **Mendeley `Dataset_5971.zip`:** Contains **`692` phone-like rows**, **`22` emails**, **`183` URLs**, and **`645` 9–18 digit sequences** (spot-checked unmasked 10-digit Indian phone numbers in `smishing`!). Must run PII scrubber before any processed 7-category file is created.
  - **Indian Telecom SMS raw CSV:** Contains `74` phone-like, `1` email, `179` URLs, `63` long digit sequences (raw untouched; Phase 5B scrubbed copy has **`residual_pii_after_scrubbing: {}`** with `<PHONE>`, `<URL_SHORT>`, `<URL_HTTPS>`, `<OTP>`, `<NAME>`, `<ACCT>`, `<HANDLE>`).
- **External Candidates:**
  - **`zenodo.25485809`** explicitly includes `src` and `dest` telephone number columns — must drop `src`/`dest` if ever inspected.
  - **Volunteered / crowdsourced Indian messages (future collection):** Must strip sender numbers, real names, PAN/Aadhaar, bank account/card/CVV, live OTP values, and real tracking URLs **before storing** in the repository.

---

## 9. Recommended Training Dataset Strategy (Primary / Supplementary / Reject)

| Role | Datasets | Why |
|---|---|---|
| **Primary Real Base (Already Local, Verified)** | 1. **UCI SMS (`train` + `val` only; `test` sealed)** — deduped base (`4,386` rows)<br>2. **Mendeley `Dataset_5971.zip` (`CC BY 4.0`)** — net-new `866` rows (especially `273` net-new `smishing`)<br>3. **Indian Telecom SMS (`MIT`, Phase 5B/5C)** — `1,166` high-conf legit + `5` job-scam + **completed dual-reviewed rows from `780` queue** | Verified licenses, local SHA-256 provenance, zero synthetic leakage; **must be human-annotated with the 7-category schema** |
| **Primary Candidate Pending Upstream Audit** | **`rasheq/scam-shield-sms` (`CC BY 4.0`, `48,382` rows)** | Inspect `github.com/Mohamedrasheq/scam-shield` first. If it excludes unlicensed `ExAIS`, has clear provenance, and adds net-new real `scam`/`safe` SMS (after stripping `uci_test` & duplicates), it is the **strongest pool of real messages to sample for 7-category human annotation** |
| **Supplementary / Optional (Train-Only or Auxiliary)** | - **NUS SMS Corpus (`CC BY 4.0`)** — *once manually downloaded*: casual ham only<br>- **Zenodo `15235123` (`CC BY 4.0`, `624` rows)** — small seed reference only<br>- **DIFrauD `job_scams` (`14,295` rows)** — auxiliary long-form job-fraud track only (not short SMS)<br>- **Mendeley `vmg875v4xs.1` (`CC BY 4.0`, LLM-generated)** — optional `train`-only augmentation ablation (`is_synthetic=true`) | Helps rare-category recall or casual-ham diversity only; **never** enters real-world validation/test |
| **Datasets to REJECT** | - **ExAIS SMS Spam** — no official license<br>- **Zenodo `25485809`** — redistributes unlicensed ExAIS + duplicates UCI/Mendeley<br>- **`anmolshrivastav/scam-ham-india`** — unseparated mix of real + synthetic rows<br>- **DIFrauD `sms` subset** — redundant duplicate of UCI + Mendeley<br>- **Tabular stats (`55m8md693d.1`, `tb9nnp6c5f.1`)** — no message text<br>- **Canary V1** — locked synthetic smoke check only | Licensing, contamination, redundancy, or modality mismatch |

### Recommended Minimum Examples per Category (Real, Deduplicated, Dual-Annotated)
- **Absolute floor for prototyping / baseline feasibility:** **`150` real unique template groups/category** (`~105 train / 22 val / 23 test` — statistically noisy; report wide confidence intervals!).
- **Recommended target for reliable production-candidate 7-category model:** **`300–500` real unique template groups/category** (`2,100–3,500` scam messages across the 7 categories) **+** **`2,500–3,500` legitimate messages** (balanced between casual chat **and** formal bank/OTP/UPI/delivery/bill/HR alerts) + optional `other_scam` / `promotional_spam` catch-all class so out-of-taxonomy scams don't force misclassifications!
- **Per-class test-set floor:** **`≥ 45–50` real unseen template groups per category** in locked `test_7cat.csv`.

---

## 10. Dataset Gaps

1. **Zero existing verified 7-category SMS ground-truth labels** across all local and legally verified external datasets.
2. **Severe India-specific scam scarcity in real labelled SMS:** `UPI`/`QR`/`collect`/`mandate`, `OTP theft`, `PAN/KYC suspension`, `Aadhaar/digital-arrest impersonation`, and `malicious .apk`/`AnyDesk` are essentially absent from UCI and nearly absent from Phase 5B high-confidence India SMS.
3. **Phase 5C backlog:** `771/780` Reviewer A + `780/780` Reviewer B records remain unannotated (`0` confirmed scams so far; $\kappa = \text{null}$).
4. **Hard legitimate transactional alerts gap:** Genuine Indian bank debit/credit alerts, OTP notices (`"Do not share"`), UPI confirmations, courier PIN updates, and HR messages remain underrepresented relative to casual chat.
5. **Single-label vs. multi-label definition gap:** Overlapping scams (e.g., bank suspension + OTP theft + payment link) require an explicit taxonomy precedence or multi-label rule before annotation begins.

---

## 11. Recommended Next Steps for Task 12.2

1. **Define the Authoritative 7-Category Annotation Schema & Precedence Rubric** (covering the 7 scam categories **plus** `other_scam`, `promotional_spam`, `legitimate`, and `uncertain`, with explicit multi-intent tie-break rules and PII-masking specs).
2. **Audit `github.com/Mohamedrasheq/scam-shield` Upstream Provenance** (read-only license & source-list check verifying zero `ExAIS` inclusion and measuring net-new English/India SMS count before approving any download).
3. **Manually Check Gated / Incomplete Sources** only if needed: ScholarBank@NUS manual download (`handle/10635/137343` for `ham`), manual browser check of Mendeley `10.17632/znsk27yk3h` and `CloveAI/india-spam-sms`.
4. **Complete Phase 5C Human Annotation First** (or fold its remaining `771` rows into the unified 7-category dual-review workflow so reviewers don't annotate the same SMS twice!).
5. **Plan Ethical Real-Data Collection for Empty Categories** — anonymized quoted advisories from **CERT-In, RBI, NPCI, CyberDost, I4C, CISA, FTC, UK NCSC** plus consented, PII-scrubbed real SMS/WhatsApp submissions, strictly separated from any optional train-only synthetic augmentation.

---

## 12. Read-Only Protection Verification

- Existing raw & processed datasets (`UCI`, `Mendeley Dataset_5971.zip`, `india_spam_sms_junioralive`, Phase 5B/5C files, `message_modern_canary_v1.csv`): **UNMODIFIED**.
- Existing human annotations (`reviewer_a_annotation_completed.csv` `9/780`, `reviewer_b_annotation.csv` `0/780`): **UNMODIFIED**.
- Protected ML artifacts (`7/7` models/vectorizers/feature schemas), Message V1/V2 code, backend/frontend code, `backend/.env`, MongoDB, and Git state: **UNMODIFIED** (no downloads, no writes outside this report, no Git operations).
