# ScamShield AI — General Intelligence, Retrieval Accuracy & Context Isolation Report

**Date:** 2026-12-27  
**Scope:** General-purpose technology/CS & focused cybersecurity conceptual knowledge module, Hybrid RAG coherence gating, ScamShield project routing & documentation entries, conversation topic isolation, and adaptive answer diversity inside the existing floating AI Assistant.  
**Excluded / Unchanged:** Email, Message, and URL ML detection models, vectorizers, feature schemas, detection APIs, authentication, dashboard, history, profile, M1–M7 streaming UX, and `cyber_fraud/` JSON KB (42 categories / 171 subcategories intact).

---

## 1. Root Causes Identified (Reproduced Live)

| Observed Failure | Root Cause Confirmed |
|---|---|
| General tech/CS questions (`AI/ML/DL`, `operating systems`, `API`, `internet`, `cloud computing`) returned the cybersecurity capability introduction | No general-technology/CS knowledge module existed; `DomainRouter` returned `general_or_unknown`, falling straight through to `_build_guided_reply()`. |
| `"What is the difference between a virus, malware and ransomware?"` returned `Ransomware-as-a-Service (RaaS)` | Narrow subtype `cat37_ransomware_extortion_malware_04` lacked a domain-coherence guard on comparison queries, and no concise comparison entry existed. |
| `"How can I protect my laptop from malware?"` returned generic boilerplate | Missing focused laptop-malware defense how-to (updates, endpoint protection, safe downloads, least privilege, offline backups, suspicious apps). |
| `"What happens when I enter my password on a fake website?"` returned generic `Phishing Emails & Fake Websites` | Missing direct credential-capture / password-reuse / immediate-action explanation. |
| `"Explain the Hybrid RAG architecture used in our assistant."` returned the welcome introduction | `DomainRouter._PROJECT_STRONG_RE` lacked `"hybrid rag"`, `"our assistant"`, `"the assistant"`, `"conversational context"`, `"gemini integration"`, and `10_ai_assistant.json` lacked dedicated entries for Hybrid RAG, Gemini integration, and conversational context. |
| Unexpected-credit incident hijacked later unrelated turns (`Google Drive macros`, `friend sent suspicious link`, `Excel macros`) | `_detect_active_credit_followup_stage()` matched bare `"link"` without checking for credit/return/sender linkage, and `_CREDIT_STANDALONE_NEW_TOPIC_RE` / `_NEW_STANDALONE_TOPIC_RE` lacked general tech/Drive/macro/friend-link topic signals. |
| `"What should I do about that money?"` failed to resume the bank-credit incident | `_CREDIT_RETURN_TO_TOPIC_RE` didn't match `"that money"`, and `"about that money"` fell into the generic active-incident fallback. |
| `"How do hackers compromise Instagram accounts?"` missed `hacked_account` intent | `_TOPIC_PATTERNS["hacked_account"]` only matched `"compromised"` (past participle), not verb forms (`compromise`/`compromises`/`compromising`). |

---

## 2. Routing Architecture & Modular Additions

1. **General Technology & Conceptual Knowledge Module** (isolated from `cyber_fraud/` 42/171):
   - [`general_knowledge.json`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/knowledge/general_technology/general_knowledge.json): 14 schema-validated entries with varied natural structures (`format_type`: `comparison`, `definition`, `how_to`):
     - General tech & CS: `gen_ai_ml_dl`, `gen_operating_systems`, `gen_api`, `gen_internet_works`, `gen_cloud_computing`, `gen_excel_macros`, `gen_programming_basics`, `gen_cs_fundamentals`, `gen_digital_literacy`.
     - Focused cybersecurity concepts & lures: `gen_virus_malware_ransomware`, `gen_protect_laptop_malware`, `gen_password_fake_website`, `gen_macro_drive_lure`, `gen_friend_suspicious_link`.
   - [`general_knowledge.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/llm/general_knowledge.py): Lightweight TF-IDF + phrase/keyword `GeneralKnowledgeRetriever` (`min_score=0.36`, `kw_bonus` tuned to handle single-term queries like `"What is an API?"` while rejecting unrelated queries) and `format_general_knowledge_reply()`. Zero extra dependencies, zero circular imports, exported in [`__init__.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/llm/__init__.py).

