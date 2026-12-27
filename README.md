
# ðŸ›¡ï¸ ScamShield AI
### Multi-Channel Cyber Fraud Detection and Investigation Platform

ScamShield AI is an AI/ML-powered web application designed to identify potential cyber fraud across emails, text messages, and URLs using Machine Learning and Natural Language Processing (NLP).

The platform combines machine-learning classification, suspicious indicator analysis, risk scoring, authentication, investigation history, and explainable detection results.

**Project Type:** AI & ML Internship Project â€“ SURE Trust  
**Project Domain:** Artificial Intelligence, Machine Learning and Cybersecurity  
**Project Status:** Core Platform Developed | Advanced Development Roadmap  
**Development Approach:** Milestone-Based Development

> **Note:** This README describes the core platform and complete development roadmap. Advanced features are identified as planned unless their implementation has been completed and verified. Deployment and final documentation are intentionally deferred until all advanced development and testing milestones are completed.

---

## ðŸŽ¯ Project Objectives

- Detect phishing and fraudulent emails.
- Identify scam messages from SMS, WhatsApp, Instagram, and Facebook.
- Detect malicious and phishing URLs.
- Generate risk scores and suspicious indicators.
- Provide understandable explanations for detection results.
- Maintain user analysis history through a personal dashboard.
- Integrate external threat intelligence for enhanced fraud investigation.
- Implement explainable AI for model prediction transparency.
- Generate downloadable investigation reports.
- Develop an evidence-grounded AI investigation assistant.
- Provide a unified platform for cyber fraud detection and investigation.

---

## âœ¨ Core Platform Modules

### 1. Email Phishing Detection

- Analyse user-submitted email content.
- Identify phishing-related language and suspicious patterns.
- Classify emails as phishing or legitimate.
- Generate risk scores and suspicious indicators.

### 2. Scam Message Detection

- Analyse suspicious messages submitted by users.
- Support message content from SMS, WhatsApp, Instagram, and Facebook.
- Identify fraudulent messages using NLP and machine learning.
- Generate classification results and risk information.

### 3. Malicious URL Detection

- Analyse submitted URLs using extracted URL characteristics.
- Identify suspicious URL patterns.
- Classify potentially malicious and legitimate URLs.
- Generate risk scores and detection indicators.

### 4. Risk Assessment and Explainable Results

Display:
- Prediction results.
- Risk scores.
- Risk levels.
- Suspicious indicators.
- Classification explanations.
- Safety recommendations.

### 5. User Authentication

- User registration and login.
- JWT-based authentication.
- Secure password hashing.
- Protected application routes.

### 6. Personal Dashboard

- Total analyses.
- Detection statistics.
- Risk distribution.
- Recent activity.
- Analysis history.

### 7. User Profile Management

Allow authenticated users to view and manage their profile information.

### 8. Investigation Management

Maintain analysis records and provide access to previous detection results.

---

## ðŸ› ï¸ Technology Stack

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

Additional technologies and external services will be introduced as required by the advanced development milestones.

---

## ðŸ§  Machine Learning Approach

ScamShield AI contains three independent detection workflows.

### Email Classification

- Dataset collection and cleaning.
- Text preprocessing.
- TF-IDF vectorization.
- Model training and comparison.
- Phishing classification.
- Model evaluation.

### Message Classification

- Dataset collection and cleaning.
- Text normalization.
- TF-IDF feature extraction.
- Scam classification.
- Model evaluation.

### URL Classification

- URL parsing.
- URL feature extraction.
- Numerical feature preparation.
- Machine-learning classification.
- Model evaluation.

### Evaluation Metrics

- Accuracy.
- Precision.
- Recall.
- F1-score.
- Confusion Matrix.

### Current Model Results

| Detection Module | Selected Algorithm | Test F1-score |
|---|---|---:|
| Email Phishing Detection | Logistic Regression | 99.80% |
| Scam Message Detection | Multinomial Naive Bayes | 91.89% |
| Malicious URL Detection | Random Forest | 99.40% |

