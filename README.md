ScamShield AI
Multi-Channel Cyber Fraud Detection and Investigation Platform
ScamShield AI is an AI/ML-powered platform designed to identify potential cyber fraud across emails, text messages, and URLs. It combines machine-learning classification, natural language processing, suspicious-indicator analysis, risk assessment, and investigation workflows.

Project Type: AI & ML Internship Project - SURE Trust
Project Domain: Artificial Intelligence, Machine Learning, and Cybersecurity
Development Approach: Milestone-based development
Repository: Personal and SURE Trust repositories share this README.
Project status: This document separates the existing core platform from planned advanced work. A feature must not be described as completed until its implementation and tests have been verified. Milestone 20 is the final deployment and documentation milestone.

Project Objectives
- Detect phishing emails, scam messages, and potentially malicious URLs.
- Identify suspicious indicators and explain detection results.
- Provide risk assessments to support user decisions.
- Maintain user-specific analysis history.
- Build a retrieval-augmented generation (RAG) foundation for evidence-grounded cyber-fraud assistance.
- Extend detection with email authentication analysis and external threat intelligence.
- Add explainable AI, investigation reports, and advanced dashboards.
- Test the complete system before final deployment.
Core Platform Modules
The core platform is organized around three detection workflows:
1. Email Phishing Detection
- Analyse submitted email content.
- Identify phishing-related language and suspicious patterns.
- Classify email content using a trained machine-learning model.
- Present the prediction and available supporting indicators.
2. Scam Message Detection
- Analyse submitted message content.
- Support messages originating from channels such as SMS, WhatsApp, Instagram, and Facebook.
- Identify suspicious language and scam-related patterns.
- Present the classification and supporting indicators.
3. Malicious URL Detection
- Analyse submitted URLs using extracted URL characteristics.
- Identify suspicious URL patterns.
- Classify potentially malicious and legitimate URLs.
- Present the prediction and available indicators.
4. Risk Assessment and Results
- Display classification results.
- Present risk scores and risk levels where implemented.
- Show suspicious indicators and explanations.
- Provide cautious safety recommendations.
5. User and Investigation Management
- User registration and login.
- JWT-based authentication where configured.
- Protected application routes.
- User-specific analysis history.
- Dashboard, results, and profile workflows.
Technology Stack
Component	Technology
Frontend	React.js
Styling	Tailwind CSS
Build Tool	Vite
Backend	Python, FastAPI
Database	MongoDB
Machine Learning	Scikit-learn
NLP	TF-IDF and text preprocessing
Classification	Logistic Regression, Naive Bayes, Random Forest
Authentication	JWT
Password Security	Argon2
Data Processing	Pandas, NumPy
Model Persistence	Joblib
Version Control	Git and GitHub
Additional libraries and services may be introduced as advanced milestones are implemented.
Machine Learning Approach
ScamShield AI has three detection workflows:
Email Classification
- Dataset inspection and cleaning.
- Text preprocessing.
- TF-IDF feature extraction.
- Model training and comparison.
- Phishing classification and evaluation.
Message Classification
- Dataset inspection and cleaning.
- Text normalization.
- TF-IDF feature extraction.
- Scam classification and evaluation.
URL Classification
- URL parsing and feature extraction.
- Numerical feature preparation.
- Model training and comparison.
- Malicious URL classification and evaluation.
Evaluation Metrics
- Accuracy
- Precision
- Recall
- F1-score
- Confusion matrix
Previously Reported Model Results
Detection Module	Selected Algorithm	Test F1-score
Email Phishing Detection	Logistic Regression	99.80%
Scam Message Detection	Multinomial Naive Bayes	91.89%
Malicious URL Detection	Random Forest	99.40%
These are previously reported results for the evaluated datasets. They do not guarantee equivalent performance on new or real-world inputs. Refer to the model evaluation reports for methodology, limitations, and supporting evidence.
High-Level System Architecture
                         USER
                           |
                           v
                    REACT FRONTEND
                           |
             +-------------+-------------+
             |             |             |
             v             v             v
           EMAIL        MESSAGE         URL
         DETECTION     DETECTION     DETECTION
             |             |             |
             +-------------+-------------+
                           |
                           v
                    FASTAPI BACKEND
                           |
             +-------------+-------------+
             |             |             |
             v             v             v
         ML MODELS     RISK LOGIC     MONGODB
             |             |             |
             +-------------+-------------+
                           |
                           v
                   ANALYSIS RESULTS
                           |
                           v
                    USER DASHBOARD
