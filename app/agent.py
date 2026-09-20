import json

from openai import OpenAI

from app.config import (
    AZURE_OPENAI_ENDPOINT,
    AZURE_OPENAI_API_KEY,
    AZURE_OPENAI_CHAT_DEPLOYMENT,
    AUTO_APPROVAL_PAYOUT_LIMIT,
)

from app.tools import (
    extract_claim_details,
    fetch_policy_details,
    fetch_claim_history,
    check_policy_coverage,
    calculate_fraud_risk_score,
    estimate_payout,
    escalate_to_human,
)

from app.guardrails import mask_pii

from app.logging_utils import logger

# =========================================================
# 1. CONNECT TO AZURE OPENAI
# =========================================================

client = OpenAI(
    api_key=AZURE_OPENAI_API_KEY,
    base_url=f"{AZURE_OPENAI_ENDPOINT.rstrip('/')}/openai/v1/",
)


# =========================================================
# 2. DEFINE TOOLS AVAILABLE TO THE LLM
# =========================================================

TOOLS = [

    {
        "type": "function",
        "function": {
            "name": "extract_claim_details",
            "description": (
                "Extract policy number and estimated claim amount "
                "from insurance claim text."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "claim_text": {
                        "type": "string"
                    }
                },
                "required": ["claim_text"]
            }
        }
    },

    {
        "type": "function",
        "function": {
            "name": "fetch_policy_details",
            "description": (
                "Get structured policy and customer information "
                "from Azure SQL."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "policy_number": {
                        "type": "string"
                    }
                },
                "required": ["policy_number"]
            }
        }
    },

    {
        "type": "function",
        "function": {
            "name": "fetch_claim_history",
            "description": (
                "Get previous claim history for the policy "
                "from Azure SQL."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "policy_number": {
                        "type": "string"
                    }
                },
                "required": ["policy_number"]
            }
        }
    },

    {
        "type": "function",
        "function": {
            "name": "check_policy_coverage",
            "description": (
                "Retrieve policy wording, coverage and exclusions "
                "using Azure AI Search."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "claim_text": {
                        "type": "string"
                    },
                    "policy_number": {
                        "type": "string"
                    }
                },
                "required": [
                    "claim_text",
                    "policy_number"
                ]
            }
        }
    },

    {
        "type": "function",
        "function": {
            "name": "calculate_fraud_risk_score",
            "description": (
                "Calculate combined fraud risk using the current claim, "
                "customer risk segment and previous claim history."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "claim_text": {
                        "type": "string"
                    },
                    "risk_segment": {
                        "type": "string"
                    },
                    "claim_history": {
                        "type": "array",
                        "items": {
                            "type": "object"
                        }
                    }
                },
                "required": [
                    "claim_text",
                    "risk_segment",
                    "claim_history"
                ]
            }
        }
    },

    {
        "type": "function",
        "function": {
            "name": "estimate_payout",
            "description": (
                "Estimate payout using claim amount, deductible "
                "and policy coverage limit."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "estimated_damage": {
                        "type": "number"
                    },
                    "deductible": {
                        "type": "number"
                    },
                    "coverage_limit": {
                        "type": "number"
                    }
                },
                "required": [
                    "estimated_damage",
                    "deductible",
                    "coverage_limit"
                ]
            }
        }
    },

    {
        "type": "function",
        "function": {
            "name": "escalate_to_human",
            "description": (
                "Escalate the claim for manual human review."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {
                        "type": "string"
                    }
                },
                "required": ["reason"]
            }
        }
    }
]


# =========================================================
# 3. MAP TOOL NAMES TO FUNCTIONS
# =========================================================

TOOL_FUNCTIONS = {
    "extract_claim_details": extract_claim_details,
    "fetch_policy_details": fetch_policy_details,
    "fetch_claim_history": fetch_claim_history,
    "check_policy_coverage": check_policy_coverage,
    "calculate_fraud_risk_score": calculate_fraud_risk_score,
    "estimate_payout": estimate_payout,
    "escalate_to_human": escalate_to_human,
}


# =========================================================
# 4. MAIN AGENT FUNCTION
# =========================================================

