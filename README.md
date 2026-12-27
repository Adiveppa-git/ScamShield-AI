# 🛡️ ScamShield AI
### Multi-Channel Cyber Fraud Detection and Investigation Platform

ScamShield AI is an AI/ML-powered web application designed to identify phishing emails, fraudulent messages, and malicious URLs using Machine Learning and Natural Language Processing (NLP).

The platform aims to help users identify potential cyber fraud through automated content classification, risk scoring, suspicious indicators, and explainable detection results.

**Project Type:** AI & ML Internship Project – SURE Trust  
**Development Timeline:** One Month  
**Project Status:** In Progress

---

## 🎯 Project Objectives

- Detect phishing and fraudulent emails.
- Identify scam messages from SMS, WhatsApp, Instagram, and Facebook through user-submitted content.
- Detect malicious and phishing URLs.
- Generate risk scores and suspicious indicators.
- Provide understandable explanations for detection results.
- Maintain user analysis history through a personal dashboard.

## ✨ Planned Features

### 1. Email Phishing Detection
Analyze user-submitted email content and classify it as phishing or legitimate.

### 2. Scam Message Detection
Identify potentially fraudulent messages submitted through manual text input or file upload.

### 3. Malicious URL Detection
Analyze website URLs using extracted URL characteristics and machine learning classification.

### 4. Explainable Detection Results
Display:
- Prediction results
- Risk scores
- Risk levels
- Suspicious indicators
- Classification explanations

### 5. User Authentication
- User registration and login
- JWT-based authentication
- Secure password hashing

### 6. Personal Dashboard
- Total analyses
- Detection statistics
- Recent activity
- Analysis history

### 7. User Profile Management
Allow users to view and manage their profile information.

---

## 🛠️ Technology Stack

| Component | Technology |
|---|---|
| Frontend | React.js |
| Styling | Tailwind CSS v4 |
| Frontend Build Tool | Vite |
| Code Linter | Oxlint |
| Backend | Python, FastAPI |
| Database | MongoDB |
| Machine Learning | Scikit-learn |
| NLP | TF-IDF |
| Classification | Logistic Regression, Naive Bayes, Random Forest |
| Authentication | JWT |
| Password Security | Argon2 |
| Data Processing | Pandas, NumPy |
| Model Persistence | Joblib |
| Charts | Recharts |
| Version Control | Git and GitHub |

*Algorithms and packages will be finalized based on implementation requirements and model evaluation.*

---

## 🏗️ Project Structure

```text
ScamShield-AI/
│
├── docs/
│   ├── architecture.md
│   ├── database-design.md
│   ├── api-design.md
│   └── project-structure.md
│
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── core/               (__init__.py)
│   │   ├── database/           (__init__.py)
│   │   ├── models/             (__init__.py)
│   │   ├── schemas/            (__init__.py)
│   │   ├── api/                (__init__.py, endpoints/__init__.py)
│   │   ├── services/           (__init__.py)
│   │   ├── ml/                 (common/, email_detection/, message_detection/, url_detection/, saved_models/)
│   │   ├── utils/
│   │   └── tests/
│   ├── datasets/
│   │   ├── raw/                (email/, message/, url/)
│   │   ├── processed/          (email/, message/, url/)
│   │   ├── README.md
│   │   ├── dataset_inventory.csv
│   │   └── verify_datasets.py
│   ├── venv/
│   └── requirements.txt
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/
│   │   ├── context/
│   │   ├── hooks/
│   │   ├── layouts/
│   │   ├── pages/              (Login, Register, Dashboard, EmailDetection, MessageDetection, URLDetection, History, Profile)
│   │   ├── services/
│   │   ├── utils/
│   │   ├── App.css
│   │   ├── App.jsx
│   │   ├── index.css
│   │   └── main.jsx
│   ├── .gitignore
│   ├── .oxlintrc.json
│   ├── package.json
│   ├── package-lock.json
│   └── vite.config.js
│
├── .gitignore
└── README.md
```

Preprocessing, feature-extraction, ML training, evaluation, and model-verification scripts are implemented under `backend/app/ml/` (three trained `.joblib` models and two `.joblib` vectorizers are saved locally and ignored by `.gitignore`). FastAPI endpoints, MongoDB integration, and frontend feature pages belong to future milestones and are **not yet implemented**. Empty backend package folders contain only `__init__.py` markers. See [docs/project-structure.md](docs/project-structure.md) for the complete planned module layout and responsibilities.

## 📚 Technical Documentation

