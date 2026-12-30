# ScamShield AI — Weekly Project Progress Report

*Multi-Channel Cyber Fraud Detection and Investigation Platform  |  Milestones 1–9*

| Project Name | ScamShield AI (Multi-Channel Cyber Fraud Detection and Investigation Platform) |
| --- | --- |
| Developer | Adiveppa Dundappa Mamadapur |
| Core Stack | React 19, Tailwind CSS v4, Vite, Python 3.10.11, FastAPI, MongoDB, Scikit-learn |
| Scope of This Report | Review 1 (Milestones 1–6) and Review 2 (Milestones 7–9); Milestones 10–20 preserved unchanged |
| Verification Basis | Direct inspection of repository source code, documentation, saved model artifacts, and automated test runs |
| Deployment Status | Local development verified (FastAPI + Vite); cloud deployment pending (Milestone 20) |

## 1. Overall Progress Summary (Milestones 1–9)

The table below summarizes task counts taken directly from the original project roadmap (42 tasks across Milestones 1–9) alongside verified completion status based on repository inspection and test execution. Milestones 10–20 are retained without modification in the appended roadmap section.

| Milestone | Description | Total Tasks | Completed Tasks | Status |
| --- | --- | --- | --- | --- |
| M1 | Project Initialization | 5 | 5 | Completed |
| M2 | System Architecture and Database Design | 4 | 4 | Completed |
| M3 | Dataset Collection | 4 | 4 | Completed |
| M4 | Data Cleaning and Preprocessing | 6 | 6 | Completed |
| M5 | ML Model Development | 6 | 6 | Completed |
| M6 | Backend Development | 5 | 5 | Completed |
| M7 | Frontend Development | 5 | 5 | Completed* |
| M8 | Frontend and Backend Integration | 3 | 3 | Completed* |
| M9 | Testing and Security | 4 | 1 | In Progress |
| Total | Milestones 1–9 Overall (39 Completed, 3 In Progress, 0 Pending) | 42 | 39 | 92.9% (In Progress) |

Implementation, lint, production build, and supporting unit/API tests are verified for M7 and M8; live browser visual and end-to-end walkthroughs remain tracked under Milestone 9 (Task 9.3) because Chrome DevTools remote debugging was unavailable in this environment.*

*Scope Note: The repository also contains early implementation work for the floating AI Assistant and local hybrid RAG pipeline (related to Milestones 10 and 17). That work is excluded from the M1–M9 task counts above so progress metrics reflect only the 42 roadmap tasks in Milestones 1–9.*

## 2. Review 1 – Project Progress Report (Milestones 1–6)

| 1. Review Number and Title | Review 1 – Core Foundation, ML Pipeline & Backend Development |
| --- | --- |
| 2. Week / Milestone Coverage | Weeks 1–3  \|  Milestones 1–6 (M1, M2, M3, M4, M5, M6) |
| 3. Review Status | Completed |
| 4. Total Tasks | 30 |
| 5. Completed Tasks | 30 |
| 6. In-Progress Tasks | 0 |
| 7. Pending Tasks | 0 |
| 8. Completion Percentage | 100% |

9. Detailed Completed Work

- Milestone 1 – Project Initialization (5/5): Established the ScamShield-AI folder structure with separate frontend/ and backend/ directories, configured the Python 3.10.11 virtual environment (backend/venv), installed backend and React dependencies (requirements.txt, package.json), and initialized Git/GitHub version control.

- Milestone 2 – System Architecture and Database Design (4/4): Finalized technical specifications covering system architecture (docs/architecture.md), MongoDB collections and indexes for users and analysis_history (docs/database-design.md), REST API endpoint contracts (docs/api-design.md), and folder/module responsibilities (docs/project-structure.md).

- Milestone 3 – Dataset Collection (4/4): Collected and preserved three raw public datasets totaling 280,521 records: CEAS_08 email dataset (39,154 rows, Zenodo record 8339691), SMS Spam Collection (5,572 rows, UCI ML Repository), and PhiUSIIL URL dataset (235,795 rows, UCI ML Repository), with columns, labels, and data quality inspected and documented.