2. **Project Knowledge & Domain Routing**:
   - [`domain_router.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/llm/domain_router.py): Added `"hybrid rag"`, `"our assistant"`, `"the assistant"`, `"this assistant"`, `"conversational context"`, `"conversational memory"`, `"gemini integration"`.
   - [`10_ai_assistant.json`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/knowledge/scamshield_project/10_ai_assistant.json): Added `proj_hybrid_rag_architecture`, `proj_gemini_integration`, and `proj_conversational_context`, truthfully stating `GEMINI_ENABLED=false` / `guided_local` mode and exact source files.

3. **Retrieval Coherence Gating** ([`knowledge_retrieval.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/knowledge_retrieval.py)):
   - Rejects `cat37_ransomware_extortion_malware_04` (*RaaS*) on general comparison queries (`difference between`, `vs`, `virus`) lacking RaaS/affiliate/kit cues.
   - Rejects `cat12_qr_code_fraud` when query lacks `qr`/`scan`/`quishing`/`barcode` cues.
   - Rejects `cat40_web_application_link_threats_01` (*Typosquatting*) on Excel/Office/VBA macro questions lacking domain/URL/typo cues.

4. **Topic-Transition & Context Isolation Design** ([`assistant_service.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/assistant_service.py), [`conversation_context.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/conversation_context.py)):
   - Removed bare `"link"` hijacking in `_detect_active_credit_followup_stage()` — now requires semantic credit/return/sender/money linkage.
   - Expanded `_CREDIT_STANDALONE_NEW_TOPIC_RE` and `_NEW_STANDALONE_TOPIC_RE` so unrelated topics (Excel macros, Google Drive macros, friend-sent suspicious links, AI/ML/DL, API, OS, cloud computing) cleanly start a new topic without erasing the prior `unexpected_credit` state.
   - Added `"that money"` / `"the unexpected credit"` / `"about that money"` to `_CREDIT_RETURN_TO_TOPIC_RE` so the user can seamlessly resume the earlier bank-credit incident.
   - Scoped `gen_virus_malware_ransomware` strictly to comparison/virus queries so `"What is ransomware and spyware?"` continues returning the full RAG educational structure with `"Warning signs"`.
   - Fixed `_TOPIC_PATTERNS["hacked_account"]` verb coverage (`compromis(?:e|ed|es|ing)`).

5. **Answer Diversity & Structure**:
   - Comparisons (`AI/ML/DL`, `Virus/Malware/Ransomware`) → side-by-side comparison + takeaway.
   - Definitions (`OS`, `API`, `Cloud`, `Macros`) → concise explanation + core points + real-world example.
   - How-to / risk checks (`Internet`, `Protect Laptop`, `Password on Fake Site`, `Drive Macros`, `Friend Link`) → numbered actionable checklist.
   - Project questions → implementation-grounded technical summaries with limitations & source file refs.
   - Incidents → urgent prioritized containment + targeted follow-up.

---

## 3. Evaluation Results

### New Category `19_general_intel_isolation` (`22/22 PASS`)
- General intelligence (1–4): `01_ai_ml_dl`, `02_operating_systems`, `03_api`, `04_cloud_computing` — **4/4 PASS**
- Cybersecurity relevance (5–10): `05_virus_malware_ransomware`, `06_protect_laptop_malware`, `07_password_fake_website`, `08_identify_fake_email`, `09_instagram_compromise_edu`, `10_malicious_qr_code` — **6/6 PASS**
- Project understanding (11–14): `11_project_hybrid_rag`, `12_project_gemini_integration`, `13_project_conv_context`, `14_project_limitations` — **4/4 PASS**
- Topic isolation (15–18): `15_bank_to_excel_macros`, `16_bank_to_drive_macro`, `17_bank_to_friend_link`, `18_resume_bank_incident` — **4/4 PASS**
- Response quality (19–22): `19_no_welcome_for_understood`, `20_no_unrelated_rag`, `21_no_unnecessary_clarification`, `22_no_duplicate_sections` — **4/4 PASS**

