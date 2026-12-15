
import unittest

from app.permissions import (
    has_permission,
    can_access_claim
)


class TestPermissions(unittest.TestCase):

    def setUp(self):

        self.alice = {
            "user_id": "USR-001",
            "tenant_id": "INSURER-A",
            "role": "claims_analyst",
            "team_id": "TEAM-001"
        }

        self.bob = {
            "user_id": "USR-002",
            "tenant_id": "INSURER-A",
            "role": "claims_analyst",
            "team_id": "TEAM-001"
        }

        self.sarah = {
            "user_id": "USR-003",
            "tenant_id": "INSURER-A",
            "role": "claims_manager",
            "team_id": "TEAM-001"
        }

        self.claim = {
            "claim_id": "CLM-1001",
            "tenant_id": "INSURER-A",
            "policy_number": "POL-10234",
            "team_id": "TEAM-001",
            "assigned_analyst_id": "USR-001",
            "assigned_investigator_id": "USR-004"
        }

    def test_assigned_analyst_allowed(self):
        self.assertTrue(
            can_access_claim(self.alice, self.claim)
        )

    def test_unassigned_analyst_denied(self):
        self.assertFalse(
            can_access_claim(self.bob, self.claim)
        )

    def test_manager_same_team_allowed(self):
        self.assertTrue(
            can_access_claim(self.sarah, self.claim)
        )

    def test_manager_different_team_denied(self):
        self.sarah["team_id"] = "TEAM-002"

        self.assertFalse(
            can_access_claim(self.sarah, self.claim)
        )

    def test_cross_tenant_access_denied(self):
        self.alice["tenant_id"] = "INSURER-B"

        self.assertFalse(
            can_access_claim(self.alice, self.claim)
        )

    def test_analyst_cannot_review_claim(self):
        self.assertFalse(
            can_access_claim(
                self.alice,
                self.claim,
                "review_claim"
            )
        )

    def test_manager_can_review_claim(self):
        self.assertTrue(
            can_access_claim(
                self.sarah,
                self.claim,
                "review_claim"
            )
        )

    def test_unknown_role_denied(self):
        self.assertFalse(
            has_permission("unknown_role", "view_claim")
        )

    def test_missing_user_identity_denied(self):
        del self.alice["user_id"]

        self.assertFalse(
            can_access_claim(self.alice, self.claim)
        )

    def test_administrator_cannot_view_claim(self):
        self.alice["role"] = "administrator"

        self.assertFalse(
            can_access_claim(self.alice, self.claim)
        )

    def test_assigned_investigator_allowed(self):
        investigator = {
            "user_id": "USR-004",
            "tenant_id": "INSURER-A",
            "role": "fraud_investigator"
        }

        self.assertTrue(
            can_access_claim(
                investigator,
                self.claim,
                "investigate_fraud"
            )
        )

    def test_auditor_read_only(self):
        auditor = {
            "user_id": "USR-005",
            "tenant_id": "INSURER-A",
            "role": "auditor",
            "authorized_claim_ids": ["CLM-1001"]
        }

        self.assertTrue(
            can_access_claim(auditor, self.claim)
        )

        self.assertFalse(
            can_access_claim(
                auditor,
                self.claim,
                "update_claim"
            )
        )


if __name__ == "__main__":
    unittest.main()
