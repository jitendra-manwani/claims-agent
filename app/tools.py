import re
from app.rag import retrieve_policy

def extract_claim_details(claim_text: str):
    """
    Extract basic claim information from the claim text.
    """

    policy_match = re.search(r"POL-\d+", claim_text)

    amount_match = re.search(
        r"\$([\d,]+(?:\.\d{1,2})?)",
        claim_text
    )

    policy_number = (
        policy_match.group(0)
        if policy_match
        else None
    )

    estimated_damage = (
        float(amount_match.group(1).replace(",", ""))
        if amount_match
        else None
    )

    return {
        "policy_number": policy_number,
        "estimated_damage": estimated_damage,
        "original_text": claim_text
    }

def check_policy_coverage(claim_text: str, policy_number: str):
    """
    Retrieve relevant policy information for the claim.
    """

    results = retrieve_policy(
        query=claim_text,
        policy_number=policy_number
    )

    return {
        "policy_number": policy_number,
        "policy_context": results
    }

def calculate_fraud_risk_score(claim_text: str):
    """
    Simple rule-based fraud score for demo purposes.
    Higher score = higher fraud risk.
    """

    text = claim_text.lower()

    score = 0

    suspicious_keywords = [
        "cash only",
        "no police report",
        "urgent payout",
        "lost receipt",
        "multiple claims",
        "fake",
    ]

    for keyword in suspicious_keywords:
        if keyword in text:
            score += 20

    return {
        "fraud_risk_score": min(score, 100)
    }

def estimate_payout(estimated_damage: float):
    """
    Estimate payout after applying the policy deductible.
    """

    deductible = 500
    maximum_payout = 10000

    payout = max(estimated_damage - deductible, 0)
    payout = min(payout, maximum_payout)

    return {
        "estimated_damage": estimated_damage,
        "deductible": deductible,
        "estimated_payout": payout
    }

def escalate_to_human(reason: str):
    """
    Mark the claim for manual human review.
    """

    return {
        "status": "escalated",
        "reason": reason
    }

if __name__ == "__main__":

    sample = """
    My policy is POL-10234.
    My car was damaged while parked.
    Repair estimate is $3200.
    """

    details = extract_claim_details(sample)
    print(details)

    coverage = check_policy_coverage(
        claim_text=sample,
        policy_number=details["policy_number"]
    )

    print("\nCoverage result:")
    print(coverage)

    fraud = calculate_fraud_risk_score(sample)

    print("\nFraud result:")
    print(fraud)

    payout = estimate_payout(
        details["estimated_damage"]
    )

    print("\nPayout result:")
    print(payout)

    escalation = escalate_to_human(
        "High fraud risk detected"
    )

    print("\nEscalation result:")
    print(escalation)