- [System Architecture](docs/architecture.md) — Technology stack, high-level flow, three independent ML modules, risk-score ranges, and Mermaid diagrams.
- [Database Design](docs/database-design.md) — MongoDB `scamshield_ai` schema (`users`, `analysis_history`), indexes, validation, and user-isolation security.
- [API Endpoint Design](docs/api-design.md) — All 15 planned `/api/v1` and `/health` endpoints, JWT auth flow, payloads, error format, and upload/pagination rules.
- [Project Folder Structure](docs/project-structure.md) — Full backend and frontend directory layout and module responsibilities.
- [Milestone 1–5 Completion Audit](PROJECT_MILESTONE_COMPLETION_AUDIT.md) — Evidence-based audit across all 25 tasks in Milestones 1–5.
- [Dataset Documentation](backend/datasets/README.md) — Raw dataset details, label mappings, quality observations, and verification script.
- [Final Preprocessing Report](backend/datasets/processed/final/final_preprocessing_report.md) — Label encoding, group-aware splits, training-only TF-IDF evidence, and regeneration command.
- [Model Inventory](backend/app/ml/saved_models/model_inventory.json) — Machine-readable inventory of all three finalized models, preprocessing paths, dimensions, and MD5 checksums.
- [Model Comparison Report](backend/app/ml/saved_models/model_comparison_report.md) — Cross-domain algorithm comparison and selection rationales.
- [Comprehensive Evaluation Report](backend/app/ml/saved_models/comprehensive_evaluation_report.md) — Full validation/test metrics, confusion matrices, SVG plots, and limitations.

---

## 🧠 Machine Learning Approach

The project will contain three independent detection modules.

**Email and Message Classification**
- Dataset collection and cleaning
- Text preprocessing
- TF-IDF vectorization
- Model training and comparison
- Classification evaluation

**URL Classification**
- URL feature extraction
- Dataset preprocessing
- Machine learning classification
- Model evaluation

Model performance will be measured using:
- Accuracy
- Precision
- Recall
- F1-score
- Confusion Matrix

The final algorithms will be selected based on actual evaluation results.

---

## 🗄️ Database Design

The application will use MongoDB with two primary collections.

**Users**
- _id
- name
- email
- password_hash
- created_at

**Analysis History**
- _id
- user_id
- analysis_type
- submitted_content
- prediction
- risk_score
- explanation
- created_at

---

## 🚀 Development Roadmap

| Milestone | Description | Status |
|---|---|---|
| 1 | Project Initialization | Completed (5/5) |
| 2 | System Architecture and Database Design | Completed (4/4) |
| 3 | Dataset Collection | Completed (4/4) |
| 4 | Data Cleaning and Preprocessing | Completed (6/6) *(Scripts, reports & metadata pushed; large generated CSV/NPZ/joblib artifacts kept local)* |
| 5 | ML Model Training and Evaluation | Completed (6/6) *(3 models trained, compared, evaluated & verified; `*.joblib` artifacts kept local)* |
| 6 | Backend Development | Completed (5/5) *(FastAPI, async PyMongo, Argon2id/JWT, 3 ML detection APIs, Phase A risk/indicators & history)* |
| 7 | Frontend Development | Implemented (5/5) *(Build/lint/API verified; interactive Chrome console check pending remote debugging)* |
| 8 | Frontend-Backend Integration | Completed (3/3) *(API/build/lint/Mongo verified; interactive Chrome console check pending remote debugging)* |
| 9 | Testing and Security | Pending |
| 10 | Deployment and Documentation | Pending |

---

## 💻 Local Development Setup

### Prerequisites

- Python 3.10.11
- Node.js and npm
- Git
- MongoDB (required when database integration begins)

### 1. Clone the Repository

```bash
git clone https://github.com/Adiveppa-git/ScamShield-AI.git
cd ScamShield-AI
```

### 2. Backend Environment Setup

```bash
cd backend
python -m venv venv
```

Activate on Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

Install backend dependencies:

```bash
pip install -r requirements.txt
```

### 3. Frontend Setup

Open another terminal:

```bash
cd frontend
npm install
npm install tailwindcss @tailwindcss/vite
```

Start the frontend development server:

```bash
npm run dev
```

Open:

```text
http://localhost:5173/
```

---

## 🔒 Security Considerations

- Secure password hashing.
- JWT-based authentication.
- Environment-based configuration for secrets.
- Protected user-specific analysis history.
- Input validation and error handling.
- Secure handling of uploaded content.

---

## 📌 Current Development Progress