def run_claim_agent(claim_text: str):

    # Store important values as the agent works.
    policy_details = None
    claim_history = None
    latest_fraud_score = None
    latest_payout = None

    messages = [
        {
            "role": "system",
            "content": """
You are an insurance claims processing agent.

You process Auto, Home, Travel, Health,
and Personal Accident claims.

Use the available tools.

Recommended process:

1. Extract claim information.
2. Retrieve structured policy information from Azure SQL.
3. Retrieve previous claim history from Azure SQL.
4. Retrieve policy wording using Azure AI Search.
5. Calculate fraud risk.
6. Estimate payout.
7. Give a clear recommendation.

Rules:

- Never invent policy information.
- Never invent deductibles or coverage limits.
- Use Azure SQL for structured policy facts.
- Use Azure AI Search for policy wording and exclusions.
- Consider claim history as risk context.
- Do not automatically treat previous claims as fraud.

# IMPORTANT DECISION RULES
#
# You may explain whether retrieved policy wording appears
# relevant to the claim.
#
# However, you MUST NOT independently:
#
# - approve a claim
# - reject a claim
# - recommend final approval
# - recommend final rejection
# - invent a payout
#
# Final claim disposition is controlled by deterministic
# Python business rules.
#
# You may say:
#
# "The retrieved policy wording appears to cover this event,
# subject to required documentation and exclusions."
#
# But do NOT say:
#
# "I approve this claim."
# "This claim is recommended for approval."
"""
        },

        {
            "role": "user",
            "content": claim_text
        }
    ]


    # =====================================================
    # AGENT LOOP
    # =====================================================

    for _ in range(10):

        response = client.chat.completions.create(
            model=AZURE_OPENAI_CHAT_DEPLOYMENT,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto"
        )

        assistant_message = response.choices[0].message

        messages.append(
            assistant_message.model_dump()
        )


        # =================================================
        # MODEL HAS FINISHED
        # =================================================

    if not assistant_message.tool_calls:

    # =====================================================
    # DETERMINISTIC FINAL DECISION RULES
    # =====================================================
    #
    # The LLM can interpret policy wording and summarize
    # evidence, but Python owns escalation decisions.


    # -----------------------------------------------------
    # RULE 1: FRAUD RISK
    # -----------------------------------------------------

        if (
            latest_fraud_score is not None
            and latest_fraud_score >= 40
        ):

            logger.info(
                "decision=escalated | "
                "reason=fraud_threshold"
            )

            return escalate_to_human(
                reason=(
                    f"Combined fraud risk score is "
                    f"{latest_fraud_score}, "
                    f"which is 40 or higher."
                )
            )


        # -----------------------------------------------------
        # RULE 2: HIGH PAYOUT
        # -----------------------------------------------------

        if (
            latest_payout is not None
            and latest_payout
            > AUTO_APPROVAL_PAYOUT_LIMIT
        ):

            logger.info(
                "decision=escalated | "
                "reason=payout_threshold"
            )

            return escalate_to_human(
                reason=(
                    f"Estimated payout of "
                    f"${latest_payout:.2f} exceeds "
                    f"the automatic processing limit of "
                    f"${AUTO_APPROVAL_PAYOUT_LIMIT:.2f}."
                )
            )


        # -----------------------------------------------------
        # RULE 3: POLICY MUST BE ACTIVE
        # -----------------------------------------------------

        if policy_details:

            details = policy_details.get(
                "policy_details"
            )

            if (
                details
                and details.get(
                    "policy_status"
                ) != "Active"
            ):

                logger.info(
                    "decision=escalated | "
                    "reason=inactive_policy"
                )

                return escalate_to_human(
                    reason=(
                        "Policy is not active and "
                        "requires manual review."
                    )
                )


        # -----------------------------------------------------
        # NO ESCALATION RULE WAS TRIGGERED
        # -----------------------------------------------------
        #
        # IMPORTANT:
        #
        # This does NOT mean:
        #
        #     "Claim approved"
        #
        # It only means none of our deterministic rules
        # required human escalation.

        logger.info(
            "decision=completed_without_escalation"
        )


        # Get the explanation produced by the LLM.
        final_response = (
            assistant_message.content
            or ""
        )


        # Add deterministic wording so that our application
        # clearly distinguishes:
        #
        #     no escalation
        #
        # from:
        #
        #     final claim approval

        final_response += (
            "\n\n"
            "Decision status: No automatic escalation rule "
            "was triggered. The claim may continue through "
            "the normal claims assessment process. "
            "This is not a final claim approval."
        )


        return final_response


        # =================================================
        # EXECUTE TOOL CALLS
        # =================================================

        for tool_call in assistant_message.tool_calls:

            tool_name = tool_call.function.name

            arguments = json.loads(
                tool_call.function.arguments
            )


            # =================================================
            # SAFELY OVERRIDE FRAUD ARGUMENTS
            # =================================================

            if tool_name == "calculate_fraud_risk_score":

                # Get risk segment from policy details
                if policy_details:

                    details = policy_details.get(
                        "policy_details"
                    )

                    if details:
                        arguments["risk_segment"] = (
                            details.get(
                                "risk_segment",
                                "Low"
                            )
                        )

                else:
                    arguments["risk_segment"] = "Low"


                # Get claim history from SQL result
                if claim_history:

                    arguments["claim_history"] = (
                        claim_history.get(
                            "claim_history",
                            []
                        )
                    )

                else:
                    arguments["claim_history"] = []


            # =================================================
            # SAFELY OVERRIDE PAYOUT ARGUMENTS
            # =================================================

            if tool_name == "estimate_payout":

                if policy_details:

                    details = policy_details.get(
                        "policy_details"
                    )

                    if details:

                        arguments["deductible"] = (
                            details["deductible"]
                        )

                        arguments["coverage_limit"] = (
                            details["coverage_limit"]
                        )


            logger.info(
                f"tool_called={tool_name}"
            )

            logger.info(
                f"tool_arguments={mask_pii(str(arguments))}"
            )


            # Execute the actual Python function.
            python_function = TOOL_FUNCTIONS[
                tool_name
            ]

            tool_result = python_function(
                **arguments
            )


            logger.info(
                f"tool_result={mask_pii(str(tool_result))}"
            )


            # =================================================
            # SAVE IMPORTANT TOOL RESULTS
            # =================================================

            if tool_name == "fetch_policy_details":

                policy_details = tool_result


            elif tool_name == "fetch_claim_history":

                claim_history = tool_result


            elif tool_name == "calculate_fraud_risk_score":

                latest_fraud_score = (
                    tool_result[
                        "fraud_risk_score"
                    ]
                )

                logger.info(
                    f"fraud_score={latest_fraud_score}"
                )


            elif tool_name == "estimate_payout":

                latest_payout = (
                    tool_result[
                        "estimated_payout"
                    ]
                )

                logger.info(
                    f"estimated_payout={latest_payout}"
                )


            # =================================================
            # SEND RESULT BACK TO LLM
            # =================================================

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id":
                        tool_call.id,

                    "content":
                        json.dumps(
                            tool_result
                        )
                }
            )


    return {
        "status": "error",
        "reason": (
            "Agent stopped after too many "
            "tool-calling rounds."
        )
    }