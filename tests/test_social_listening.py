"""Sosyal medya erken uyarı servisi birim testleri."""

import unittest
from src.social_listening_service import SocialListeningService


class TestSocialListening(unittest.TestCase):
    def test_social_listening_init(self):
        service = SocialListeningService()
        alerts = service.get_active_alerts()
        # Canlı sistem sahte alarmlar olmadan temiz başlar
        self.assertEqual(len(alerts), 0)

        # Simülasyon veya canlı analiz eklendiğinde alanların eksiksiz olduğunu doğrula
        alert = service.trigger_simulation(scenario_index=0)
        self.assertIn("threat_level", alert.to_dict())
        self.assertIn("similarity_score", alert.to_dict())
        self.assertIn("diagnostic_summary", alert.to_dict())
        self.assertIn(alert.threat_level, ["KRİTİK", "YÜKSEK", "ORTA"])

    def test_social_listening_simulation(self):
        service = SocialListeningService()
        initial_count = len(service.get_active_alerts())
        new_alert = service.trigger_simulation(scenario_index=0)
        self.assertIsNotNone(new_alert)
        self.assertEqual(new_alert.threat_level, "KRİTİK")
        self.assertTrue("deprem" in new_alert.post_text.lower() or "baraj" in new_alert.post_text.lower())
        alerts = service.get_active_alerts()
        self.assertEqual(len(alerts), initial_count + 1)


if __name__ == "__main__":
    unittest.main()
