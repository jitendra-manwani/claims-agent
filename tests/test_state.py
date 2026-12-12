import unittest

from app.state import (
    new_dossier,
    normalize_policy_number,
    record_incident_account,
    update_amount,
    update_policy,
)


class ClaimDossierTests(unittest.TestCase):
    def test_policy_normalization(self):
        self.assertEqual(normalize_policy_number("POL- 10234"), "POL-10234")
        self.assertEqual(normalize_policy_number("pol 10234"), "POL-10234")
        self.assertEqual(normalize_policy_number("POL-10234"), "POL-10234")
        self.assertIsNone(normalize_policy_number("POL-secret"))

    def test_policy_change_invalidates_related_evidence(self):
        d = new_dossier()
        update_policy(d, "POL-12345")
        d["policy_details"] = {"policy_number": "POL-12345"}
        d["claim_history"] = [{"claim_id": 1}]
        d["coverage_evidence"] = [{"section": "coverage"}]
        d["fraud_assessment"] = {"fraud_risk_score": 10}
        d["payout_assessment"] = {"estimated_payout": 200}
        for k in d["dirty"]:
            d["dirty"][k] = False
        self.assertTrue(update_policy(d, "POL- 10234"))
        self.assertEqual(d["claim"]["policy_number"], "POL-10234")
        self.assertIsNone(d["policy_details"])
        self.assertEqual(d["claim_history"], None)
        self.assertEqual(d["coverage_evidence"], [])
        self.assertIsNone(d["fraud_assessment"])
        self.assertIsNone(d["payout_assessment"])
        self.assertTrue(all(d["dirty"].values()))

    def test_same_policy_does_not_invalidate(self):
        d = new_dossier()
        update_policy(d, "POL-10234")
        d["policy_details"] = {"deductible": 500}
        self.assertFalse(update_policy(d, "POL- 10234"))
        self.assertEqual(d["policy_details"]["deductible"], 500)

    def test_amount_change_only_invalidates_payout(self):
        d = new_dossier()
        d["fraud_assessment"] = {"fraud_risk_score": 0}
        d["payout_assessment"] = {"estimated_payout": 2700}
        for k in d["dirty"]:
            d["dirty"][k] = False
        self.assertTrue(update_amount(d, 4000))
        self.assertTrue(d["dirty"]["payout"])
        self.assertFalse(d["dirty"]["coverage"])
        self.assertEqual(d["fraud_assessment"], {"fraud_risk_score": 0})
        self.assertIsNone(d["payout_assessment"])

    def test_preserves_conflicting_incident_accounts(self):
        d = new_dossier()
        record_incident_account(
            d, statement="Vehicle was parked at the mall",
            source="claimant", verification_status="reported"
        )
        record_incident_account(
            d, statement="Possible involvement in street racing",
            source="third-party tip", verification_status="unverified"
        )
        self.assertEqual(len(d["incident_accounts"]), 2)
        self.assertEqual(d["incident_accounts"][0]["verification_status"], "reported")
        self.assertEqual(d["incident_accounts"][1]["verification_status"], "unverified")

    def test_invalid_amount_and_missing_source_rejected(self):
        d = new_dossier()
        for amount in (-1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                update_amount(d, amount)
        with self.assertRaises(ValueError):
            record_incident_account(d, statement="Racing", source="")


if __name__ == "__main__":
    unittest.main()
