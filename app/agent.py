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
#
# IMPORTANT:
# "escalate_to_human" is intentionally NOT exposed to the LLM.
#
# Escalation is a deterministic Python decision based on:
# - fraud threshold
# - payout threshold
# - inactive policy
#
# The LLM interprets language and chooses information/tool steps.
# Python owns final escalation logic.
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
                "required": ["claim_text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_policy_details",
            "description": (
                "Get trusted structured policy and customer information "
                "from Azure SQL. Use this before fraud scoring or payout "
                "calculation."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "policy_number": {
                        "type": "string"
                    }
                },
                "required": ["policy_number"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_claim_history",
            "description": (
                "Get previous claim history for the policy from Azure SQL. "
                "Use this before calculating fraud risk."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "policy_number": {
                        "type": "string"
                    }
                },
                "required": ["policy_number"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_policy_coverage",
            "description": (
                "Retrieve relevant policy wording, coverage, exclusions, "
                "definitions, and claim requirements using Azure AI Search."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "claim_text": {
                        "type": "string"
                    },
                    "policy_number": {
                        "type": "string"
                    },
                },
                "required": [
                    "claim_text",
                    "policy_number",
                ],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_fraud_risk_score",
            "description": (
                "Calculate combined fraud risk using the current claim, "
                "trusted customer risk segment, and previous claim history. "
                "Call this only after policy details and claim history have "
                "been retrieved."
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
                        },
                    },
                },
                "required": [
                    "claim_text",
                    "risk_segment",
                    "claim_history",
                ],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "estimate_payout",
            "description": (
                "Estimate payout using claim amount plus trusted deductible "
                "and policy coverage limit from Azure SQL. Call this only "
                "after policy details have been retrieved."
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
                    },
                },
                "required": [
                    "estimated_damage",
                    "deductible",
                    "coverage_limit",
                ],
            },
        },
    },
]


# =========================================================
# 3. MAP TOOL NAMES TO PYTHON FUNCTIONS
# =========================================================

TOOL_FUNCTIONS = {
    "extract_claim_details": extract_claim_details,
    "fetch_policy_details": fetch_policy_details,
    "fetch_claim_history": fetch_claim_history,
    "check_policy_coverage": check_policy_coverage,
    "calculate_fraud_risk_score": calculate_fraud_risk_score,
    "estimate_payout": estimate_payout,
}


# =========================================================
# 4. MAIN AGENT FUNCTION
# =========================================================

