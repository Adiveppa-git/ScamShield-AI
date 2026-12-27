"""Regression tests for Phase A WhatsApp task-scam & indicator improvements.

Does NOT modify or retrain the finalized Milestone 5 `message_scam_model.joblib`.
Verifies:
    1. Exact WhatsApp creator/task scam keeps ML prediction separate (`legitimate`,
       unchanged model) while elevating risk scoring from 28 (Low) to Medium with
       5 distinct, non-duplicated indicators and cautious recommendation text.
    2. Legitimate brand collaboration & work messages stay Low risk without false
       positives.
    3. Classic SMS prize scam remains High risk.
    4. Bank-details + personal-information (Aadhaar/PAN/address/IFSC) requests are
       caught without double-counting and never claim "no strong indicators".
    5. Risk-score boundaries (0, 29, 30, 69, 70, 100) and duplicate indicator
       deduplication.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.message_detection.normalize import normalize_message_text
from app.services.detection_service import detect_message
from app.services.model_loader import load_all_models
from app.services.risk_scoring_service import calculate_risk_assessment, map_risk_level

TASK_SCAM_MESSAGE = (
    "Hello Creator! We are from Global Media Promotions. We reviewed your profile "
    "and want you to join our paid promotional campaign. Earn ₹5,000 daily by liking "
    "posts and sharing product links. Send your full name, phone number, and bank "
    "details to activate your account. Hurry, offer expires today!"
)


class WhatsAppTaskScamRegressionTests(unittest.TestCase):
    """Validates Phase A indicator coverage, risk calibration, and controls."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.models = load_all_models(BACKEND_DIR)

    def test_whatsapp_task_scam_elevated_to_medium_without_altering_ml_prediction(self):
        result = detect_message(TASK_SCAM_MESSAGE, self.models, channel="WhatsApp")
        self.assertEqual(result.detection_type, "message")
        self.assertEqual(result.channel, "WhatsApp")

        # ML prediction stays honestly separated from rule-based risk scoring
        self.assertEqual(result.prediction, "legitimate")
        self.assertGreater(result.probabilities["scam"], 0.45)
        self.assertLess(result.probabilities["scam"], 0.50)

        # Elevated from 28 (Low) into Medium (50–59) via 5 orthogonal indicators
        self.assertEqual(result.risk_level, "Medium")
        self.assertGreaterEqual(result.risk_score, 50)
        self.assertLessEqual(result.risk_score, 59)

        # Exact 5 distinct indicators — NO double-counting of "bank details" with payment rule
        self.assertEqual(len(result.suspicious_indicators), 5)
        self.assertEqual(len(result.suspicious_indicators), len(set(result.suspicious_indicators)))
        joined = " | ".join(result.suspicious_indicators).lower()
        self.assertIn("urgent", joined)
        self.assertIn("bank or financial account details", joined)
        self.assertIn("personal identity information", joined)
        self.assertIn("daily/weekly earnings", joined)
        self.assertIn("task-based promotional", joined)
        self.assertNotIn("gift-card, or refund", joined)

        # Recommendation must never falsely say "no strong scam indicators"
        self.assertNotIn("no strong scam indicators", result.recommended_action.lower())
        self.assertIn("cautiously", result.recommended_action.lower())

    def test_root_cause_oov_and_alpha_smoothing_penalties_preserved(self):
        norm = normalize_message_text(TASK_SCAM_MESSAGE)
        vec = self.models.message_vectorizer
        mnb = self.models.message_model
        vocab = vec.vocabulary_
        tokens = vec.build_analyzer()(norm)

        oov_tokens = [tok for tok in tokens if tok not in vocab]
        self.assertGreater(len(oov_tokens), len(tokens) * 0.5)
        for modern_token in ("creator", "campaign", "liking", "posts", "promotional", "promotions"):
            self.assertNotIn(modern_token, vocab)
        for ham_biased_token in ("earn", "full", "sharing", "bank"):
            idx = vocab[ham_biased_token]
            self.assertLess(
                float(mnb.feature_log_prob_[1, idx]),
                float(mnb.feature_log_prob_[0, idx]),
            )
        self.assertNotIn("₹", vocab)

    def test_legitimate_brand_collaboration_messages_stay_low_risk(self):
        collab_samples = [
            (
                "Hi, thanks for applying to collaborate with our studio. "
                "Let us schedule a quick call next Tuesday to discuss the brief."
            ),
            (
                "Hello! We loved your recent design post and would love to discuss a "
                "sponsored collaboration and compensation budget for next month."
            ),
            (
                "Thanks for joining the promotional webinar yesterday! Slides and recording "
                "are available in the shared drive."
            ),
        ]
        for text in collab_samples:
            result = detect_message(text, self.models, channel="WhatsApp")
            self.assertEqual(result.prediction, "legitimate")
            self.assertEqual(result.risk_level, "Low")
            self.assertLessEqual(result.risk_score, 15)
            self.assertEqual(result.suspicious_indicators, [])

    def test_normal_work_messages_stay_low_risk(self):
        work_samples = [
            "Hey, are we still meeting for coffee at 5pm today?",
            "Reminder: please review the shared presentation slides before tomorrow morning standup.",
            "FYI my phone number changed after upgrading my office SIM.",
            "Urgent reminder: the sprint demo starts in 15 minutes in Room B.",
        ]
        for text in work_samples:
            result = detect_message(text, self.models, channel="WhatsApp")
            self.assertEqual(result.prediction, "legitimate")
            self.assertEqual(result.risk_level, "Low")
            self.assertLessEqual(result.risk_score, 15)

    def test_classic_sms_prize_scam_control_remains_high_risk(self):
        result = detect_message(
            "FREE PRIZE!! CONGRATS, you won £1000 cash voucher. Reply CLAIM now or call 08001234567!",
            self.models,
            channel="SMS",
        )
        self.assertEqual(result.prediction, "scam")
        self.assertEqual(result.risk_level, "High")
        self.assertGreaterEqual(result.risk_score, 70)
        self.assertGreaterEqual(len(result.suspicious_indicators), 1)

    def test_bank_details_and_pii_requests_trigger_medium_risk(self):
        samples = [
            "Please share your bank details, Aadhaar number, and PAN card to verify your account.",
            "Send your full name, phone number, home address, and IFSC code with account number immediately.",
        ]
        for text in samples:
            result = detect_message(text, self.models, channel="WhatsApp")
            joined = " | ".join(result.suspicious_indicators).lower()
            self.assertIn("bank or financial account details", joined)
            self.assertIn("personal identity information", joined)
            self.assertGreaterEqual(result.risk_score, 30)
            self.assertIn(result.risk_level, ("Medium", "High"))
            self.assertNotIn("no strong scam indicators", result.recommended_action.lower())

    def test_deduplication_uncertain_low_copy_and_boundaries(self):
        single = calculate_risk_assessment(
            detection_type="message",
            prediction="legitimate",
            model_confidence=0.90,
            suspicious_indicators=["Requests bank or financial account details."],
        )
        duplicated = calculate_risk_assessment(
            detection_type="message",
            prediction="legitimate",
            model_confidence=0.90,
            suspicious_indicators=[
                "Requests bank or financial account details.",
                "Requests bank or financial account details.",
            ],
        )
        self.assertEqual(single.risk_score, duplicated.risk_score)
        self.assertEqual(len(duplicated.reasons), 2)  # ML reason + 1 deduplicated indicator

        # Uncertain Low-risk prediction never claims "no strong scam indicators"
        uncertain = calculate_risk_assessment(
            detection_type="message",
            prediction="legitimate",
            model_confidence=0.60,
            suspicious_indicators=[],
        )
        self.assertEqual(uncertain.risk_level, "Low")
        self.assertNotIn("no strong scam indicators", uncertain.recommended_action.lower())

        # Exact risk level boundaries
        self.assertEqual(map_risk_level(0), "Low")
        self.assertEqual(map_risk_level(29), "Low")
        self.assertEqual(map_risk_level(30), "Medium")
        self.assertEqual(map_risk_level(69), "Medium")
        self.assertEqual(map_risk_level(70), "High")
        self.assertEqual(map_risk_level(100), "High")


if __name__ == "__main__":
    unittest.main()