**Completed:**
- **Milestone 1 — Project Initialization (5/5):** Created project repository, `frontend/` and `backend/` directory structure, Python `3.10.11` virtual environment with backend dependencies, React/Vite + Tailwind CSS v4 frontend scaffold (lint, build & dev server verified), Git/GitHub sync, and root `.gitignore`. *(Note: FastAPI application implementation and `/health` endpoint are pending Milestone 6.)*
- **Milestone 2 — System Architecture and Database Design (4/4):** Finalized technical documentation in `docs/` (`architecture.md`, `database-design.md`, `api-design.md`, `project-structure.md`) and created the approved empty backend package skeleton (`__init__.py` markers) and empty frontend feature directories. *(Design only — no app code, APIs, database connections, or trained models yet.)*
- **Milestone 3 — Dataset Collection (4/4):** Collected, verified, and documented all three original raw datasets in `backend/datasets/` (`CEAS_08.csv`, `SMSSpamCollection`, `PhiUSIIL_Phishing_URL_Dataset.csv`).
- **Milestone 4 — Data Cleaning and Preprocessing (6/6):** Implemented reproducible cleaning, normalization, static URL feature extraction, unified label encoding, leakage-free `StratifiedGroupKFold` splitting (seed `42`), and training-only TF-IDF vectorization under `backend/app/ml/`. *(Large generated CSV/NPZ/joblib files are kept locally and excluded from GitHub; run `backend\venv\Scripts\python.exe backend\app\ml\prepare_final_datasets.py` to regenerate final splits.)*
- **Milestone 5 — ML Model Training and Evaluation (6/6):** Trained, compared, evaluated, and verified three independent detection models (held-out test F1-scores shown; `*.joblib` model files remain local and gitignored):
  - **Email Phishing Detection:** Logistic Regression (`C=5.0`, `liblinear`) — test F1 **`99.80%`** (recall `99.82%`, precision `99.78%`).
  - **Scam Message Detection:** Multinomial Naive Bayes (`alpha=0.01`) — test F1 **`91.89%`** (recall `85.86%`, precision `98.84%`). *Known limitation:* recall dropped from `98.06%` on validation to `85.86%` on held-out test (`14` FN / `99` spam) due to low smoothing on rare unseen SMS tokens.
  - **Malicious URL Detection:** Random Forest (`100` trees, `max_depth=20`, `class_weight='balanced'`) — test F1 **`99.40%`** (recall `98.95%`, precision `99.84%`). *Known limitation:* PhiUSIIL legitimate URLs are `100%` bare root-level `https://www.<domain>` homepages, causing false positives on legitimate deep links (e.g., `https://github.com/python/cpython`).

- **Milestone 6 — Backend Development (5/5) + Phase A Risk Hardening:** Implemented FastAPI app (`GET /health`), async PyMongo `scamshield_ai` (`GET /health/database`, `users` & `analysis_history` indexes), Argon2id/JWT auth (`/api/v1/auth/*`), startup-loaded ML detection APIs (`/api/v1/detect/{email,message,url}`), explainable risk scoring & recommendations, and user-isolated history APIs (`/api/v1/history`). Phase A added orthogonal suspicious-indicator rules (bank/financial details, PII solicitation, high daily earnings, social-media task scams), multi-indicator corroboration bonuses, deduplication, and cautious Low-risk recommendation copy for uncertain or flagged inputs (models untouched). Backend test suite: **`39 / 39` passed** (including live MongoDB integration tests).
- **Milestone 7 — Frontend Development (5/5 Implemented):** React 19 + Vite + Tailwind CSS v4 cybersecurity UI with JWT auth & route guards, Security Dashboard, Email/Message/URL detection forms, Results (live handoff + direct reload), Analysis History (server-side pagination & filtering), and read-only Profile (`oxlint`: `0` warnings / `0` errors; `vite build`: PASS; interactive Chrome click-through/console check pending remote debugging).

- **Milestone 8 — Frontend–Backend Integration (3/3 Completed):** Connected authentication (`/api/v1/auth/*`), exact server-side dashboard aggregation & charts (`/api/v1/dashboard/{summary,recent}` — Detection Outcome, Risk Distribution, and Detection Type Breakdown), all three ML detection APIs with strict ObjectId navigation validation (`/api/v1/detect/{email,message,url}`), and persisted results/history views (`/api/v1/history`, including `model_name` persistence for reload consistency). Live end-to-end API/MongoDB verification, **`44/44`** backend tests, `oxlint` (`0` warnings / `0` errors), `vite build`, and all `7/7` Milestone 5 model checksums passed. *(Interactive Chrome click-through remains pending because Chrome remote debugging is unavailable in this environment.)*

**Currently Planned (Next):**
- **Milestone 9:** Dedicated testing, security audit, and interactive browser verification.
- **Future ML Phase B (Not Started):** Expand message training corpus with modern WhatsApp/social-media task scams, currency-preserving tokenization, and smoothing/model re-evaluation.

---

## 👨‍💻 Project Information

**Project Name:** ScamShield AI  
**Organization:** SURE Trust  
**Project Domain:** Artificial Intelligence, Machine Learning and Cybersecurity  
**Developer:** Adiveppa Dundappa Mamadapur

**GitHub Repository:**  
https://github.com/Adiveppa-git/ScamShield-AI

---

*ScamShield AI is being developed as an AI/ML internship project with the goal of building an explainable, web-based cyber fraud detection platform.*
