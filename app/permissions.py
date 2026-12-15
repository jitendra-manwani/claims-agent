ROLE_PERMISSIONS = {

    "claims_analyst": {
        "view_claim",
        "update_claim",
        "run_assessment"
    },

    "claims_manager": {
        "view_claim",
        "update_claim",
        "run_assessment",
        "view_fraud_assessment",
        "review_claim"
    },

    "fraud_investigator": {
        "view_claim",
        "view_fraud_assessment",
        "investigate_fraud"
    },

    "auditor": {
        "view_claim",
        "view_audit_history"
    },

    "administrator": {
        "manage_users",
        "manage_roles"
    }
}

def has_permission(role: str, permission: str) -> bool:
    """
    Check whether a business role is allowed
    to perform a particular action.
    """

    allowed_permissions = ROLE_PERMISSIONS.get(role, set())

    return permission in allowed_permissions

# Manual tests
'''
if __name__ == "__main__":

    print(has_permission(
        "claims_analyst", "view_claim"
    ))

    print(has_permission(
        "claims_analyst", "review_claim"
    ))

    print(has_permission(
        "claims_manager", "review_claim"
    ))

    print(has_permission(
        "administrator", "view_claim"
    ))

    print(has_permission(
        "unknown_role", "view_claim"
    ))
'''



def can_access_claim(
    user: dict,
    claim: dict,
    permission: str = "view_claim"
) -> bool:

    # Step 1: Check required identity and claim fields
    if not user.get("user_id"):
        return False

    if not user.get("tenant_id"):
        return False

    if not claim.get("claim_id"):
        return False

    # Step 2: Check tenant isolation
    if user["tenant_id"] != claim.get("tenant_id"):
        return False

    role = user.get("role")

    # Step 3: Check role-based permission
    if not has_permission(role, permission):
        return False

    # Step 4: Check claim-level access

    if role == "claims_analyst":
        return (
            user["user_id"]
            == claim.get("assigned_analyst_id")
        )

    if role == "claims_manager":
        return (
            bool(user.get("team_id"))
            and user["team_id"] == claim.get("team_id")
        )

    if role == "fraud_investigator":
        return (
            user["user_id"]
            == claim.get("assigned_investigator_id")
        )

    if role == "auditor":
        return (
            claim["claim_id"]
            in user.get("authorized_claim_ids", [])
        )

    # Default deny
    return False


if __name__ == "__main__":

    alice = {
        "user_id": "USR-001",
        "tenant_id": "INSURER-A",
        "role": "claims_analyst",
        "team_id": "TEAM-001"
    }

    bob = {
        "user_id": "USR-002",
        "tenant_id": "INSURER-A",
        "role": "claims_analyst",
        "team_id": "TEAM-001"
    }

    sarah = {
        "user_id": "USR-003",
        "tenant_id": "INSURER-A",
        "role": "claims_manager",
        "team_id": "TEAM-001"
    }

    claim = {
        "claim_id": "CLM-1001",
        "tenant_id": "INSURER-A",
        "policy_number": "POL-10234",
        "team_id": "TEAM-001",
        "assigned_analyst_id": "USR-001"
    }

    print("Alice viewing claim:",
          can_access_claim(alice, claim, "view_claim"))

    print("Bob viewing claim:",
          can_access_claim(bob, claim, "view_claim"))

    print("Sarah viewing claim:",
          can_access_claim(sarah, claim, "view_claim"))

    print("Alice reviewing claim:",
          can_access_claim(alice, claim, "review_claim"))

    print("Sarah reviewing claim:",
          can_access_claim(sarah, claim, "review_claim"))
