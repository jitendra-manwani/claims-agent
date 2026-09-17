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
    check_policy_coverage,
    calculate_fraud_risk_score,
    estimate_payout,
    escalate_to_human,
)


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

    # -------------------------
    # Extract claim information
    # -------------------------
    {
        "type": "function",
        "function": {
            "name": "extract_claim_details",
            "description": (
                "Extract policy number and estimated "
                "damage amount from an insurance claim."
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

    # -------------------------
    # Check policy using RAG
    # -------------------------
    {
        "type": "function",
        "function": {
            "name": "check_policy_coverage",
            "description": (
                "Retrieve relevant insurance policy "
                "information using Azure AI Search."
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

    # -------------------------
    # Calculate fraud score
    # -------------------------
    {
        "type": "function",
        "function": {
            "name": "calculate_fraud_risk_score",
            "description": (
                "Calculate a fraud risk score "
                "for an insurance claim."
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

    # -------------------------
    # Calculate payout
    # -------------------------
    {
        "type": "function",
        "function": {
            "name": "estimate_payout",
            "description": (
                "Estimate the insurance claim payout "
                "after deductible and policy limits."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "estimated_damage": {
                        "type": "number"
                    }
                },
                "required": ["estimated_damage"]
            }
        }
    },

    # -------------------------
    # Human escalation
    # -------------------------
    {
        "type": "function",
        "function": {
            "name": "escalate_to_human",
            "description": (
                "Escalate an insurance claim "
                "for manual human review."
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
# 3. MAP TOOL NAMES TO ACTUAL PYTHON FUNCTIONS
# =========================================================

TOOL_FUNCTIONS = {
    "extract_claim_details":
        extract_claim_details,

    "check_policy_coverage":
        check_policy_coverage,

    "calculate_fraud_risk_score":
        calculate_fraud_risk_score,

    "estimate_payout":
        estimate_payout,

    "escalate_to_human":
        escalate_to_human,
}


# =========================================================
# 4. MAIN CLAIMS AGENT
# =========================================================

def run_claim_agent(claim_text: str):

    # Keep track of important tool results.
    # We will use these for deterministic business rules.

    latest_fraud_score = None
    latest_payout = None

    # Conversation sent to the LLM

    messages = [
        {
            "role": "system",
            "content": """
You are an insurance claims processing agent.

Analyze the insurance claim using the available tools.

You should:

1. Extract claim details.
2. Check the relevant insurance policy.
3. Calculate fraud risk.
4. Estimate payout when appropriate.
5. Provide a clear final recommendation.

Important rules:

- Do not invent policy information.
- Use policy information returned by the tools.
- Use tools when information is available through a tool.
- Do not make up policy coverage.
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

    # Allow maximum 8 rounds of reasoning/tool calls.

    for _ in range(8):

        response = client.chat.completions.create(
            model=AZURE_OPENAI_CHAT_DEPLOYMENT,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto"
        )

        assistant_message = (
            response
            .choices[0]
            .message
        )


        # Add the LLM response to conversation history.

        messages.append(
            assistant_message.model_dump()
        )


        # =================================================
        # IF NO TOOL CALL → LLM HAS FINISHED
        # =================================================

        if not assistant_message.tool_calls:

            # ---------------------------------------------
            # HARD BUSINESS RULE 1
            # Fraud score >= 40
            # ---------------------------------------------

            if (
                latest_fraud_score is not None
                and latest_fraud_score >= 40
            ):

                return escalate_to_human(
                    reason=(
                        "Fraud risk score is "
                        f"{latest_fraud_score}, "
                        "which is 40 or higher."
                    )
                )


            # ---------------------------------------------
            # HARD BUSINESS RULE 2
            # Payout exceeds automatic approval limit
            # ---------------------------------------------

            if (
                latest_payout is not None
                and latest_payout
                > AUTO_APPROVAL_PAYOUT_LIMIT
            ):

                return escalate_to_human(
                    reason=(
                        "Estimated payout of "
                        f"${latest_payout:.2f} exceeds "
                        "the automatic approval limit of "
                        f"${AUTO_APPROVAL_PAYOUT_LIMIT:.2f}."
                    )
                )


            # ---------------------------------------------
            # No escalation required
            # ---------------------------------------------

            return assistant_message.content


        # =================================================
        # EXECUTE TOOL CALLS REQUESTED BY THE LLM
        # =================================================

        for tool_call in assistant_message.tool_calls:

            tool_name = (
                tool_call
                .function
                .name
            )

            arguments = json.loads(
                tool_call
                .function
                .arguments
            )

            print(
                f"\nAgent calling tool: {tool_name}"
            )


            # Find the corresponding Python function.

            python_function = TOOL_FUNCTIONS[
                tool_name
            ]


            # Actually run the Python function.

            tool_result = python_function(
                **arguments
            )


            print(
                f"Tool result: {tool_result}"
            )


            # =================================================
            # SAVE IMPORTANT RESULTS FOR BUSINESS RULES
            # =================================================

            if (
                tool_name
                == "calculate_fraud_risk_score"
            ):

                latest_fraud_score = (
                    tool_result[
                        "fraud_risk_score"
                    ]
                )


            if (
                tool_name
                == "estimate_payout"
            ):

                latest_payout = (
                    tool_result[
                        "estimated_payout"
                    ]
                )


            # =================================================
            # SEND TOOL RESULT BACK TO THE LLM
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


    # If agent keeps requesting tools for too long

    return {
        "status": "error",
        "reason": (
            "Agent stopped after too many "
            "tool-calling rounds."
        )
    }