from pathlib import Path
import pandas as pd

BASE = Path("datasets/raw")

print("=" * 65)
print("SCAMSHIELD AI - DATASET VERIFICATION")
print("=" * 65)

# 1. EMAIL DATASET
email_path = BASE / "email" / "CEAS_08.csv"
email = pd.read_csv(email_path)

print("\n1. EMAIL DATASET - CEAS_08")
print("Shape:", email.shape)
print("Labels:")
print(email["label"].value_counts().sort_index())
print("Missing values:", email.isnull().sum().sum())
print("Duplicate rows:", email.duplicated().sum())
print("Label mapping: 0 = Legitimate, 1 = Phishing")

email_checks = (
    email.shape == (39154, 7)
    and email["label"].value_counts().to_dict() == {1: 21842, 0: 17312}
    and email["receiver"].isnull().sum() == 462
    and email["subject"].isnull().sum() == 28
    and email.duplicated().sum() == 0
)

print("Verification:", "PASS" if email_checks else "CHECK")

# 2. SMS DATASET
sms_path = BASE / "message" / "extracted" / "SMSSpamCollection"
sms = pd.read_csv(
    sms_path,
    sep="\t",
    header=None,
    names=["label", "message"]
)

print("\n2. SMS DATASET - SMS Spam Collection")
print("Shape:", sms.shape)
print("Labels:")
print(sms["label"].value_counts())
print("Missing values:", sms.isnull().sum().sum())
print("Duplicate rows:", sms.duplicated().sum())
print("Label mapping: ham = Legitimate, spam = Spam")

sms_checks = (
    sms.shape == (5572, 2)
    and sms["label"].value_counts().to_dict() == {"ham": 4825, "spam": 747}
    and sms.isnull().sum().sum() == 0
    and sms.duplicated().sum() == 403
)

print("Verification:", "PASS" if sms_checks else "CHECK")

# 3. URL DATASET
url_path = BASE / "url" / "extracted" / "PhiUSIIL_Phishing_URL_Dataset.csv"
url = pd.read_csv(url_path)

print("\n3. URL DATASET - PhiUSIIL")
print("Shape:", url.shape)
print("Labels:")
print(url["label"].value_counts().sort_index())
print("Missing values:", url.isnull().sum().sum())
print("Duplicate rows:", url.duplicated().sum())
print("Label mapping: 0 = Phishing, 1 = Legitimate")

url_checks = (
    url.shape == (235795, 56)
    and url["label"].value_counts().to_dict() == {0: 100945, 1: 134850}
    and url.isnull().sum().sum() == 0
    and url.duplicated().sum() == 0
)

print("Verification:", "PASS" if url_checks else "CHECK")

# FINAL RESULT
print("\n" + "=" * 65)
print("FINAL VERIFICATION SUMMARY")
print("=" * 65)

print("Email dataset:", "PASS" if email_checks else "CHECK")
print("SMS dataset:", "PASS" if sms_checks else "CHECK")
print("URL dataset:", "PASS" if url_checks else "CHECK")

if email_checks and sms_checks and url_checks:
    print("\nALL THREE DATASETS MATCH THE PREVIOUSLY VERIFIED RESULTS.")
else:
    print("\nREVIEW THE DATASET RESULTS MARKED CHECK.")

print("\nOriginal datasets were read only. No files were modified.")