The architecture will be extended through the advanced milestones below.
Complete Project Development Roadmap
The project is organized into 20 milestones. Milestones 1-9 cover the core platform. Milestones 10-19 cover RAG and advanced AI/ML capabilities. Milestone 20 is reserved for final deployment and documentation.
Phase 1 - Core Platform Development
Milestone 1 - Project Initialization
Status: Completed (5/5, subject to repository evidence)
- 1.1 Create the main project folder.
- 1.2 Create frontend and backend folders.
- 1.3 Set up the Python virtual environment.
- 1.4 Install Python and React dependencies.
- 1.5 Initialize Git and the GitHub repository.
Milestone 2 - System Architecture and Database Design
Status: Completed (4/4, subject to repository evidence)
- 2.1 Finalize the system architecture.
- 2.2 Design MongoDB collections.
- 2.3 Design API endpoint structure.
- 2.4 Finalize project folder structure and module responsibilities.
Milestone 3 - Dataset Collection
Status: Completed (4/4, subject to repository evidence)
- 3.1 Collect the email phishing dataset.
- 3.2 Collect the SMS and scam message dataset.
- 3.3 Collect the malicious and legitimate URL dataset.
- 3.4 Inspect datasets, labels, columns, and data quality.
Milestone 4 - Data Cleaning and Preprocessing
Status: Completed (6/6, subject to repository evidence)
- 4.1 Clean the email dataset.
- 4.2 Clean the message dataset.
- 4.3 Clean the URL dataset.
- 4.4 Remove duplicates, missing values, and invalid records.
- 4.5 Normalize text and prepare URL features.
- 4.6 Encode labels, split datasets, and save processed data.
Milestone 5 - Machine Learning Model Development
Status: Completed (6/6, subject to repository evidence)
- 5.1 Build the email phishing detection model.
- 5.2 Build the scam message detection model.
- 5.3 Build the malicious URL detection model.
- 5.4 Train and compare suitable ML algorithms.
- 5.5 Evaluate models using classification metrics.
- 5.6 Save trained models and preprocessing components.
Milestone 6 - Backend Development
Status: Implemented; verify against the current repository
- 6.1 Create the FastAPI backend application.
- 6.2 Connect MongoDB.
- 6.3 Implement user registration and login.
- 6.4 Develop email, message, and URL detection APIs.
- 6.5 Implement risk scoring, explanations, and analysis-history APIs.
Milestone 7 - Frontend Development
Status: Implemented; verify against the current repository
- 7.1 Set up React and Tailwind CSS.
- 7.2 Develop registration and login pages.
- 7.3 Develop the personal dashboard.
- 7.4 Develop the three detection-module pages.
- 7.5 Develop results, history, and profile pages.
Milestone 8 - Frontend and Backend Integration
Status: Implemented; verify against the current repository
- 8.1 Connect authentication and dashboard APIs.
- 8.2 Connect the three detection APIs to React.
- 8.3 Integrate analysis results, history, and charts.
Milestone 9 - Core Testing and Security
Status: Testing and verification
- 9.1 Test all three ML detection modules.
- 9.2 Test authentication and database operations.
- 9.3 Test frontend, backend, and complete user workflows.
- 9.4 Fix bugs and perform core security checks.
Expected outcome: A stable and verified core application before advanced development.
Phase 2 - RAG and Advanced AI/ML Development
Milestone 10 - Retrieval-Augmented Generation (RAG) Implementation
Priority: Foundation for the AI investigation assistant
- 10.1 Define the RAG architecture and supported use cases.
- 10.2 Identify trusted cybersecurity knowledge sources and documents.
- 10.3 Prepare, clean, and validate knowledge-base documents.
- 10.4 Implement document ingestion and text extraction.
- 10.5 Implement document chunking and metadata management.
- 10.6 Generate embeddings using a selected embedding model.
- 10.7 Set up and configure a vector store.
- 10.8 Implement semantic similarity search and retrieval.
- 10.9 Build context assembly for retrieved evidence.
- 10.10 Connect retrieval results to an LLM interface.
- 10.11 Generate responses grounded in retrieved knowledge.
- 10.12 Include source references or document attribution where available.
- 10.13 Evaluate retrieval relevance and answer grounding.
- 10.14 Test unsupported questions, prompt injection, and unsafe content.
- 10.15 Document the RAG pipeline, configuration, and evaluation results.
Expected outcome: A tested RAG foundation that can retrieve relevant cybersecurity knowledge and provide context to a language model. This milestone establishes the retrieval layer; the complete user-facing investigation assistant is covered in Milestone 17.
Milestone 11 - Advanced Email Header Analysis
Priority: Essential advanced feature
- 11.1 Implement email-header input and upload support.
- 11.2 Extract From, Reply-To, and Return-Path fields.
- 11.3 Analyse Received and Message-ID headers.
- 11.4 Identify sender and reply-address mismatches.
- 11.5 Implement SPF authentication-result analysis.
- 11.6 Implement DKIM authentication-result analysis.
- 11.7 Implement DMARC authentication-result analysis.
- 11.8 Generate suspicious email-header indicators.
- 11.9 Integrate header analysis with email phishing detection.
Expected outcome: Analyse email content and available header information to provide more detailed phishing indicators.