These results represent the previously evaluated models and datasets. They do not guarantee equivalent performance on new or real-world inputs.

---

## ðŸ—ï¸ High-Level System Architecture

```text
                  USER
                   |
                   â–¼
          REACT FRONTEND
                   |
       â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
       |           |           |
       â–¼           â–¼           â–¼
     EMAIL      MESSAGE       URL
   DETECTION   DETECTION   DETECTION
       |           |           |
       â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                   |
                   â–¼
             FASTAPI BACKEND
                   |
       â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
       |           |           |
       â–¼           â–¼           â–¼
      ML       RISK ENGINE   MONGODB
    MODELS     & INDICATORS  DATABASE
       |           |           |
       â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                   |
                   â–¼
          ANALYSIS RESULTS
                   |
                   â–¼
             USER DASHBOARD
```

### Planned Advanced Architecture

```text
         EXISTING DETECTION PLATFORM
                    |
          â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
          |         |          |
          â–¼         â–¼          â–¼
       HEADER    THREAT      SHAP
      ANALYSIS INTELLIGENCE EXPLANATION
          |         |          |
          â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                    |
                    â–¼
           UNIFIED RISK ENGINE
                    |
          â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
          |         |          |
          â–¼         â–¼          â–¼
       INVEST.   ADVANCED   GENERATIVE
       REPORTS   DASHBOARD  AI ASSISTANT
          |         |          |
          â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                    |
                    â–¼
             INTEGRATION TESTING
                    |
                    â–¼
              FINAL DEPLOYMENT
```

---

# ðŸ—ºï¸ Complete Project Development Roadmap

The project is organised into 19 milestones covering core development, advanced AI/ML capabilities, investigation features, security, testing, and final deployment.

## Phase 1 â€“ Core Platform Development

### Milestone 1 â€“ Project Initialization
**Status: Completed (5/5)**

- 1.1 Create main project folder.
- 1.2 Create frontend and backend folders.
- 1.3 Set up Python virtual environment.
- 1.4 Install Python and React dependencies.
- 1.5 Initialize Git and GitHub repository.

### Milestone 2 â€“ System Architecture and Database Design
**Status: Completed (4/4)**

- 2.1 Finalize complete system architecture.
- 2.2 Design MongoDB collections.
- 2.3 Design API endpoint structure.
- 2.4 Finalize project folder structure and module responsibilities.

### Milestone 3 â€“ Dataset Collection
**Status: Completed (4/4)**

- 3.1 Collect email phishing dataset.
- 3.2 Collect SMS and scam message dataset.
- 3.3 Collect malicious and legitimate URL dataset.
- 3.4 Inspect datasets, labels, columns, and data quality.

### Milestone 4 â€“ Data Cleaning and Preprocessing
**Status: Completed (6/6)**

- 4.1 Clean email dataset.
- 4.2 Clean message dataset.
- 4.3 Clean URL dataset.
- 4.4 Remove duplicates, missing values, and invalid records.
- 4.5 Normalize text and prepare URL features.
- 4.6 Encode labels, split datasets, and save processed data.

### Milestone 5 â€“ Machine Learning Model Development
**Status: Completed (6/6)**

- 5.1 Build email phishing detection model.
- 5.2 Build scam message detection model.
- 5.3 Build malicious URL detection model.
- 5.4 Train and compare suitable ML algorithms.
- 5.5 Evaluate models using classification metrics.
- 5.6 Save trained models and preprocessing components.

### Milestone 6 â€“ Backend Development
**Status: Completed (5/5)**

- 6.1 Create FastAPI backend application.
- 6.2 Connect MongoDB.
- 6.3 Implement user registration and login with JWT.
- 6.4 Develop email, message, and URL detection APIs.
- 6.5 Implement risk scoring, explanations, and analysis history APIs.