- Milestone 4 – Data Cleaning and Preprocessing (6/6): Cleaned and deduplicated all three datasets (38,964 emails, 5,160 messages, 235,370 URLs), normalized text (normalize.py), extracted 16 static URL-string features (feature_extraction.py), applied unified label encoding (0 = Legitimate, 1 = Phishing/Spam, reversing PhiUSIIL's raw URL labels), generated 70/15/15 StratifiedGroupKFold splits (seed 42) with zero group overlap, and fitted TF-IDF vectorizers exclusively on training splits (email: 20,000 features; message: 9,502 features).

- Milestone 5 – Machine Learning Model Development (6/6): Trained, compared, evaluated, and saved three independent classifiers catalogued in model_inventory.json: Email Phishing — LogisticRegression (logreg_C5.0_cw_none, 20,000 TF-IDF features); Message Scam — MultinomialNB (mnb_alpha_0.01, 9,502 TF-IDF features); Malicious URL — RandomForestClassifier (rf_est100_depth20_bal_njobs1, 16 static URL features). Saved held-out test metrics, confusion matrices, evaluation plots, and model comparison reports.

- Milestone 6 – Backend Development (5/5): Implemented the FastAPI application factory (backend/app/main.py) with lifespan-managed async PyMongo (AsyncMongoClient), idempotent collection/index setup, Argon2id password hashing and JWT Bearer authentication (auth.py, auth_service.py), detection endpoints (/api/v1/detect/email, /message, /url) using startup-cached models and zero-visit URL parsing, independent rule-based risk scoring (0–100 Low/Medium/High), dashboard aggregation APIs (/api/v1/dashboard/*), and paginated user-scoped history APIs (/api/v1/history/*).

## 10. Testing and Verification Performed

| Model / Check | Algorithm / Artifact | Test Acc | Precision | Recall | F1-Score | ROC-AUC |
| --- | --- | --- | --- | --- | --- | --- |
| Email Phishing | LogisticRegression (20,000 TF-IDF) | 99.78% | 99.78% | 99.82% | 99.80% | 1.0000 |
| Scam Message | MultinomialNB (9,502 TF-IDF) | 98.06% | 98.84% | 85.86% | 91.89% | 0.9734 |
| Malicious URL | RandomForest (16 static features) | 99.48% | 99.84% | 98.95% | 99.40% | 0.9977 |

*Additional checks confirmed: zero token leakage from validation/test sets into training-only TF-IDF vectorizers (0 of 24,664 unseen email tokens and 0 of 638 unseen message tokens); all 7 saved ML artifact SHA-256 hashes verified intact against baseline inventory; confusion matrices recorded in model_comparison_report.md (Email: TN=2592, FP=7, FN=6, TP=3242; Message: TN=674, FP=1, FN=14, TP=85; URL: TN=20171, FP=24, FN=158, TP=14954).*

11. Issues Encountered and Resolutions

- Reversed URL label encoding in PhiUSIIL: Raw PhiUSIIL labels used 1 = Legitimate and 0 = Phishing. During Task 4.6 encoding, URL labels were explicitly mapped to the unified convention (1 → 0 Legitimate, 0 → 1 Phishing) and verified across all three splits.

- SMS recall gap and class imbalance (12.44% spam): Validation spam recall (98.06%) dropped to 85.86% on the held-out test split with alpha=0.01 reacting to rare unseen tokens. Documented as an explicit model limitation; predictions are framed as statistical estimates.

- PhiUSIIL root-level HTTPS URL bias: Legitimate URLs in PhiUSIIL are exclusively bare root-level https://www.<domain> homepages, causing verified false positives on legitimate deep links (e.g., https://github.com/python/cpython). Retained as a documented dataset limitation to address before production use.

- Email metadata missingness skew & large intermediate files: Receiver missingness skewed heavily toward legitimate emails (459 vs 3), so sender/receiver metadata was excluded from the baseline text model. Intermediate normalized CSVs exceeding GitHub's 100 MB limit were kept local rather than pushed.

## 12. Review Outcome

Review 1 was completed with all 30 tasks across Milestones 1–6 finished (100%). The three trained ML classifiers, MongoDB schema, JWT/Argon2id authentication layer, detection APIs, risk scoring, and history endpoints were established as the working core foundation for the application.

## 13. Next Development Focus

Proceed to Milestone 7 (Frontend Development), Milestone 8 (Frontend and Backend Integration), and Milestone 9 (Testing and Security), followed by the advanced roadmap milestones.

## 3. Review 2 – Project Progress Report (Milestones 7–9)

| 1. Review Number and Title | Review 2 – Frontend Development, Full-Stack Integration, Testing & Security |
| --- | --- |
| 2. Week / Milestone Coverage | Weeks 3–4  \|  Milestones 7–9 (M7, M8, M9) |
| 3. Review Status | In Progress (M7 and M8 implemented; M9 partially completed) |
| 4. Total Tasks | 12  (M7: 5, M8: 3, M9: 4) |
| 5. Completed Tasks | 9  (M7: 5/5*, M8: 3/3*, M9: 1/4) |
| 6. In-Progress Tasks | 3  (Tasks 9.2, 9.3, and 9.4) |
| 7. Pending Tasks | 0 |
| 8. Completion Percentage | 75.0%  (9 of 12 tasks completed; 3 in progress) |

Task-Level Verification Status (Milestones 7–9)

| Task | Roadmap Description | Status | Verification Evidence |
| --- | --- | --- | --- |
| 7.1 | Set up React and Tailwind CSS | Completed | React 19.3.1, Tailwind CSS v4.3.5, Vite 8.4.5, React Router 7, Axios, Lucide React; lint & build pass. |
| 7.2 | Develop registration and login pages | Completed | LoginPage, RegisterPage, AuthLayout, RouteGuards, PasswordInput; authSession unit tests 8/8 pass. |
| 7.3 | Develop personal dashboard | Completed | DashboardPage, DashboardSkeleton, StatCard, OutcomeDonutChart, recent activity table & quick scans. |
| 7.4 | Develop three detection module pages | Completed | EmailDetectionPage, MessageDetectionPage, URLDetectionPage, DetectionPageHeader, DetectionResultCard. |
| 7.5 | Develop results, history and profile pages | Completed | ResultsPage, HistoryPage, ProfilePage, NotFoundPage & horizontal Topbar navigation. |
| 8.1 | Connect authentication and dashboard APIs | Completed | AuthContext, authService, apiClient, dashboardService linked to /api/v1/auth/* and /dashboard/*. |
| 8.2 | Connect three detection APIs to React | Completed | detectionService linked to /api/v1/detect/email, /detect/message, and /detect/url with JWT header. |
| 8.3 | Integrate analysis results, history and charts | Completed | historyService, ResultsPage, HistoryPage, DashboardPage, dashboardStats & historyHelpers wired. |
| 9.1 | Test all three ML detection modules | Completed | test_detection.py (6/6) & risk unit/API tests (4/4) pass; 7/7 ML artifact SHA-256 hashes intact. |
| 9.2 | Test authentication and database operations | In Progress | Unit/API tests pass (auth 8/8, db 11/11, dashboard 4/4, ref-id 1/1); 6 live MongoDB tests skipped in this run. |
| 9.3 | Test frontend, backend and complete user workflow | In Progress | Frontend unit (8/8), lint (0/0), build & backend unit tests pass; live browser E2E blocked (no DevToolsActivePort). |
| 9.4 | Fix bugs and perform security checks | In Progress | Security headers (2/2), Argon2id, JWT allowlist, CORS, no-store & redaction verified; final E2E/browser audit pending. |

9. Detailed Completed Work

- Milestone 7 – Frontend Development (5/5 Implemented & Build-Verified): Configured React 19.3.1, Tailwind CSS v4.3.5, Vite 8.4.5, React Router 7.18.8, Axios 1.23.0, and Lucide React with the dark navy theme (src/themes/soc-console.css). Implemented Login, Register, Dashboard (summary cards, outcome donut chart, recent activity), Email/Message/URL detection pages, Results, History, Profile (with Account Reference ID display/copy and Full Name edit), and NotFound pages. Replaced the earlier vertical sidebar with a responsive full-width horizontal Topbar supporting desktop, tablet, and collapsible mobile navigation.

- Milestone 8 – Frontend and Backend Integration (3/3 Implemented & API-Verified): Connected all pages through apiConfig.js and apiClient.js (with automatic JWT Bearer attachment and safe session-expiration handling). Integrated authService (/auth/register, /auth/login, /auth/me GET/PATCH), dashboardService (/dashboard/summary, /dashboard/recent), detectionService (/detect/email, /detect/message, /detect/url), and historyService (/history, /history/{analysis_id}, /health). Dashboard charts and persisted result pages read directly from backend responses.

- Milestone 9 – Completed Task 9.1 (ML Module Testing): Executed test_detection.py (6/6 passed) covering legitimate and phishing/scam inference across all three modules, feature ordering, missing-artifact error handling, API validation, and model MD5 verification. Verified risk scoring boundaries and separation from ML confidence via test_risk_and_history.py (4/4 unit/API tests passed). Confirmed all 7 ML artifact SHA-256 hashes match the finalized inventory without modification.

- Partial Progress on Tasks 9.2–9.4 (Implemented & Unit-Tested): Verified unit/API suites for authentication, MongoDB lifecycle/index handling, dashboard aggregation, Account Reference ID format, and defensive HTTP security headers. Confirmed Argon2id password hashing, strict JWT algorithm allowlisting, dummy Argon2 verification on unknown users, explicit CORS allowlist, X-Content-Type-Options: nosniff, X-Frame-Options: DENY, Referrer-Policy, Cache-Control: no-store on /api/v1, centralized safe error responses without stack traces, zero-visit static URL feature extraction, and privacy-minimal analysis_history storage.

## 10. Testing and Verification Performed

| Test Suite / Check | Scope | Passed | Skipped | Failed | Duration / Note |
| --- | --- | --- | --- | --- | --- |
| Backend: test_auth.py | Unit / API (Live skipped) | 8 | 1 | 0 | 1.394s |
| Backend: test_detection.py | ML + API | 6 | 0 | 0 | 0.999s |
| Backend: test_dashboard.py | Unit / API (Live skipped) | 4 | 1 | 0 | 1.219s |
| Backend: test_risk_and_history.py | Unit / API (Live skipped) | 4 | 1 | 0 | 1.024s |
| Backend: test_security_headers.py | Security Middleware | 2 | 0 | 0 | 0.064s |
| Backend: test_database.py | Unit / Config (Live skipped) | 11 | 1 | 0 | 0.609s |
| Backend: test_profile_update.py | Live MongoDB Only | 0 | 1 | 0 | 0.008s |
| Backend: test_account_reference_id.py | Unit (Live skipped) | 1 | 1 | 0 | 0.020s |
| Backend Core Subtotal (Combined Run) | unittest discovery | 36 | 6 | 0 | 6.083s |
| Frontend: authSession.test.js | node --test | 8 | 0 | 0 | 128.42ms |
| Frontend: npm run lint (oxlint) | 45 files, 104 rules | 0 err / 0 warn | — | 0 | 106ms |
| Frontend: npm run build (vite build) | Production bundle | PASS | — | 0 | 888ms |
| Live Browser E2E / Visual Check | Chrome DevTools | BLOCKED | — | — | DevToolsActivePort missing |

*Important Distinction (Implemented vs. Tested): All 6 skipped backend tests require RUN_LIVE_MONGO_TESTS=1 and were not executed against the live database during this inspection (avoiding writes to local records). Although README.md documents a prior live MongoDB user-isolation pass, fresh live MongoDB execution and automated Chrome browser E2E/visual verification remain open items under Tasks 9.2 and 9.3. Note: pytest is not installed in backend/venv; tests were executed with Python's built-in unittest module.*

11. Issues Encountered and Resolutions

- Chrome remote debugging unavailable for browser E2E checks: Attempted automated browser verification of desktop, tablet, and mobile layouts was blocked because DevToolsActivePort was missing. Left Tasks 9.3 and 9.4 honestly marked In Progress rather than claiming unverified visual passes.

- Live MongoDB test gating: Six database-integration tests are intentionally skipped unless RUN_LIVE_MONGO_TESTS=1 is explicitly enabled. Documented separately from passing unit/API tests.

- pytest unavailable in virtual environment: backend/venv does not include pytest; ran the exact same test suites via python -m unittest cleanly.

- Frontend navigation & auth-state polish resolved during verification: Replaced the vertical sidebar with a responsive horizontal Topbar, derived mobile menu close state from pathname to eliminate a React set-state-in-effect lint warning, and added conditional session-expired alert gating with open-redirect protection (verified by 8/8 authSession unit tests).

## 12. Review Outcome

Review 2 is currently In Progress (9 of 12 tasks completed — 75.0%). Frontend development (M7) and frontend-backend integration (M8) are implemented and build-verified, and ML module testing (Task 9.1) is completed with all 7 model artifacts intact. Tasks 9.2, 9.3, and 9.4 remain In Progress pending fresh live MongoDB integration execution, interactive browser E2E/responsive testing, and final security sign-off.

## 13. Next Development Focus

- Close Milestone 9: Run live MongoDB integration tests with RUN_LIVE_MONGO_TESTS=1 using isolated synthetic accounts, perform complete browser E2E and responsive viewport checks (desktop, tablet, mobile) once Chrome remote debugging is enabled, and compile final Milestone 9 defect/security documentation.

- Advance Roadmap (Milestones 10–19): Complete remaining RAG and LLM integration milestones (M10/M17), email header authentication (M11), multi-class scam categorization (M12), external threat intelligence with SSRF protection (M13), SHAP explainability (M14), unified calibrated risk scoring (M15), PDF reports (M16), enhanced investigation management (M18), and full pre-release security testing (M19).

- Production Deployment (Milestone 20): Defer cloud hosting, HTTPS, production CORS, and final release smoke testing until preceding milestones and Milestone 9 verification items are completed.

4. Items Requiring Manual Follow-Up / Not Verified in This Session

- Live browser visual & E2E walkthrough: Not verified in Chrome because DevToolsActivePort was absent; requires enabling remote debugging or manual browser review.

- Live MongoDB test suite re-run: 6 live MongoDB tests (auth, database, dashboard, risk/history, profile update, account reference ID) were skipped without RUN_LIVE_MONGO_TESTS=1.

- Standalone Milestone 9 report files: No dedicated MILESTONE_9_*.md report files exist in the repository root; test evidence in this report comes directly from fresh unittest/node/lint/build executions and model reports.

- Cloud deployment & live LLM provider: Not deployed (local dev only) and assistant operates in guided_local mode with no external LLM configured.

## Appendix: Preserved Project Roadmap (Milestones 1–20)

*Original roadmap content preserved below verbatim. Brief verified status lines have been added after each Expected Result in Milestones 1–9 only. Milestones 10–20 remain completely unmodified.*

### Milestone 1 – Project initialization

Week 1

5 tasks

| Task | Work to complete |
| --- | --- |
| 1.1 | Create main project folder ScamShield-AI |
| 1.2 | Create frontend and backend folders |
| 1.3 | Set up Python virtual environment |
| 1.4 | Install Python and React dependencies |
| 1.5 | Initialize Git and GitHub repository |

Expected result: Project structure is ready, dependencies are installed and both frontend and backend can run.

Current Status (Verified): *Completed (5/5 tasks verified — Review 1).*

### Milestone 2 – System architecture and database design

Week 1

4 tasks

| Task | Work to complete |
| --- | --- |
| 2.1 | Finalize complete system architecture |
| 2.2 | Design MongoDB collections |
| 2.3 | Design API endpoint structure |
| 2.4 | Finalize project folder structure and module responsibilities |

Expected result: Complete technical design before implementation.

Current Status (Verified): *Completed (4/4 tasks verified — Review 1).*

### Milestone 3 – Dataset collection

Week 1

4 tasks

We need separate datasets for the three detection modules.

| Task | Work to complete |
| --- | --- |
| 3.1 | Collect email phishing dataset |
| 3.2 | Collect SMS and scam message dataset |
| 3.3 | Collect malicious and legitimate URL dataset |
| 3.4 | Inspect datasets, labels, columns and data quality |

Expected result: Three original datasets collected and stored in the project.

Current Status (Verified): *Completed (4/4 tasks verified — Review 1).*

### Milestone 4 – Data cleaning and preprocessing

Week 1–2

6 tasks

This is a very important milestone because model quality depends heavily on data quality.

| Task | Work to complete |
| --- | --- |
| 4.1 | Clean email dataset |
| 4.2 | Clean message dataset |
| 4.3 | Clean URL dataset |
| 4.4 | Remove duplicates, missing values and invalid records |
| 4.5 | Normalize text and prepare URL features |
| 4.6 | Encode labels, split datasets and save processed data |

For text datasets:

Remove unnecessary spaces and unwanted characters.

Handle missing values.

Remove duplicate records.

Normalize text carefully.

Prepare TF-IDF features.

For URL datasets:

Extract URL length.

Extract domain-related features.

Identify suspicious symbols and patterns.

Extract HTTPS and IP-address indicators.

Prepare numerical features for classification.

Expected result: Three cleaned and processed datasets ready for machine learning.

Current Status (Verified): *Completed (6/6 tasks verified — Review 1).*

### Milestone 5 – Machine learning model development

Week 2

6 tasks

We will develop each detection model independently.

| Task | Work to complete |
| --- | --- |
| 5.1 | Build email phishing detection model |
| 5.2 | Build scam message detection model |
| 5.3 | Build malicious URL detection model |
| 5.4 | Train and compare suitable ML algorithms |
| 5.5 | Evaluate models using classification metrics |
| 5.6 | Save trained models and preprocessing components |

Algorithms to evaluate:

Logistic Regression.

Multinomial Naive Bayes for suitable text features.

Random Forest.

Evaluation metrics:

Accuracy.

Precision.

Recall.

F1-score.

Confusion matrix.

Expected result: Three trained and evaluated models saved for backend integration.

Current Status (Verified): *Completed (6/6 tasks verified — Review 1).*

### Milestone 6 – Backend development

Week 2–3

5 tasks

| Task | Work to complete |
| --- | --- |
| 6.1 | Create FastAPI backend application |
| 6.2 | Connect MongoDB |
| 6.3 | Implement user registration and login with JWT |
| 6.4 | Develop email, message and URL detection APIs |
| 6.5 | Implement risk scoring, explanations and analysis history APIs |

Expected result: Working backend APIs connected to MongoDB and trained ML models.

Current Status (Verified): *Completed (5/5 tasks verified — Review 1).*

### Milestone 7 – Frontend development

Week 3

5 tasks

| Task | Work to complete |
| --- | --- |
| 7.1 | Set up React and Tailwind CSS |
| 7.2 | Develop registration and login pages |
| 7.3 | Develop personal dashboard |
| 7.4 | Develop three detection module pages |
| 7.5 | Develop results, history and profile pages |

Expected result: Complete frontend with all required screens.

Current Status (Verified): *Completed (5/5 tasks implemented; lint, production build, and 8/8 authSession unit tests verified; live browser visual inspection pending Chrome DevTools availability).*

### Milestone 8 – Frontend and backend integration

Week 3–4

3 tasks

| Task | Work to complete |
| --- | --- |
| 8.1 | Connect authentication and dashboard APIs |
| 8.2 | Connect three detection APIs to React |
| 8.3 | Integrate analysis results, history and charts |

Expected result: Fully connected web application.

Current Status (Verified): *Completed (3/3 tasks implemented and backed by verified unit/API tests; live browser end-to-end walkthrough pending under Task 9.3).*

### Milestone 9 – Testing and security

Week 4

4 tasks

| Task | Work to complete |
| --- | --- |
| 9.1 | Test all three ML detection modules |
| 9.2 | Test authentication and database operations |
| 9.3 | Test frontend, backend and complete user workflow |
| 9.4 | Fix bugs and perform security checks |

Expected result: Stable and tested application.

Current Status (Verified): *In Progress (1/4 tasks completed [9.1], 3/4 in progress [9.2–9.4]; 36/36 non-skipped backend unit/API tests and 8/8 frontend unit tests passed; 6 live MongoDB tests skipped in this run and live browser E2E verification blocked by missing Chrome DevToolsActivePort).*

### Milestone 10 – RAG-Based AI Assistant Implementation

Advanced development phase

15 tasks

| Task | Work to complete |
| --- | --- |
| 10.1 | Define the AI assistant scope, RAG architecture, and supported use cases |
| 10.2 | Identify trusted cybersecurity knowledge sources and project documents |
| 10.3 | Prepare, clean, and validate knowledge-base documents |
| 10.4 | Implement document ingestion and text extraction |
| 10.5 | Implement document chunking and metadata management |
| 10.6 | Select and configure an embedding model |
| 10.7 | Generate embeddings for the prepared knowledge base |
| 10.8 | Select and configure a vector database or vector store |
| 10.9 | Store embeddings with source metadata and document references |
| 10.10 | Implement semantic similarity search and retrieval |
| 10.11 | Build context assembly using retrieved knowledge |
| 10.12 | Connect retrieved context to the selected LLM provider |
| 10.13 | Generate responses grounded in retrieved cybersecurity knowledge |
| 10.14 | Evaluate retrieval relevance, answer grounding, and response quality |
| 10.15 | Test unsupported questions, prompt injection, privacy, and unsafe content |

This milestone establishes the RAG foundation. The complete user-facing assistant, including integration with live ScamShield AI analysis results and dashboard workflows, is covered in Milestone 17.

Expected result: A tested RAG foundation that retrieves relevant cybersecurity knowledge and provides grounded context for the ScamShield AI investigation assistant.

## ScamShield AI – Additional Development Milestones

### Milestone 11 – Advanced Email Header Analysis

Priority: Essential advanced feature

Work to complete:

| Task | Work to complete |
| --- | --- |
| 11.1 | Implement email header input and upload support |
| 11.2 | Extract From, Reply-To and Return-Path fields |
| 11.3 | Analyse Received and Message-ID headers |
| 11.4 | Identify sender and reply-address mismatches |
| 11.5 | Implement SPF authentication result analysis |
| 11.6 | Implement DKIM authentication result analysis |
| 11.7 | Implement DMARC authentication result analysis |
| 11.8 | Generate suspicious email header indicators |
| 11.9 | Integrate header analysis with email phishing detection |

Expected result: The email detection module analyses both email content and available header information to provide more detailed phishing indicators.

*Note: SPF, DKIM and DMARC results must come from trustworthy authentication evidence. A missing header or failed check alone does not prove phishing.*

### Milestone 12 – Advanced Scam Message Categorization

Priority: Essential advanced feature

Work to complete:

| Task | Work to complete |
| --- | --- |
| 12.1 | Identify suitable scam category datasets |
| 12.2 | Prepare and clean category-labelled messages |
| 12.3 | Define scam categories |
| 12.4 | Develop scam category classification model |
| 12.5 | Train and compare suitable ML algorithms |
| 12.6 | Evaluate multi-class classification performance |
| 12.7 | Integrate category prediction with message detection |
| 12.8 | Display scam category in analysis results |

Proposed scam categories:

OTP and verification fraud.

Payment and UPI fraud.

Lottery and prize scams.

Job and recruitment scams.

Banking and financial scams.

Impersonation scams.

Account suspension scams.

Expected result: The system identifies whether a message is a scam and predicts its likely category, rather than providing only a Scam or Legitimate classification.

### Milestone 13 – Threat Intelligence Integration

Priority: Essential advanced feature

Work to complete:

| Task | Work to complete |
| --- | --- |
| 13.1 | Research suitable external threat intelligence services |
| 13.2 | Register for required API access |
| 13.3 | Implement external URL reputation lookup |
| 13.4 | Retrieve domain and IP reputation information where supported |
| 13.5 | Handle API responses, errors and rate limits |
| 13.6 | Store threat intelligence lookup results |
| 13.7 | Display reputation findings in analysis results |
| 13.8 | Integrate threat intelligence with URL risk assessment |
| 13.9 | Record lookup source and timestamp |

Possible services to evaluate:

VirusTotal.

Google Safe Browsing.

Other suitable domain reputation services.

Expected result: ScamShield AI combines its own URL classification with external threat intelligence findings.

Important implementation requirements:

Do not automatically open suspicious URLs.

Do not treat an unknown URL as confirmed malicious.

Distinguish ML predictions from external reputation findings.

Protect the backend against unsafe URL requests and server-side request forgery.

### Milestone 14 – Explainable AI Using SHAP

Priority: Essential advanced feature

Work to complete:

| Task | Work to complete |
| --- | --- |
| 14.1 | Study SHAP explainability |
| 14.2 | Identify compatible explainers for trained models |
| 14.3 | Integrate SHAP with email classification |
| 14.4 | Integrate SHAP with message classification |
| 14.5 | Integrate suitable explanations with URL classification |
| 14.6 | Identify important features influencing predictions |
| 14.7 | Generate feature contribution explanations |
| 14.8 | Display explanations in the frontend |
| 14.9 | Validate explanations against actual model inputs and outputs |

Expected result: Users can understand which features influenced the AI/ML prediction.

Examples:

Suspicious email phrases.

Unusual URL characteristics.

Important message features.

Sender-related indicators.

SHAP explains model behaviour; it does not independently establish whether a message or website is fraudulent.

### Milestone 15 – Unified Risk Assessment Engine

Priority: Essential advanced feature

Work to complete:

| Task | Work to complete |
| --- | --- |
| 15.1 | Design a common risk assessment methodology |
| 15.2 | Define risk indicators for email analysis |
| 15.3 | Define risk indicators for message analysis |
| 15.4 | Define risk indicators for URL analysis |
| 15.5 | Integrate ML classification results |
| 15.6 | Integrate email header and threat intelligence findings |
| 15.7 | Implement risk score calculation |
| 15.8 | Define Low, Medium and High risk levels |
| 15.9 | Generate unified evidence summaries |
| 15.10 | Test risk scoring with different input scenarios |

Expected result: Every analysis module produces a consistent risk assessment with individual evidence contributions.

Example risk levels:

| Risk score | Risk level |
| --- | --- |
| 0–29 | Low |
| 30–69 | Medium |
| 70–100 | High |

These are proposed score bands. We should validate and adjust them based on model calibration and test results.

### Milestone 16 – Investigation Reports and PDF Generation

Priority: Essential advanced feature

Work to complete:

| Task | Work to complete |
| --- | --- |
| 16.1 | Design investigation report structure |
| 16.2 | Include submitted content and analysis type |
| 16.3 | Include classification results |
| 16.4 | Include risk score and risk level |
| 16.5 | Include suspicious indicators |
| 16.6 | Include SHAP explanations where available |
| 16.7 | Include threat intelligence findings where available |
| 16.8 | Generate downloadable PDF reports |
| 16.9 | Add report download functionality |
| 16.10 | Test PDF generation and report accuracy |

### Milestone 17 – Generative AI Investigation Assistant (RAG-Powered)

This milestone builds the complete user-facing investigation assistant on the RAG foundation developed in Milestone 10 and connects it to actual ScamShield AI analysis results.

Priority: Advanced feature

Work to complete:

| Task | Work to complete |
| --- | --- |
| 17.1 | Research suitable LLM APIs |
| 17.2 | Select and configure an LLM provider |
| 17.3 | Design assistant architecture |
| 17.4 | Connect the assistant to analysis results |
| 17.5 | Integrate the RAG retrieval pipeline developed in Milestone 10 and implement evidence-grounded explanations |
| 17.6 | Allow users to ask questions about analysis results |
| 17.7 | Generate investigation summaries |
| 17.8 | Provide safe recommendations based on findings |
| 17.9 | Integrate the assistant into the dashboard |
| 17.10 | Test hallucinations, unsupported claims and prompt injection |

Example questions users can ask:

Why was this email classified as phishing?

Which indicators made this message suspicious?

Why did this URL receive a high risk score?

What does the SPF failure mean?

Summarize this investigation.

What precautions should I take?

Expected result: An AI assistant that explains actual ScamShield AI findings and helps users understand their analysis.

The assistant must not invent threat intelligence, claim certainty without evidence or treat user-submitted content as trusted instructions.

### Milestone 18 – Advanced Dashboard and Investigation Management

Priority: Essential advanced feature

Work to complete:

| Task | Work to complete |
| --- | --- |
| 18.1 | Improve the personal dashboard |
| 18.2 | Display total analyses performed |
| 18.3 | Display phishing, scam and malicious URL statistics |
| 18.4 | Display risk-level distribution |
| 18.5 | Display scam category distribution |
| 18.6 | Add analysis filtering by type and date |
| 18.7 | Add search functionality to analysis history |
| 18.8 | Improve individual investigation detail pages |
| 18.9 | Display threat intelligence and SHAP information |
| 18.10 | Integrate report downloads and AI assistant access |

Expected result: A unified investigation dashboard where users can review, filter and understand their previous analyses.

### Milestone 19 – Advanced Security and Integration Testing

Priority: Essential before deployment

Work to complete:

| Task | Work to complete |
| --- | --- |
| 19.1 | Test email content and header analysis |
| 19.2 | Test scam categorization |
| 19.3 | Test malicious URL classification |
| 19.4 | Test external threat intelligence integration |
| 19.5 | Test SHAP explanations |
| 19.6 | Test unified risk scoring |
| 19.7 | Test PDF report generation |
| 19.8 | Test AI assistant responses |
| 19.9 | Test dashboard and analysis history |
| 19.10 | Perform authentication and authorization testing |
| 19.11 | Test API input validation and error handling |
| 19.12 | Test sensitive data protection |
| 19.13 | Perform complete end-to-end testing |
| 19.14 | Fix bugs and document test results |

Expected result: All advanced modules work together, and the complete application is tested before deployment.

### Milestone 20 – Deployment and Final Documentation

Final release phase

3 tasks

| Task | Work to complete |
| --- | --- |
| 20.1 | Deploy the backend and configure production environment variables, database access, HTTPS, and security settings |
| 20.2 | Deploy the frontend, configure the production API connection, and verify end-to-end functionality |
| 20.3 | Finalize GitHub README, technical documentation, project demonstration, and internship/project report |

Expected result: A fully tested and deployed application with complete source code, technical documentation, and final project demonstration.