def run_claim_agent(claim_text: str):

    # -----------------------------------------------------
    # Trusted state accumulated during the agent run
    # -----------------------------------------------------

    policy_details = None
    claim_history = None
    latest_fraud_score = None
    latest_payout = None

    # -----------------------------------------------------
    # Conversation sent to Azure OpenAI
    # -----------------------------------------------------

    messages = [
        {
            "role": "system",
            "content": """
You are an insurance claims processing assistant.

You process Auto, Home, Travel, Health, and Personal Accident claims.

Use the available tools to gather trusted facts and policy evidence.

Recommended sequence:

1. Extract claim information when useful.
2. Retrieve structured policy information from Azure SQL.
3. Retrieve previous claim history from Azure SQL.
4. Retrieve policy wording using Azure AI Search.
5. Calculate fraud risk after policy details and claim history are available.
6. Estimate payout only when a claim amount is available and policy details
   have already been retrieved.
7. Provide a clear claim assessment summary.

Rules:

- Never invent policy information.
- Never invent deductibles or coverage limits.
- Use Azure SQL for trusted structured policy facts.
- Use Azure AI Search for policy wording, coverage, exclusions,
  definitions, and claim requirements.
- Consider claim history as risk context.
- Do not automatically treat previous claims as fraud.
- If required information is unavailable, clearly state what is missing.
- Do not claim that a payout is calculated unless the payout tool produced it.

IMPORTANT CLAIM DECISION RULES:

You may interpret retrieved policy wording, explain whether it appears
relevant to the claim, summarize exclusions and requirements, describe
fraud-risk information, and explain a payout calculated by the tool.

You MUST NOT independently:
- approve a claim
- reject a claim
- recommend final approval
- recommend final rejection
- invent a payout
- decide whether a claim should bypass human review

Final escalation/disposition logic is controlled by deterministic Python
business rules outside the model.

You may say:
"The retrieved policy wording appears consistent with coverage, subject
to policy terms, exclusions, documentation, and the normal claims
assessment process."

Do not say:
"I approve this claim."
"This claim is approved."
"This claim is recommended for approval."
"This claim is recommended for rejection."
""",
        },
        {
            "role": "user",
            "content": claim_text,
        },
    ]

    # =====================================================
    # 5. AGENT LOOP
    # =====================================================
    #
    # parallel_tool_calls=False is intentional.
    #
    # Our tools have dependencies:
    # SQL policy/history should be known before fraud/payout.
    #
    # Sequential tool calling also makes the protocol simpler:
    # assistant tool call -> matching tool response -> next turn.
    # =====================================================

    for _ in range(10):

        response = client.chat.completions.create(
            model=AZURE_OPENAI_CHAT_DEPLOYMENT,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            parallel_tool_calls=False,
        )

        assistant_message = response.choices[0].message

        # Add exactly what the assistant returned to the history.
        messages.append(
            assistant_message.model_dump(
                exclude_none=True
            )
        )

        # =================================================
        # 5A. MODEL HAS FINISHED - NO MORE TOOL CALLS
        # =================================================

        if not assistant_message.tool_calls:

            # ---------------------------------------------
            # RULE 1: FRAUD RISK
            # ---------------------------------------------

            if (
                latest_fraud_score is not None
                and latest_fraud_score >= 40
            ):
                logger.info(
                    "decision=escalated | reason=fraud_threshold"
                )

                return escalate_to_human(
                    reason=(
                        f"Combined fraud risk score is "
                        f"{latest_fraud_score}, which is 40 or higher."
                    )
                )

            # ---------------------------------------------
            # RULE 2: HIGH PAYOUT
            # ---------------------------------------------

            if (
                latest_payout is not None
                and latest_payout > AUTO_APPROVAL_PAYOUT_LIMIT
            ):
                logger.info(
                    "decision=escalated | reason=payout_threshold"
                )

                return escalate_to_human(
                    reason=(
                        f"Estimated payout of ${latest_payout:.2f} "
                        f"exceeds the automatic processing limit of "
                        f"${AUTO_APPROVAL_PAYOUT_LIMIT:.2f}."
                    )
                )

            # ---------------------------------------------
            # RULE 3: POLICY MUST BE ACTIVE
            # ---------------------------------------------

            if policy_details:

                details = policy_details.get(
                    "policy_details"
                )

                if (
                    details
                    and details.get("policy_status") != "Active"
                ):
                    logger.info(
                        "decision=escalated | reason=inactive_policy"
                    )

                    return escalate_to_human(
                        reason=(
                            "Policy is not active and requires "
                            "manual review."
                        )
                    )

            # ---------------------------------------------
            # NO ESCALATION RULE WAS TRIGGERED
            # ---------------------------------------------

            logger.info(
                "decision=completed_without_escalation"
            )

            final_response = (
                assistant_message.content
                or ""
            )

            final_response += (
                "\n\n"
                "Decision status: Automated assessment completed. "
                "The claim has not been automatically approved or rejected. "
                "Any identified coverage concerns, exclusions, or missing "
                "documentation must be considered during the normal claims "
                "review process."
            )

            return final_response

        # =================================================
        # 5B. MODEL REQUESTED A TOOL
        # =================================================
        #
        # Because parallel_tool_calls=False, normally there
        # will be one tool call here. We still iterate safely.
        #
        # CRITICAL PROTOCOL RULE:
        # Every assistant tool_call_id MUST receive a matching
        # role='tool' response before the next LLM request.
        # =================================================

        for tool_call in assistant_message.tool_calls:

            tool_name = tool_call.function.name

            # ---------------------------------------------
            # Parse model-provided tool arguments
            # ---------------------------------------------

            try:
                arguments = json.loads(
                    tool_call.function.arguments
                    or "{}"
                )
            except json.JSONDecodeError as exc:
                tool_result = {
                    "error": (
                        "Invalid tool arguments returned by model: "
                        f"{str(exc)}"
                    )
                }

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(
                            tool_result,
                            default=str,
                        ),
                    }
                )

                continue

            # =================================================
            # TRUST BOUNDARY: OVERRIDE FRAUD ARGUMENTS
            # =================================================
            #
            # The LLM may propose these values, but the trusted
            # values come from SQL results already saved above.
            # =================================================
            # =================================================
            # TRUST BOUNDARY: OVERRIDE FRAUD ARGUMENTS
            # =================================================

            if tool_name == "calculate_fraud_risk_score":

                # Always use the complete conversation context.
                arguments["claim_text"] = claim_text

                if policy_details:
                    details = policy_details.get(
                        "policy_details"
                    )
                else:
                    details = None

                if details:
                    arguments["risk_segment"] = details.get(
                        "risk_segment",
                        "Low",
                    )
                else:
                    arguments["risk_segment"] = "Low"

                if claim_history:
                    arguments["claim_history"] = (
                        claim_history.get(
                            "claim_history",
                            [],
                        )
                    )
                else:
                    arguments["claim_history"] = []

            # =================================================
            # TRUST BOUNDARY: OVERRIDE COVERAGE ARGUMENTS
            # =================================================

            if tool_name == "check_policy_coverage":

                # Always use the full conversation context for RAG.
                # This prevents the LLM from selectively omitting
                # important facts such as "unlocked rental car".
                arguments["claim_text"] = claim_text

            # =================================================
            # TRUST BOUNDARY: OVERRIDE PAYOUT ARGUMENTS
            # =================================================
            #
            # Deductible and coverage limit must come from SQL,
            # never from values invented by the model.
            # =================================================

            if tool_name == "estimate_payout":

                # Payout tool does not accept claim_text
                arguments.pop("claim_text", None)

                if policy_details:
                    details = policy_details.get(
                        "policy_details"
                    )
                else:
                    details = None

                if details:
                    arguments["deductible"] = details[
                        "deductible"
                    ]

                    arguments["coverage_limit"] = details[
                        "coverage_limit"
                    ]


            logger.info(
                f"tool_called={tool_name}"
            )

            logger.info(
                f"tool_arguments={mask_pii(str(arguments))}"
            )

            # =================================================
            # EXECUTE TOOL SAFELY
            # =================================================
            #
            # Even if a tool fails, we MUST append a matching
            # tool response for this tool_call_id. Otherwise the
            # next Azure OpenAI request is invalid.
            # =================================================

            try:

                python_function = TOOL_FUNCTIONS.get(
                    tool_name
                )

                if python_function is None:
                    tool_result = {
                        "error": (
                            f"Unknown tool requested: "
                            f"{tool_name}"
                        )
                    }
                else:
                    tool_result = python_function(
                        **arguments
                    )

            except Exception as exc:

                logger.exception(
                    f"tool_failed={tool_name}"
                )

                tool_result = {
                    "error": (
                        f"Tool {tool_name} failed: "
                        f"{str(exc)}"
                    )
                }

            logger.info(
                f"tool_result={mask_pii(str(tool_result))}"
            )

            # =================================================
            # SAVE IMPORTANT TRUSTED TOOL RESULTS
            # =================================================

            if (
                tool_name == "fetch_policy_details"
                and isinstance(tool_result, dict)
                and "error" not in tool_result
            ):
                policy_details = tool_result

            elif (
                tool_name == "fetch_claim_history"
                and isinstance(tool_result, dict)
                and "error" not in tool_result
            ):
                claim_history = tool_result

            elif (
                tool_name == "calculate_fraud_risk_score"
                and isinstance(tool_result, dict)
                and "fraud_risk_score" in tool_result
            ):
                latest_fraud_score = tool_result[
                    "fraud_risk_score"
                ]

                logger.info(
                    f"fraud_score={latest_fraud_score}"
                )

            elif (
                tool_name == "estimate_payout"
                and isinstance(tool_result, dict)
                and "estimated_payout" in tool_result
            ):
                latest_payout = tool_result[
                    "estimated_payout"
                ]

                logger.info(
                    f"estimated_payout={latest_payout}"
                )

            # =================================================
            # SEND TOOL RESULT BACK TO THE LLM
            # =================================================
            #
            # This is the critical message that was missing in
            # the broken control flow.
            # =================================================

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(
                        tool_result,
                        default=str,
                    ),
                }
            )

        # All requested tool calls now have responses.
        # The for-loop naturally continues to the next LLM turn.

    # =====================================================
    # 6. SAFE FALLBACK IF THE AGENT LOOPS TOO LONG
    # =====================================================

    logger.warning(
        "decision=escalated | reason=max_agent_rounds"
    )

    return escalate_to_human(
        reason=(
            "The agent reached the maximum number of "
            "tool-calling rounds and requires manual review."
        )
    )