### Milestone 7 â€“ Frontend Development
**Status: Implemented (5/5)**

- 7.1 Set up React and Tailwind CSS.
- 7.2 Develop registration and login pages.
- 7.3 Develop personal dashboard.
- 7.4 Develop three detection module pages.
- 7.5 Develop results, history, and profile pages.

### Milestone 8 â€“ Frontend and Backend Integration
**Status: Completed (3/3)**

- 8.1 Connect authentication and dashboard APIs.
- 8.2 Connect three detection APIs to React.
- 8.3 Integrate analysis results, history, and charts.

### Milestone 9 â€“ Testing and Security
**Status: Testing and verification phase**

- 9.1 Test all three ML detection modules.
- 9.2 Test authentication and database operations.
- 9.3 Test frontend, backend, and complete user workflow.
- 9.4 Fix bugs and perform security checks.

Expected result: A stable and tested core application.

---

# Phase 2 â€“ Advanced AI/ML Development

## Milestone 11 â€“ Advanced Email Header Analysis
**Priority: Essential Advanced Feature**

- 11.1 Implement email header input and upload support.
- 11.2 Extract From, Reply-To, and Return-Path fields.
- 11.3 Analyse Received and Message-ID headers.
- 11.4 Identify sender and reply-address mismatches.
- 11.5 Implement SPF authentication result analysis.
- 11.6 Implement DKIM authentication result analysis.
- 11.7 Implement DMARC authentication result analysis.
- 11.8 Generate suspicious email header indicators.
- 11.9 Integrate header analysis with email phishing detection.

Expected result: Analyse both email content and available header information to provide more detailed phishing indicators.

Note: Missing authentication evidence or a failed check alone does not prove phishing.

## Milestone 12 â€“ Advanced Scam Message Categorization
**Priority: Essential Advanced Feature**

- 12.1 Identify suitable scam category datasets.
- 12.2 Prepare and clean category-labelled messages.
- 12.3 Define scam categories.
- 12.4 Develop scam category classification model.
- 12.5 Train and compare suitable ML algorithms.
- 12.6 Evaluate multi-class classification performance.
- 12.7 Integrate category prediction with message detection.
- 12.8 Display scam category in analysis results.

### Proposed Scam Categories

1. OTP and verification fraud.
2. Payment and UPI fraud.
3. Lottery and prize scams.
4. Job and recruitment scams.
5. Banking and financial scams.
6. Impersonation scams.
7. Account suspension scams.

Expected result: Predict the likely scam category instead of providing only Scam or Legitimate classification.

## Milestone 13 â€“ Threat Intelligence Integration
**Priority: Essential Advanced Feature**

- 13.1 Research suitable external threat intelligence services.
- 13.2 Register for required API access.
- 13.3 Implement external URL reputation lookup.
- 13.4 Retrieve domain and IP reputation information where supported.
- 13.5 Handle API responses, errors, and rate limits.
- 13.6 Store threat intelligence lookup results.
- 13.7 Display reputation findings in analysis results.
- 13.8 Integrate threat intelligence with URL risk assessment.
- 13.9 Record lookup source and timestamp.

### Possible Services

- VirusTotal.
- Google Safe Browsing.
- Other suitable domain reputation services.

Expected result: Combine internal ML classification with external threat intelligence findings.

Security requirements:
- Never automatically open suspicious URLs.
- Do not treat unknown URLs as confirmed malicious.
- Distinguish ML predictions from external reputation findings.
- Protect against unsafe URL requests and SSRF.

## Milestone 14 â€“ Explainable AI Using SHAP
**Priority: Essential Advanced Feature**

- 14.1 Study SHAP explainability.
- 14.2 Identify compatible explainers for trained models.
- 14.3 Integrate SHAP with email classification.
- 14.4 Integrate SHAP with message classification.
- 14.5 Integrate suitable explanations with URL classification.
- 14.6 Identify important features influencing predictions.
- 14.7 Generate feature contribution explanations.
- 14.8 Display explanations in the frontend.
- 14.9 Validate explanations against actual model inputs and outputs.