A missing authentication result or a failed check alone does not prove that an email is phishing.
Milestone 12 - Advanced Scam Message Categorization
Priority: Essential advanced feature
- 12.1 Identify suitable scam-category datasets.
- 12.2 Prepare and clean category-labelled messages.
- 12.3 Define scam categories.
- 12.4 Develop a scam-category classification model.
- 12.5 Train and compare suitable ML algorithms.
- 12.6 Evaluate multi-class classification performance.
- 12.7 Integrate category prediction with message detection.
- 12.8 Display the predicted scam category in analysis results.
Proposed Scam Categories
1. OTP and verification fraud.
2. Payment and UPI fraud.
3. Lottery and prize scams.
4. Job and recruitment scams.
5. Banking and financial scams.
6. Impersonation scams.
7. Account suspension scams.
Expected outcome: Predict a likely scam category instead of providing only a Scam or Legitimate classification.
Milestone 13 - Threat Intelligence Integration
Priority: Essential advanced feature
- 13.1 Research suitable external threat-intelligence services.
- 13.2 Register for required API access.
- 13.3 Implement external URL-reputation lookup.
- 13.4 Retrieve domain and IP reputation information where supported.
- 13.5 Handle API responses, errors, and rate limits.
- 13.6 Store threat-intelligence lookup results.
- 13.7 Display reputation findings in analysis results.
- 13.8 Integrate threat intelligence with URL risk assessment.
- 13.9 Record lookup source and timestamp.
Possible Services
- VirusTotal.
- Google Safe Browsing.
- Other suitable domain-reputation services.
Expected outcome: Combine internal ML classification with external threat-intelligence findings.

Security requirements:
- Never automatically open suspicious URLs.
- Do not treat unknown URLs as confirmed malicious.
- Distinguish ML predictions from external reputation findings.
- Protect URL lookup services against SSRF and unsafe requests.
- Protect API keys and respect provider terms and rate limits.
Milestone 14 - Explainable AI Using SHAP
Priority: Essential advanced feature
- 14.1 Study SHAP explainability.
- 14.2 Identify compatible explainers for trained models.
- 14.3 Integrate SHAP with email classification.
- 14.4 Integrate SHAP with message classification.
- 14.5 Integrate suitable explanations with URL classification.
- 14.6 Identify important features influencing predictions.
- 14.7 Generate feature-contribution explanations.
- 14.8 Display explanations in the frontend.
- 14.9 Validate explanations against actual model inputs and outputs.
Expected outcome: Help users understand which features influenced an AI/ML prediction.

SHAP explains model behaviour; it does not independently establish fraud.
Milestone 15 - Unified Risk Assessment Engine
Priority: Essential advanced feature
- 15.1 Design a common risk-assessment methodology.
- 15.2 Define risk indicators for email analysis.
- 15.3 Define risk indicators for message analysis.
- 15.4 Define risk indicators for URL analysis.
- 15.5 Integrate ML classification results.
- 15.6 Integrate email-header and threat-intelligence findings.
- 15.7 Implement risk-score calculation.
- 15.8 Define Low, Medium, and High risk levels.
- 15.9 Generate unified evidence summaries.
- 15.10 Test risk scoring with different input scenarios.
Proposed Risk Levels
Risk Score	Risk Level
0-29	Low
30-69	Medium
70-100	High
These score bands must be validated and adjusted using model calibration and test results before being treated as final thresholds.

