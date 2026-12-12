"""Trusted, session-scoped claim dossier for the Cleo analyst copilot.

This module does not call an LLM, SQL, or Azure Search. It establishes
invariants that orchestrator and API code will enforce in later phases.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any


def normalize_policy_number(value: str | None) -> str | None:
    """Accept POL-10234, POL- 10234, pol 10234; reject other input."""
    if not value:
        return None
    match = re.fullmatch(r"\s*POL\s*-?\s*(\d{5,})\s*", value, re.IGNORECASE)
    return f"POL-{match.group(1)}" if match else None


def new_dossier() -> dict[str, Any]:
    return {
        "messages": [],
        "claim": {
            "policy_number": None,
            "incident_type": None,
            "incident_description": None,
            "incident_location": None,
            "incident_date": None,
            "estimated_damage": None,
            "missing_fields": [],
        },
        "incident_accounts": [],
        "policy_details": None,
        "claim_history": None,
        "coverage_evidence": [],
        "fraud_assessment": None,
        "payout_assessment": None,
        "status": "information_required",
        "dirty": {
            "policy": True,
            "history": True,
            "coverage": True,
            "fraud": True,
            "payout": True,
        },
    }


def update_policy(dossier: dict[str, Any], candidate: str) -> bool:
    """Set the authoritative policy and clear dependent cached results.

    Return True when the policy changed, False when unchanged.
    Raises ValueError when the supplied policy identifier is malformed.
    This function does NOT verify that the policy exists or that an
    analyst is authorized to access it; those checks belong in the API.
    """
    normalized = normalize_policy_number(candidate)
    if normalized is None:
        raise ValueError("Invalid policy number")
    claim = dossier["claim"]
    if claim["policy_number"] == normalized:
        return False
    claim["policy_number"] = normalized
    for field in ("policy_details", "claim_history", "fraud_assessment", "payout_assessment"):
        dossier[field] = None
    dossier["coverage_evidence"] = []
    for field in ("policy", "history", "coverage", "fraud", "payout"):
        dossier["dirty"][field] = True
    dossier["status"] = "assessment_pending"
    return True


def update_amount(dossier: dict[str, Any], amount: float) -> bool:
    """A revised loss estimate invalidates financial assessment only."""
    amount = float(amount)
    if not 0 <= amount < float("inf"):
        raise ValueError("Claim amount must be finite and nonnegative")
    if dossier["claim"]["estimated_damage"] == amount:
        return False
    dossier["claim"]["estimated_damage"] = amount
    dossier["payout_assessment"] = None
    dossier["dirty"]["payout"] = True
    return True


def record_incident_account(
    dossier: dict[str, Any],
    *,
    statement: str,
    source: str,
    verification_status: str = "reported",
) -> dict[str, str]:
    """Preserve every sourced account without overwriting contradictory ones."""
    if verification_status not in {"reported", "unverified", "verified", "disputed"}:
        raise ValueError("Unsupported verification status")
    if not statement.strip() or not source.strip():
        raise ValueError("Incident statement and source are required")
    entry = {
        "statement": statement.strip(),
        "source": source.strip(),
        "verification_status": verification_status,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }
    dossier["incident_accounts"].append(entry)
    dossier["dirty"]["coverage"] = True
    dossier["dirty"]["fraud"] = True
    dossier["coverage_evidence"] = []
    dossier["fraud_assessment"] = None
    dossier["status"] = "assessment_pending"
    return entry