Expected result: Help users understand which features influenced an AI/ML prediction.

SHAP explains model behaviour; it does not independently establish fraud.

## Milestone 15 â€“ Unified Risk Assessment Engine
**Priority: Essential Advanced Feature**

- 15.1 Design a common risk assessment methodology.
- 15.2 Define risk indicators for email analysis.
- 15.3 Define risk indicators for message analysis.
- 15.4 Define risk indicators for URL analysis.
- 15.5 Integrate ML classification results.
- 15.6 Integrate email header and threat intelligence findings.
- 15.7 Implement risk score calculation.
- 15.8 Define Low, Medium, and High risk levels.
- 15.9 Generate unified evidence summaries.
- 15.10 Test risk scoring with different input scenarios.

### Proposed Risk Levels

| Risk Score | Risk Level |
|---|---|
| 0â€“29 | Low |
| 30â€“69 | Medium |
| 70â€“100 | High |

These score bands must be validated and adjusted using model calibration and test results.

Expected result: Every analysis module produces a consistent risk assessment with individual evidence contributions.

## Milestone 16 â€“ Investigation Reports and PDF Generation
**Priority: Essential Advanced Feature**

- 16.1 Design investigation report structure.
- 16.2 Include submitted content and analysis type.
- 16.3 Include classification results.
- 16.4 Include risk score and risk level.
- 16.5 Include suspicious indicators.
- 16.6 Include SHAP explanations where available.
- 16.7 Include threat intelligence findings where available.
- 16.8 Generate downloadable PDF reports.
- 16.9 Add report download functionality.
- 16.10 Test PDF generation and report accuracy.

Expected result: Users can download structured investigation reports containing actual analysis results and supporting evidence.

## Milestone 17 â€“ Generative AI Investigation Assistant
**Priority: Advanced Feature**

- 17.1 Research suitable LLM APIs.
- 17.2 Select and configure an LLM provider.
- 17.3 Design assistant architecture.
- 17.4 Connect the assistant to analysis results.
- 17.5 Implement evidence-grounded explanations.
- 17.6 Allow users to ask questions about analysis results.
- 17.7 Generate investigation summaries.
- 17.8 Provide safe recommendations based on findings.
- 17.9 Integrate the assistant into the dashboard.
- 17.10 Test hallucinations, unsupported claims, and prompt injection.

### Example Assistant Questions

- Why was this email classified as phishing?
- Which indicators made this message suspicious?
- Why did this URL receive a high risk score?
- What does the SPF failure mean?
- Summarize this investigation.
- What precautions should I take?

Expected result: An AI assistant that explains actual ScamShield AI findings and helps users understand their analysis.

Security requirements:
- Do not invent threat intelligence.
- Do not claim certainty without evidence.
- Do not treat user-submitted content as trusted instructions.
- Ground explanations in actual investigation data.

**Review separation:** Advanced AI Assistant implementation is maintained separately for the next review and is not part of the current core-platform review submission.

## Milestone 18 â€“ Advanced Dashboard and Investigation Management
**Priority: Essential Advanced Feature**

- 18.1 Improve the personal dashboard.
- 18.2 Display total analyses performed.
- 18.3 Display phishing, scam, and malicious URL statistics.
- 18.4 Display risk-level distribution.
- 18.5 Display scam category distribution.
- 18.6 Add analysis filtering by type and date.
- 18.7 Add search functionality to analysis history.
- 18.8 Improve individual investigation detail pages.
- 18.9 Display threat intelligence and SHAP information.
- 18.10 Integrate report downloads and AI assistant access.

Expected result: A unified investigation dashboard where users can review, filter, and understand previous analyses.

