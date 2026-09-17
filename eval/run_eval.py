import json
from pathlib import Path

from app.agent import run_claim_agent


TEST_FILE = Path("eval/test_claims.jsonl")


def load_tests():
    tests = []

    with TEST_FILE.open(
        "r",
        encoding="utf-8"
    ) as file:

        for line in file:
            line = line.strip()

            if line:
                tests.append(
                    json.loads(line)
                )

    return tests


def is_escalated(result):
    """
    Detect whether the agent returned
    an escalation response.
    """

    if isinstance(result, dict):
        return (
            result.get("status")
            == "escalated"
        )

    return False


def run_evaluation():

    tests = load_tests()

    total = len(tests)
    passed = 0

    print(
        f"\nRunning {total} evaluation cases...\n"
    )

    for test in tests:

        print(
            "=" * 60
        )

        print(
            f"Test: {test['id']}"
        )

        print(
            f"Policy: {test['policy_number']}"
        )

        result = run_claim_agent(
            test["claim_text"]
        )

        actual_escalation = (
            is_escalated(result)
        )

        expected_escalation = (
            test["expected_escalation"]
        )

        escalation_pass = (
            actual_escalation
            == expected_escalation
        )

        if escalation_pass:
            passed += 1
            status = "PASS"
        else:
            status = "FAIL"

        print(
            f"Expected escalation: "
            f"{expected_escalation}"
        )

        print(
            f"Actual escalation: "
            f"{actual_escalation}"
        )

        print(
            f"Result: {status}"
        )

        print(
            f"Agent response: {result}"
        )

    print(
        "\n"
        + "=" * 60
    )

    print(
        "EVALUATION SUMMARY"
    )

    print(
        "=" * 60
    )

    print(
        f"Passed: {passed}/{total}"
    )

    accuracy = (
        passed / total * 100
        if total
        else 0
    )

    print(
        f"Escalation accuracy: "
        f"{accuracy:.1f}%"
    )


if __name__ == "__main__":
    run_evaluation()