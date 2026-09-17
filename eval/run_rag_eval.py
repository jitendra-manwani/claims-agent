import json
from pathlib import Path

from app.rag import retrieve_policy


TEST_FILE = Path("eval/rag_tests.jsonl")


# =========================================================
# LOAD TEST CASES
# =========================================================

def load_tests():
    """
    Read all JSONL test cases from rag_tests.jsonl.

    Each line should look like:

    {
        "id": "R001",
        "policy_number": "POL-30102",
        "query": "My baggage was lost",
        "expected_section": "Coverage"
    }
    """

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


# =========================================================
# RUN RAG EVALUATION
# =========================================================

def run_rag_evaluation():

    tests = load_tests()

    total = len(tests)

    # Count how many times the correct section
    # appears as the first result
    hit1_passed = 0

    # Count how many times the correct section
    # appears anywhere in the top 3 results
    hit3_passed = 0


    print(
        f"\nRunning {total} RAG evaluation cases...\n"
    )


    # =====================================================
    # RUN EACH TEST
    # =====================================================

    for test in tests:

        # ---------------------------------------------
        # Call our RAG retrieval function
        # ---------------------------------------------

        results = retrieve_policy(
            query=test["query"],
            policy_number=test["policy_number"]
        )


        # ---------------------------------------------
        # Get section names from retrieved results
        # ---------------------------------------------

        returned_sections = [
            result["section"]
            for result in results
        ]


        # ---------------------------------------------
        # Get expected section
        # ---------------------------------------------

        expected_section = (
            test["expected_section"]
        )


        # ---------------------------------------------
        # HIT@1
        # ---------------------------------------------

        # Get the first retrieved section.
        #
        # Example:
        #
        # returned_sections =
        # [
        #   "Coverage",
        #   "Claim Requirements",
        #   "Exclusions"
        # ]
        #
        # top_1_section = "Coverage"

        top_1_section = (
            returned_sections[0]
            if returned_sections
            else None
        )


        # Pass Hit@1 only if the first result
        # is exactly the expected section.

        hit_at_1 = (
            top_1_section
            == expected_section
        )


        # ---------------------------------------------
        # HIT@3
        # ---------------------------------------------

        # Pass Hit@3 if the expected section occurs
        # anywhere in the returned top-3 results.

        hit_at_3 = (
            expected_section
            in returned_sections
        )


        # ---------------------------------------------
        # UPDATE COUNTERS
        # ---------------------------------------------

        if hit_at_1:
            hit1_passed += 1

        if hit_at_3:
            hit3_passed += 1


        # ---------------------------------------------
        # PRINT TEST RESULT
        # ---------------------------------------------

        print(
            "=" * 60
        )

        print(
            f"Test: {test['id']}"
        )

        print(
            f"Policy: {test['policy_number']}"
        )

        print(
            f"Query: {test['query']}"
        )

        print(
            f"Expected section: "
            f"{expected_section}"
        )

        print(
            f"Retrieved sections: "
            f"{returned_sections}"
        )

        print(
            f"Top-1 section: "
            f"{top_1_section}"
        )

        print(
            f"Hit@1: "
            f"{'PASS' if hit_at_1 else 'FAIL'}"
        )

        print(
            f"Hit@3: "
            f"{'PASS' if hit_at_3 else 'FAIL'}"
        )


    # =====================================================
    # CALCULATE FINAL METRICS
    # =====================================================

    hit1_percentage = (
        hit1_passed / total * 100
        if total
        else 0
    )

    hit3_percentage = (
        hit3_passed / total * 100
        if total
        else 0
    )


    # =====================================================
    # PRINT FINAL SUMMARY
    # =====================================================

    print(
        "\n"
        + "=" * 60
    )

    print(
        "RAG EVALUATION SUMMARY"
    )

    print(
        "=" * 60
    )

    print(
        f"Hit@1: "
        f"{hit1_passed}/{total} "
        f"({hit1_percentage:.1f}%)"
    )

    print(
        f"Hit@3: "
        f"{hit3_passed}/{total} "
        f"({hit3_percentage:.1f}%)"
    )


# =========================================================
# RUN FILE DIRECTLY
# =========================================================

if __name__ == "__main__":

    run_rag_evaluation()