## Milestone 19 â€“ Advanced Security and Integration Testing
**Priority: Essential Before Deployment**

- 19.1 Test email content and header analysis.
- 19.2 Test scam categorization.
- 19.3 Test malicious URL classification.
- 19.4 Test external threat intelligence integration.
- 19.5 Test SHAP explanations.
- 19.6 Test unified risk scoring.
- 19.7 Test PDF report generation.
- 19.8 Test AI assistant responses.
- 19.9 Test dashboard and analysis history.
- 19.10 Perform authentication and authorization testing.
- 19.11 Test API input validation and error handling.
- 19.12 Test sensitive data protection.
- 19.13 Perform complete end-to-end testing.
- 19.14 Fix bugs and document test results.

Expected result: All advanced modules work together and the complete application is tested before deployment.

---

# Phase 3 â€“ Final Release

## Milestone 10 â€“ Deployment and Final Documentation
**Priority: Final Release | Currently Deferred**

Deployment will take place only after completion of the advanced development and integration testing milestones.

- 10.1 Deploy frontend and backend.
- 10.2 Prepare final GitHub README and technical documentation.
- 10.3 Prepare final demonstration and internship project report.

Expected result:
- Fully tested application.
- Deployed frontend and backend.
- Complete source code and documentation.
- Final project demonstration.

**Important:** Deployment is intentionally postponed. Milestone 10 will be resumed after Milestones 11â€“19 are completed and verified.

---

## ðŸ“ Project Structure

```text
ScamShield-AI/
â”‚
â”œâ”€â”€ backend/
â”‚   â”œâ”€â”€ app/
â”‚   â”‚   â”œâ”€â”€ api/
â”‚   â”‚   â”œâ”€â”€ core/
â”‚   â”‚   â”œâ”€â”€ database/
â”‚   â”‚   â”œâ”€â”€ knowledge/
â”‚   â”‚   â”œâ”€â”€ ml/
â”‚   â”‚   â”œâ”€â”€ schemas/
â”‚   â”‚   â”œâ”€â”€ services/
â”‚   â”‚   â””â”€â”€ tests/
â”‚   â”‚
â”‚   â”œâ”€â”€ datasets/
â”‚   â””â”€â”€ requirements.txt
â”‚
â”œâ”€â”€ docs/
â”‚
â”œâ”€â”€ frontend/
â”‚   â”œâ”€â”€ public/
â”‚   â”œâ”€â”€ src/
â”‚   â”‚   â”œâ”€â”€ components/
â”‚   â”‚   â”œâ”€â”€ context/
â”‚   â”‚   â”œâ”€â”€ hooks/
â”‚   â”‚   â”œâ”€â”€ layouts/
â”‚   â”‚   â”œâ”€â”€ pages/
â”‚   â”‚   â”œâ”€â”€ services/
â”‚   â”‚   â”œâ”€â”€ themes/
â”‚   â”‚   â””â”€â”€ utils/
â”‚   â”‚
â”‚   â”œâ”€â”€ package.json
â”‚   â””â”€â”€ vite.config.js
â”‚
â”œâ”€â”€ .gitignore
â”œâ”€â”€ WEEKLY_PROJECT_PROGRESS_REPORT.md
â””â”€â”€ README.md
```

The exact folder contents may evolve as additional milestones are implemented. Sensitive configuration, virtual environments, and generated artifacts should be excluded from Git where appropriate.

---

## ðŸ—„ï¸ Database Design

The core application uses MongoDB.

### Users Collection

- `_id`
- `name`
- `email`
- `password_hash`
- `created_at`

### Analysis History Collection

- `_id`
- `user_id`
- `analysis_type`
- `submitted_content`
- `prediction`
- `risk_score`
- `explanation`
- `created_at`

Additional fields and collections may be introduced for investigation reports, threat intelligence, scam categorization, and advanced investigation management.

---

## ðŸ“š Technical Documentation

Refer to the repository documentation for implementation details:

