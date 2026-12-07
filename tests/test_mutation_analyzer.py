"""Mutasyon ve döngüsel dezenformasyon analizi testleri."""

import unittest

from src.mutation_analyzer import analyze_claim_mutation


class TestMutationAnalyzer(unittest.TestCase):
    def test_parametric_mutation_numbers(self):
        past_claim = "Emeklilere 10 bin TL bayram ikramiyesi yatırılacağı iddia edildi."
        new_claim = "Emeklilere 20 bin TL bayram ikramiyesi verileceği iddia edildi."
        
        report = analyze_claim_mutation(new_claim, past_claim, similarity_score=0.85)
        
        self.assertIn("parametric", report.mutation_type)
        self.assertTrue(len(report.parameter_changes) > 0)
        self.assertEqual(report.parameter_changes[0]["parameter"], "Miktar / Rakam")

    def test_recycled_identical(self):
        claim = "Atatürk Barajı’nın çatladığı ve patlamak üzere olduğu iddia edildi."
        report = analyze_claim_mutation(claim, claim, similarity_score=0.99)
        
        self.assertEqual(report.mutation_type, "recycled_identical")
        self.assertIn("Birebir", report.mutation_type_label)

    def test_context_shift(self):
        past_claim = "Okullarda telefon kullanımının tamamen yasaklandığı öne sürüldü."
        new_claim = "Hastanelerde doktorların mesai sırasında cep telefonu kullanması men edildi."
        report = analyze_claim_mutation(new_claim, past_claim, similarity_score=0.55)
        
        self.assertEqual(report.mutation_type, "context_shift")


if __name__ == "__main__":
    unittest.main()