Expected outcome: Each analysis module produces a consistent risk assessment with individual evidence contributions.
Milestone 16 - Investigation Reports and PDF Generation
Priority: Essential advanced feature
- 16.1 Design the investigation-report structure.
- 16.2 Include submitted content and analysis type.
- 16.3 Include classification results.
- 16.4 Include risk score and risk level.
- 16.5 Include suspicious indicators.
- 16.6 Include SHAP explanations where available.
- 16.7 Include threat-intelligence findings where available.
- 16.8 Generate downloadable PDF reports.
- 16.9 Add report-download functionality.
- 16.10 Test PDF generation and report accuracy.
Expected outcome: Users can download structured investigation reports containing actual analysis results and supporting evidence.
Milestone 17 - Generative AI Investigation Assistant
Priority: Advanced feature; builds on Milestone 10
- 17.1 Define the assistant's scope and supported user workflows.
- 17.2 Select and configure a suitable LLM provider.
- 17.3 Design the assistant service and conversation architecture.
- 17.4 Connect the assistant to actual ScamShield AI analysis results.
- 17.5 Integrate the RAG retrieval pipeline from Milestone 10.
- 17.6 Implement evidence-grounded explanations.
- 17.7 Allow users to ask questions about their analysis results.
- 17.8 Generate investigation summaries.
- 17.9 Provide safe recommendations based on available findings.
- 17.10 Integrate the assistant into the dashboard.
- 17.11 Test hallucinations, unsupported claims, and prompt injection.
- 17.12 Evaluate response quality, retrieval quality, and safety.
Example Assistant Questions
- Why was this email classified as phishing?
- Which indicators made this message suspicious?
- Why did this URL receive a high risk score?
- What does the SPF failure mean?
- Summarize this investigation.
- What precautions should I take?
Expected outcome: An AI assistant that explains actual ScamShield AI findings and uses relevant cybersecurity knowledge retrieved through RAG.

Review separation: The advanced assistant implementation is kept separate from the current core-platform review submission and is intended for a subsequent review.

Security requirements:
- Do not invent threat-intelligence findings.
- Do not claim certainty without evidence.
- Do not treat user-submitted content as trusted instructions.
- Ground investigation explanations in actual analysis data and retrieved sources.
- Protect conversation data and user-specific investigation records.
Milestone 18 - Advanced Dashboard and Investigation Management
Priority: Essential advanced feature
- 18.1 Improve the personal dashboard.
- 18.2 Display total analyses performed.
- 18.3 Display phishing, scam, and malicious URL statistics.
- 18.4 Display risk-level distribution.
- 18.5 Display scam-category distribution.
- 18.6 Add analysis filtering by type and date.
- 18.7 Add search functionality to analysis history.
- 18.8 Improve individual investigation-detail pages.
- 18.9 Display threat-intelligence and SHAP information.
- 18.10 Integrate report downloads and AI-assistant access.
Expected outcome: A unified investigation dashboard where users can review, filter, and understand previous analyses.
Milestone 19 - Advanced Security and Integration Testing
Priority: Required before final deployment
- 19.1 Test email content and header analysis.
- 19.2 Test scam categorization.
- 19.3 Test malicious URL classification.
- 19.4 Test external threat-intelligence integration.
- 19.5 Test SHAP explanations.
- 19.6 Test unified risk scoring.
- 19.7 Test PDF report generation.
- 19.8 Test AI-assistant responses and RAG retrieval.
- 19.9 Test dashboard and analysis history.
- 19.10 Perform authentication and authorization testing.
- 19.11 Test API input validation and error handling.
- 19.12 Test sensitive-data protection.
- 19.13 Perform complete end-to-end testing.
- 19.14 Fix bugs and document test results.
Expected outcome: All advanced modules work together and the complete application is tested before deployment.
Phase 3 - Final Release
Milestone 20 - Deployment and Final Documentation
Priority: Final milestone | Deferred until Milestones 1-19 are verified

