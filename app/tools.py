import re
from app.rag import retrieve_policy

from app.db import (
    get_policy_details,
    get_claim_history,
)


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

def calculate_fraud_risk_score(
    claim_text: str,
    risk_segment: str = "Low",
    claim_history: list | None = None
):
    """
    Calculate a combined fraud-risk score using:

    1. Suspicious phrases in the current claim
    2. Customer risk segment from Azure SQL
    3. Previous high-risk claims from Azure SQL
    4. Number of previous claims

    Score is capped at 100.
    """

    text = claim_text.lower()

    score = 0

    reasons = []

    # -----------------------------------------
    # 1. CURRENT CLAIM TEXT SIGNALS
    # -----------------------------------------

    #older suspicious phrases
    '''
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

            score += 15

            reasons.append(
                f"Suspicious phrase detected: {keyword}"
            )
    '''
    
    suspicious_patterns = [
        (
            r"\b(no|without)\s+(a\s+)?police report\b"
            r"|\b(do not|don't|dont)\s+have\s+(a\s+)?police report\b",
            15,
            "Missing police report"
        ),
        (
            r"\bcash only\b"
            r"|\bpay\b.*\bin cash\b"
            r"|\bcash payment\b",
            15,
            "Cash payment requested"
        ),
        (
            r"\burgent payout\b",
            15,
            "Urgent payout requested"
        ),
        (
            r"\blost receipt\b"
            r"|\b(do not|don't|dont)\s+have\s+(the\s+)?receipt\b",
            15,
            "Receipt unavailable"
        ),
    ]

    for pattern, points, reason in suspicious_patterns:

        if re.search(pattern, text, re.IGNORECASE):

            score += points

            reasons.append(reason)
    # -----------------------------------------
    # 2. CUSTOMER RISK SEGMENT
    # -----------------------------------------

    if risk_segment.lower() == "medium":

        score += 10

        reasons.append(
            "Customer risk segment is Medium"
        )


    elif risk_segment.lower() == "high":

        score += 20

        reasons.append(
            "Customer risk segment is High"
        )


    # -----------------------------------------
    # 3. CLAIM HISTORY
    # -----------------------------------------

    if claim_history is None:
        claim_history = []


    # Count previous claims

    previous_claim_count = len(
        claim_history
    )


    # Small risk increase for many previous claims

    if previous_claim_count >= 3:

        score += 10

        reasons.append(
            "Customer has 3 or more previous claims"
        )


    # Count previous high-risk claims

    high_risk_claims = [
        claim
        for claim in claim_history
        if claim.get("fraud_score", 0) >= 40
    ]


    if len(high_risk_claims) == 1:

        score += 20

        reasons.append(
            "One previous high-risk claim"
        )


    elif len(high_risk_claims) >= 2:

        score += 40

        reasons.append(
            "Multiple previous high-risk claims"
        )


    # -----------------------------------------
    # CAP SCORE AT 100
    # -----------------------------------------

    score = min(
        score,
        100
    )


    return {
        "fraud_risk_score": score,
        "risk_segment": risk_segment,
        "previous_claim_count": previous_claim_count,
        "high_risk_previous_claims": len(high_risk_claims),
        "reasons": reasons
    }

def estimate_payout(
    estimated_damage: float,
    deductible: float,
    coverage_limit: float
):
    """
    Calculate payout using policy-specific values
    retrieved from Azure SQL.
    """

    payout = max(
        estimated_damage - deductible,
        0
    )

    payout = min(
        payout,
        coverage_limit
    )

    return {
        "estimated_damage": estimated_damage,
        "deductible": deductible,
        "coverage_limit": coverage_limit,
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

def fetch_policy_details(policy_number: str):
    """
    Get structured policy and customer information from Azure SQL.
    """

    result = get_policy_details(policy_number)

    return {
        "policy_details": result
    }


def fetch_claim_history(policy_number: str):
    """
    Get previous claims for this policy from Azure SQL.
    """

    history = get_claim_history(policy_number)

    return {
        "claim_history": history,
        "previous_claim_count": len(history)
    }