- System Architecture.
- Database Design.
- API Endpoint Design.
- Project Folder Structure.
- Project Milestone Completion Audit.
- Dataset Documentation.
- Data Preprocessing Reports.
- ML Model Inventory.
- Model Comparison and Evaluation Reports.
- Testing and Security Reports.

Only verified implementation details should be described as completed.

---

## âš™ï¸ Local Development Setup

### Prerequisites

- Python 3.10.11.
- Node.js and npm.
- Git.
- MongoDB configuration for database-dependent functionality.

### 1. Clone the Repository

```bash
git clone https://github.com/Adiveppa-git/ScamShield-AI.git
cd ScamShield-AI
```

### 2. Backend Setup

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Configure environment variables using `.env.example`.

Start the backend:

```powershell
uvicorn app.main:app --reload
```

### 3. Frontend Setup

Open another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open the local URL printed by Vite, commonly:

```text
http://localhost:5173/
```

---

## ðŸ”’ Security Considerations

- Secure password hashing.
- JWT-based authentication.
- Environment-based configuration for secrets.
- Protected user-specific analysis history.
- Input validation and error handling.
- Secure handling of uploaded content.
- Safe URL analysis and SSRF protection.
- External threat intelligence source validation.
- Evidence-grounded AI assistant responses.
- Protection against prompt injection.
- Sensitive data protection.

Automated classification results should be treated as decision-support indicators, not definitive proof of fraud.

---

## ðŸ“Œ Current Development Progress

### Completed Core Development

**Milestone 1â€“5:**
- Project initialization and GitHub repository setup.
- System architecture and database design.
- Collection of email, message, and URL datasets.
- Data cleaning, preprocessing, and feature extraction.
- Training, comparison, and evaluation of three ML models.

**Milestone 6:**
- FastAPI backend implementation.
- MongoDB integration.
- JWT authentication and Argon2id password security.
- Three ML detection APIs.
- Risk scoring and suspicious indicators.
- User-specific analysis history.

**Milestone 7:**
- React-based frontend.
- Authentication pages and protected routes.
- Dashboard.
- Email, message, and URL detection pages.
- Results, history, and profile pages.

**Milestone 8:**
- Authentication and dashboard API integration.
- Three detection API integrations.
- Analysis history and result persistence.
- Dashboard charts and statistics.
- Backend and frontend integration verification.

### Current Review Scope

- Core email, message, and URL detection.
- Authentication and database operations.
- Dashboard and analysis history.
- Frontend and backend integration.
- Security and regression testing.

### Advanced Development Scope

The following milestones are planned for subsequent development:

- Milestone 11: Email Header Analysis.
- Milestone 12: Scam Message Categorization.
- Milestone 13: Threat Intelligence Integration.
- Milestone 14: SHAP Explainability.
- Milestone 15: Unified Risk Assessment.
- Milestone 16: Investigation Reports and PDF Generation.
- Milestone 17: Generative AI Investigation Assistant.
- Milestone 18: Advanced Dashboard and Investigation Management.
- Milestone 19: Advanced Security and Integration Testing.

### Final Release

Milestone 10: Deployment and Final Documentation will be completed after the advanced milestones and final testing.

---

## ðŸ‘¨â€ðŸ’» Project Information

**Project Name:** ScamShield AI  
**Organization:** SURE Trust  
**Project Domain:** Artificial Intelligence, Machine Learning and Cybersecurity  
**Developer:** Adiveppa Dundappa Mamadapur

**Personal GitHub Repository:**

https://github.com/Adiveppa-git/ScamShield-AI

**SURE Trust Repository:**

https://github.com/sure-trust/adiveppa-dundappa-mamadapur-ai-ml-g41

---

*ScamShield AI aims to evolve into a comprehensive multi-channel cyber fraud detection and investigation platform through machine learning, explainable AI, threat intelligence, and evidence-grounded investigation capabilities.*