### Full Repository Test Summary (**239/239 Passing**; 1 live test intentionally skipped)
- `test_comprehensive_assistant_eval.py`: **19/19 tests, `85/85` assertions PASS** across all **19/19** categories (incl. `17_financial_social_commerce` `10/10`, `18_persistent_incident_context` `10/10`, `19_general_intel_isolation` `22/22`).
- **M1–M7 & Live/Generic Correction Suites (9 suites):** `96/96 OK`.
- **Assistant, RAG & Benchmark Suites (8 other suites):** `75/75 OK` (1 skipped).
- **Remaining Backend Suites w/ `RUN_LIVE_MONGO_TESTS=1` (9 suites):** `49/49 OK`.

### RAG Benchmarks (Unregressed)
- **`KB_EVAL`:** `171/171` category top-1 (`100.0%`), `171/171` subcategory top-1 (`100.0%`), `mean_score=0.723`
- **`OOD_EVAL`:** `8/8` (`100.0%`) rejected
- **`PARAPHRASE_EVAL`:** top-1 `13/14` (`92.9%`), top-3 `14/14` (`100.0%`)
- **`HELD_OUT_RAG_EVAL` (`n=16, k=3`):** `P@3=0.375`, `R@3=0.771`, `MRR=0.906`, `NDCG@3=0.784`, `p50=6.098ms`, `p95=11.564ms`, `OOD=6/6 (100.0%)`
- **`COMPREHENSIVE_BENCHMARK` (`n=24, k=3`):** `P@3=0.3750`, `R@3=0.7014`, `MRR=0.9583`, `NDCG@3=0.7596`, `p50=9.658ms`, `p95=18.116ms`, `OOD=10/10 (100.0%)`, `peak_mem=2096.5KB`
- **`EDU_QUALITY_EVAL` (`n=12`):** `12/12` across all 7 dimensions

### Frontend, ML Integrity & Gemini Status
- **`npm run lint` (`oxlint`):** `0 warnings, 0 errors` (`149 ms`, 46 files).
- **`npm run build` (`vite build`):** Succeeded in `1.22 s` (`index-D8-sHWfP.js` `470.14 kB`).
- **7/7 ML Artifact SHA-256 Hashes:** Exact match unchanged:
  - `email_phishing_model.joblib`: `B785CE4963BC15030018A57AAE692A42B8D6E8B9DE2463EC61720080EC4C1170`
  - `email_vectorizer.joblib`: `E3E88E3C411F1D48E72AFE4C7BD51793FECEDB36E986E00BA6F793B6237C411C`
  - `message_scam_model.joblib`: `A0A639C1B61332B37EB5753E81A8E39D16C971623DFBA0E4C301B415CF3D8CF9`
  - `message_vectorizer.joblib`: `622714C479BA70FA9AF37684E90E7DF78E637EF0C915F4B04A26338FD3663EFA`
  - `url_phishing_model.joblib`: `9FA4B21AB46B8334E7B2980708C1EBDA1CD937E288D2A262417976787C69AA1B`
  - `url_feature_columns.json`: `5581625EC7A14E90F11714F13D913533AE4B8105909BC66222D6E7D845EBE700`
  - `model_inventory.json`: `38091308177E6991F1E878FA1FBC14ACE6EEDCDCF7C23BE1C33FF91C3293D0AD`
- **Live Gemini Status:** Confirmed disabled (`ok: false`, `enabled: false`, `configured: false`, `fallback_mode: "guided_local"`, `error_code: "disabled"`).

---

## 4. Remaining Limitations

1. **General-world breadth without live LLM:** While core CS, AI/ML/DL, web, OS, API, cloud, programming, macro, and focused cybersecurity concepts are now covered cleanly in `general_knowledge.json`, open-ended arbitrary trivia or creative synthesis still requires enabling a live LLM (`GEMINI_ENABLED=true`, `GEMINI_API_KEY`, `GEMINI_MODEL`).
2. **API `conversation_history` cap:** Stateless requests enforce `max_length=8` (4 user–assistant pairs), so resuming a topic beyond 4 turns requires server-side session persistence.
3. **Browser DevTools:** Chrome remote debugging (`DevToolsActivePort`) was unavailable; frontend was verified via `oxlint` and `vite build`.
