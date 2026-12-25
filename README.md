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
├── backend/
│   ├── venv/
│   └── requirements.txt
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── assets/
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

The backend and frontend directories will be expanded as development progresses.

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
| 1 | Project Initialization | Completed |
| 2 | System Architecture and Database Design | Pending |
| 3 | Dataset Collection | Pending |
| 4 | Data Cleaning and Preprocessing | Pending |
| 5 | ML Model Training and Evaluation | Pending |
| 6 | Backend Development | Pending |
| 7 | Frontend Development | Pending |
| 8 | Frontend-Backend Integration | Pending |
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
- Created the ScamShield-AI project repository.
- Established frontend and backend directories.
- Configured Python 3.10.11 virtual environment.
- Installed backend dependencies.
- Initialized React using Vite.
- Installed and configured Tailwind CSS v4.
- Verified the frontend and Tailwind CSS in the browser.
- Configured Git and root-level `.gitignore`.
- Created the initial Git commit.
- Pushed the initial project setup to GitHub.

**Currently Planned:**
- Finalize system architecture.
- Design MongoDB collections.
- Define API endpoints.
- Finalize the complete backend folder structure.
- Begin dataset collection and machine learning development.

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
