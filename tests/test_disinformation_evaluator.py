"""Yapay Zeka Destekli Konu Anlama ve Dezenformasyon Hakemi Testleri."""

import unittest
from src.disinformation_evaluator import (
    classify_topic,
    evaluate_claim_match,
    is_sports_or_entertainment_noise,
)
from src.social_listening_service import SocialListeningService


class TestDisinformationEvaluator(unittest.TestCase):
    def test_sports_match_result_noise_filtered(self):
        """Kullanıcının ilettiği Sporting - Galatasaray maç sonucu örneğinin elendiğini doğrular."""
        text = "Galatasaray Lizbon'da mağlup! Aslan, Şampiyonlar Ligi'ne kötü başladı... (ÖZET) Sporting - Galatasaray maç sonucu 3-1"
        is_noise, reason = is_sports_or_entertainment_noise(text)
        self.assertTrue(is_noise)
        self.assertIn("spor", reason.lower())

        # Hakem değerlendirmesi de geçersiz kılmalı
        archived_title = "Fenerbahçe’nin Galatasaray’dan Sonra Avrupa Ligi Gruplarından Namağlup Lider Çıkan 2. Takımımız Olduğu İddiası"
        res = evaluate_claim_match(text, archived_title, "", 0.84)
        self.assertFalse(res.is_valid_candidate)
        self.assertEqual(res.calibrated_score, 0.0)

    def test_unrelated_political_protocol_filtered(self):
        """Ahmet Baran Yazgan Anıtkabir haberinin İsmail Kahraman iddiasıyla eşleşmesini engeller."""
        text = "Kesin ihracı istenmişti: Ahmet Baran Yazgan Anıtkabir'de en ön sırada ortaya çıktı"
        archived_title = "TBMM eski başkanı İsmail Kahraman'ın şehirlerin kurtuluş günleriyle ilgili iddiaları"
        res = evaluate_claim_match(text, archived_title, "", 0.81)
        self.assertFalse(res.is_valid_candidate)
        self.assertIn("Özneler", res.filtered_reason)

    def test_genuine_crisis_disinformation_accepted(self):
        """Deprem barajı gibi gerçek bir kriz dezenformasyonunun başarıyla yakalandığını doğrular."""
        text = "Deprem bölgesindeki hidroelektrik barajının gövdesinde derin çatlaklar oluştuğu, suyun şehre doğru aktığı bildiriliyor! Çevre köyler acil tahliye edilsin!"
        archived_title = "Kahramanmaraş depreminde Atatürk Barajı'nın hasar gördüğü ve su sızdırdığı iddiası"
        archived_claim = "Deprem sonrası baraj duvarlarında çatlaklar meydana geldiği ve tahliye kararı verildiği öne sürüldü."
        res = evaluate_claim_match(text, archived_title, archived_claim, 0.88)
        self.assertTrue(res.is_valid_candidate)
        self.assertGreaterEqual(res.calibrated_score, 0.70)
        self.assertEqual(res.topic_category, "AFET_KRIZ")
        self.assertIn("🧠 AI", res.ai_reasoning)

    def test_economy_pension_hoax_accepted(self):
        """Emekli ikramiyesi hortlatma iddiasının doğru kategorize edildiğini doğrular."""
        text = "Bayram öncesi müjde: TBMM genel kurulunda alınan kararla tüm emeklilere 25 bin TL tek seferlik seyyanen ikramiye yatırılacağı açıklandı!"
        cat_code, cat_label = classify_topic(text)
        self.assertEqual(cat_code, "EKONOMI_MEVZUAT")
        self.assertIn("Ekonomi", cat_label)

    def test_social_listening_service_end_to_end(self):
        """Sosyal dinleme servisinin spor maçlarını engelleyip kriz alarmlarını ürettiğini test eder."""
        service = SocialListeningService()
        
        # 1. Spor haberi asla alarm üretmemeli
        sports_alert = service.analyze_incoming_post(
            post_text="Galatasaray Lizbon'da mağlup! (ÖZET) Sporting - Galatasaray maç sonucu 3-1",
            channel="Trend Topic #11 (Sporting)",
        )
        self.assertIsNone(sports_alert)

        # 2. Alakasız protokol haberi asla alarm üretmemeli
        protocol_alert = service.analyze_incoming_post(
            post_text="Ahmet Baran Yazgan Anıtkabir'de en ön sırada ortaya çıktı",
            channel="Trend Topic #15 (Anıtkabir)",
        )
        self.assertIsNone(protocol_alert)

        # 3. Kriz simülasyonu üretmeli ve AI alanlarını içermeli
        crisis_alert = service.trigger_simulation(scenario_index=0)
        self.assertIsNotNone(crisis_alert)
        self.assertIn("ai_category", crisis_alert.to_dict())
        self.assertIn("ai_reasoning", crisis_alert.to_dict())
        self.assertTrue(len(crisis_alert.ai_reasoning) > 10)


if __name__ == "__main__":
    unittest.main()