Deployment is intentionally reserved for the final stage. It will begin only after the advanced features, security checks, and integration tests have been completed and verified.
- 20.1 Finalize production configuration and environment variables.
- 20.2 Prepare the production database and access controls.
- 20.3 Deploy the backend.
- 20.4 Deploy the frontend.
- 20.5 Configure domains, HTTPS, CORS, and production security settings.
- 20.6 Verify production APIs and database connectivity.
- 20.7 Perform production smoke tests.
- 20.8 Finalize the GitHub README and technical documentation.
- 20.9 Prepare the final project demonstration.
- 20.10 Prepare the final internship/project report.
Expected outcome:
- Fully tested application.
- Deployed frontend and backend.
- Verified production configuration.
- Complete source code and documentation.
- Final project demonstration and report.
Project Structure
The following is a high-level reference structure. The actual repository may contain additional files as implementation progresses.
ScamShield-AI/
|
|-- backend/
|   |-- app/
|   |   |-- api/
|   |   |-- core/
|   |   |-- database/
|   |   |-- knowledge/
|   |   |-- ml/
|   |   |-- schemas/
|   |   |-- services/
|   |   |-- tests/
|   |
|   |-- datasets/
|   |-- requirements.txt
|
|-- docs/
|
|-- frontend/
|   |-- public/
|   |-- src/
|   |   |-- components/
|   |   |-- context/
|   |   |-- hooks/
|   |   |-- layouts/
|   |   |-- pages/
|   |   |-- services/
|   |   |-- themes/
|   |   |-- utils/
|   |
|   |-- package.json
|   |-- vite.config.js
|
|-- .gitignore
|-- WEEKLY_PROJECT_PROGRESS_REPORT.md
|-- README.md
The exact folder contents may evolve as milestones are implemented. Sensitive configuration, virtual environments, and generated artifacts should be excluded from Git where appropriate.
Database Design
The core application uses MongoDB.
Users Collection
Possible fields:
- _id
- name
- email
- password_hash
- created_at
Analysis History Collection
Possible fields:
- _id
- user_id
- analysis_type
- submitted_content
- prediction
- risk_score
- explanation
- created_at
Additional fields or collections may be introduced for RAG documents, investigation reports, threat-intelligence results, scam categorization, and advanced investigation management.
Technical Documentation
Refer to the repository documentation for implementation details:
- System architecture.
- Database design.
- API endpoint design.
- Project folder structure.
- Weekly project progress report.
- Dataset documentation.
- Data preprocessing reports.
- ML model inventory.
- Model comparison and evaluation reports.
- Testing and security reports.
Documentation must distinguish verified implementation from planned work.
Local Development Setup
Prerequisites
- Python 3.10.11, where required by the current backend environment.
- Node.js and npm.
- Git.
- MongoDB configuration for database-dependent functionality.
1. Clone the Personal Repository
git clone https://github.com/Adiveppa-git/ScamShield-AI.git
cd ScamShield-AI
2. Backend Setup
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Configure environment variables using the provided .env.example file. Do not commit real credentials or secret keys.

Start the backend using the command configured for the current application. For a standard FastAPI application:
uvicorn app.main:app --reload
3. Frontend Setup
  Open another terminal:
  cd frontend
  npm install
  npm run dev
  Open the local URL printed by Vite, commonly:
  http://localhost:5173/
Security Considerations
- Use secure password hashing.
- Protect authenticated routes and user-specific records.
- Store secrets in environment variables.
- Validate and sanitize user inputs.
- Handle uploaded content safely.
- Protect URL-analysis functionality against SSRF and unsafe requests.
- Validate external threat-intelligence responses.
- Protect API keys and respect provider rate limits.
- Ground RAG and assistant responses in available evidence.
- Protect against prompt injection and data leakage.
- Treat automated classifications as decision-support indicators, not definitive proof of fraud.
Development Progress and Review Scope
Core Platform
Milestones 1-8 cover project setup, architecture, dataset preparation, ML model development, backend, frontend, and integration.

Milestone 9 covers core testing and security verification. Its completion status should be updated only after the relevant tests and checks have been verified.
Advanced Development
The next development sequence is:
- Milestone 10: Retrieval-Augmented Generation (RAG) Implementation.
- Milestone 11: Advanced Email Header Analysis.
- Milestone 12: Advanced Scam Message Categorization.
- Milestone 13: Threat Intelligence Integration.
- Milestone 14: Explainable AI Using SHAP.
- Milestone 15: Unified Risk Assessment Engine.
- Milestone 16: Investigation Reports and PDF Generation.
- Milestone 17: Generative AI Investigation Assistant.
- Milestone 18: Advanced Dashboard and Investigation Management.
- Milestone 19: Advanced Security and Integration Testing.
Final Release
- Milestone 20: Deployment and Final Documentation.
Deployment will remain deferred until the preceding milestones have been completed and verified.
Project Information
Project Name: ScamShield AI
Organization: SURE Trust
Project Domain: Artificial Intelligence, Machine Learning, and Cybersecurity
Developer: Adiveppa Dundappa Mamadapur
GitHub Repositories
Personal Repository:
https://github.com/Adiveppa-git/ScamShield-AI

SURE Trust Repository:
https://github.com/sure-trust/adiveppa-dundappa-mamadapur-ai-ml-g41
ScamShield AI aims to evolve into a comprehensive multi-channel cyber-fraud detection and investigation platform through machine learning, retrieval-augmented generation, explainable AI, threat intelligence, and evidence-grounded investigation capabilities.