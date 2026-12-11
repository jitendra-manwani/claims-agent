import re
import uuid   #uniquely identify each session

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel  #help with validation of incoming request data/ data types

from app.agent import run_claim_agent

from app.guardrails import (
    validate_claim_input,
    validate_agent_output,
    mask_pii,
)

from app.logging_utils import (
    logger,
    create_request_id,
    RequestTimer,
)


# =========================================================
# CREATE FASTAPI APPLICATION
# =========================================================

app = FastAPI(
    title="Claims Processing Agent",
    version="3.0"
)


# =========================================================
# IN-MEMORY SESSION STORE
# =========================================================
#
# Each session contains:
#
# 1. messages
#    Raw user conversation history
#
# 2. claim_state
#    Structured information extracted from the conversation
#
#
# Example:
#
# {
#     "abc-123": {
#         "messages": [
#             "My baggage was lost",
#             "POL-30102",
#             "The baggage was worth $1200"
#         ],
#
#         "claim_state": {
#             "policy_number": "POL-30102",
#             "incident_type": "baggage_loss",
#             "incident_description": "My baggage was lost",
#             "estimated_damage": 1200.0,
#             "missing_fields": []
#         }
#     }
# }
#
#
# IMPORTANT:
#
# This is suitable for our prototype/demo.
#
# Production:
# Redis / Cosmos DB / another persistent session store.

sessions = {}


# =========================================================
# REQUEST MODEL
# =========================================================

class ClaimRequest(BaseModel):

    # User's current message
    claim_text: str

    # Existing conversation ID.
    #
    # None means:
    # start a new conversation.
    session_id: str | None = None


# =========================================================
# HELPER: EXTRACT POLICY NUMBER
# =========================================================

def extract_policy_number(text: str):

    match = re.search(
        r"\bPOL-\d+\b",
        text,
        re.IGNORECASE,
    )

    if match:

        return (
            match
            .group(0)
            .upper()
        )

    return None


# =========================================================
# HELPER: EXTRACT ESTIMATED DAMAGE / CLAIM AMOUNT
# =========================================================

def extract_estimated_damage(text: str):

    # We deliberately look for "$".
    #
    # Example:
    #
    # "$1,200"
    #
    # becomes:
    #
    # 1200.0
    #
    # Requiring "$" also prevents us from accidentally
    # interpreting digits in POL-30102 as a claim amount.

    match = re.search(
        r"\$\s*([\d,]+(?:\.\d{1,2})?)",
        text,
    )

    if not match:

        return None

    amount_text = (
        match
        .group(1)
        .replace(",", "")
    )

    return float(
        amount_text
    )


# =========================================================
# HELPER: INFER SIMPLE INCIDENT TYPE
# =========================================================
#
# This is intentionally simple.
#
# We are NOT using the LLM to create trusted business state
# here.
#
# We only detect a few obvious categories for our demo.

def infer_incident_type(text: str):

    text_lower = text.lower()


    # -----------------------------------------------------
    # BAGGAGE
    # -----------------------------------------------------

    if (
        "baggage" in text_lower
        or "luggage" in text_lower
    ):

        if (
            "stolen" in text_lower
            or "theft" in text_lower
        ):

            return "baggage_theft"

        if (
            "lost" in text_lower
            or "loss" in text_lower
        ):

            return "baggage_loss"

        if "delay" in text_lower:

            return "baggage_delay"

        return "baggage_incident"


    # -----------------------------------------------------
    # FIRE
    # -----------------------------------------------------

    if "fire" in text_lower:

        return "fire_damage"


    # -----------------------------------------------------
    # VEHICLE COLLISION
    # -----------------------------------------------------

    if (
        "collision" in text_lower
        or "car accident" in text_lower
        or "vehicle accident" in text_lower
    ):

        return "vehicle_collision"


    # -----------------------------------------------------
    # MEDICAL / HEALTH
    # -----------------------------------------------------

    if (
        "hospital" in text_lower
        or "hospitalization" in text_lower
        or "surgery" in text_lower
    ):

        return "medical_claim"


    # -----------------------------------------------------
    # THEFT
    # -----------------------------------------------------

    if (
        "theft" in text_lower
        or "stolen" in text_lower
    ):

        return "theft"


    # Could not confidently classify it.
    return None


# =========================================================
# HELPER: EXTRACT INCIDENT DESCRIPTION
# =========================================================

def extract_incident_description(text: str):

    # Remove policy number from the message.
    #
    # Example:
    #
    # "POL-30102"
    #
    # becomes empty, therefore it is NOT considered
    # an incident description.

    cleaned_text = re.sub(
        r"\bPOL-\d+\b",
        "",
        text,
        flags=re.IGNORECASE,
    )

    cleaned_text = cleaned_text.strip()


    # Very short messages are unlikely to describe
    # what actually happened.

    if len(cleaned_text) < 5:

        return None


    # An amount-only message such as:
    #
    # "$1200"
    #
    # should not replace the incident description.

    amount_only = re.fullmatch(
        r"\$?\s*[\d,]+(?:\.\d{1,2})?",
        cleaned_text,
    )

    if amount_only:

        return None


    return cleaned_text


# =========================================================
# HELPER: UPDATE STRUCTURED CLAIM STATE
# =========================================================

def update_claim_state(
    session: dict,
    current_message: str,
):

    claim_state = session[
        "claim_state"
    ]


    # -----------------------------------------------------
    # POLICY NUMBER
    # -----------------------------------------------------

    policy_number = extract_policy_number(
        current_message
    )

    if policy_number:

        claim_state[
            "policy_number"
        ] = policy_number


    # -----------------------------------------------------
    # ESTIMATED DAMAGE
    # -----------------------------------------------------

    estimated_damage = (
        extract_estimated_damage(
            current_message
        )
    )

    if estimated_damage is not None:

        claim_state[
            "estimated_damage"
        ] = estimated_damage


    # -----------------------------------------------------
    # INCIDENT TYPE
    # -----------------------------------------------------



    incident_type = infer_incident_type(
        current_message
    )

    current_incident_type = claim_state[
        "incident_type"
    ]


    if incident_type:

        # If we do not know the incident type yet,
        # store whatever we have identified.
        if current_incident_type is None:

            claim_state[
                "incident_type"
            ] = incident_type


        # If previous state was only generic:
        #
        # baggage_incident
        #
        # and a later message gives us something more
        # specific:
        #
        # baggage_loss
        # baggage_theft
        # baggage_delay
        #
        # upgrade the state.
        elif (
            current_incident_type == "baggage_incident"
            and incident_type != "baggage_incident"
        ):

            claim_state[
                "incident_type"
            ] = incident_type


        # Otherwise keep the existing more-specific state.
        #
        # Example:
        #
        # existing:
        # baggage_loss
        #
        # new message:
        # "The baggage was worth $1,200."
        #
        # inferred from new message:
        # baggage_incident
        #
        # We DO NOT downgrade baggage_loss.

    # -----------------------------------------------------
    # INCIDENT DESCRIPTION
    # -----------------------------------------------------

    incident_description = (
        extract_incident_description(
            current_message
        )
    )

    # Keep the first useful incident description.
    #
    # Example:
    #
    # Message 1:
    # "My checked baggage was lost during my flight."
    #
    # Message 2:
    # "POL-30102"
    #
    # Message 1 remains the incident description.

    if (
        incident_description
        and not claim_state[
            "incident_description"
        ]
    ):

        claim_state[
            "incident_description"
        ] = incident_description


    # -----------------------------------------------------
    # CALCULATE CURRENT MISSING FIELDS
    # -----------------------------------------------------

    missing_fields = []


    # Policy number is mandatory before we call the agent.

    if not claim_state[
        "policy_number"
    ]:

        missing_fields.append(
            "policy_number"
        )


    # We also need some description of what happened.

    if not claim_state[
        "incident_description"
    ]:

        missing_fields.append(
            "incident_details"
        )


    # Notice:
    #
    # estimated_damage is NOT mandatory here.
    #
    # A customer may only want to ask:
    #
    # "Is this covered?"
    #
    # or:
    #
    # "What documents do I need?"
    #
    # The agent can still answer those questions without
    # knowing the monetary amount.

    claim_state[
        "missing_fields"
    ] = missing_fields


# =========================================================
# HEALTH CHECK
# =========================================================

@app.get("/health")
def health():

    return {
        "status": "ok"
    }


# =========================================================
# CLAIM ENDPOINT
# =========================================================

@app.post("/claim")
def process_claim(
    request: ClaimRequest
):

    # =====================================================
    # REQUEST-LEVEL OBSERVABILITY
    # =====================================================

    request_id = create_request_id()

    timer = RequestTimer()


    # =====================================================
    # STEP 1: GET OR CREATE SESSION
    # =====================================================

    session_id = request.session_id


    # No session ID means this is a new conversation.

    if not session_id:

        session_id = str(
            uuid.uuid4()
        )


    # Create a new session when required.

    if session_id not in sessions:

        sessions[
            session_id
        ] = {

            # Raw user conversation
            "messages": [],


            # Structured claim memory
            "claim_state": {

                "policy_number":
                    None,

                "incident_type":
                    None,

                "incident_description":
                    None,

                "estimated_damage":
                    None,

                "missing_fields":
                    [],
            }
        }


    session = sessions[
        session_id
    ]


    # =====================================================
    # STEP 2: SAVE CURRENT USER MESSAGE
    # =====================================================

    session[
        "messages"
    ].append(
        request.claim_text
    )


    # =====================================================
    # STEP 3: UPDATE STRUCTURED CLAIM STATE
    # =====================================================

    update_claim_state(
        session=session,
        current_message=request.claim_text,
    )


    claim_state = session[
        "claim_state"
    ]


    # =====================================================
    # STEP 4: LOG REQUEST
    # =====================================================

    logger.info(
        f"request_id={request_id} | "
        f"session_id={session_id} | "
        f"claim_received="
        f"{mask_pii(request.claim_text)}"
    )


    # =====================================================
    # STEP 5: HANDLE MISSING POLICY NUMBER
    # =====================================================

    if (
        "policy_number"
        in claim_state["missing_fields"]
    ):

        logger.info(
            f"request_id={request_id} | "
            f"session_id={session_id} | "
            f"status=needs_information | "
            f"missing_field=policy_number"
        )

        return {

            "session_id":
                session_id,

            "status":
                "needs_information",

            "message": (
                "Please provide your policy number in the format POL-XXXXX "
                "(for example, POL-30102)."
            ),

            "claim_state":
                claim_state,

            "missing_fields":
                claim_state[
                    "missing_fields"
                ],
        }


    # =====================================================
    # STEP 6: HANDLE MISSING INCIDENT DESCRIPTION
    # =====================================================
    #
    # This handles the opposite conversation:
    #
    # User:
    # "POL-30102"
    #
    # We know the policy but do not yet know what happened.

    if (
        "incident_details"
        in claim_state["missing_fields"]
    ):

        logger.info(
            f"request_id={request_id} | "
            f"session_id={session_id} | "
            f"status=needs_information | "
            f"missing_field=incident_details"
        )

        return {

            "session_id":
                session_id,

            "status":
                "needs_information",

            "message": (
                "Please describe what happened "
                "and what you would like to claim."
            ),

            "claim_state":
                claim_state,

            "missing_fields":
                claim_state[
                    "missing_fields"
                ],
        }


    # =====================================================
    # STEP 7: BUILD COMPLETE CONVERSATION CONTEXT
    # =====================================================

    combined_claim = "\n".join(
        session[
            "messages"
        ]
    )


    # =====================================================
    # STEP 8: INPUT GUARDRAIL
    # =====================================================
    #
    # The guardrail receives the full user conversation.
    #
    # Example:
    #
    # My checked baggage was lost during my flight.
    # POL-30102
    #
    # Therefore the existing policy-number requirement
    # continues to work.

    validation = validate_claim_input(
        combined_claim
    )


    if not validation[
        "allowed"
    ]:
        # Remove the rejected message from session memory
        session["messages"].pop()
        
        raise HTTPException(
            status_code=400,
            detail=validation[
                "reason"
            ]
        )


    # =====================================================
    # STEP 9: CALL CLAIM AGENT
    # =====================================================

    result = run_claim_agent(
        combined_claim
    )


    # =====================================================
    # STEP 10: OUTPUT GUARDRAIL
    # =====================================================

    output_validation = (
        validate_agent_output(
            result
        )
    )


    if not output_validation[
        "allowed"
    ]:

        raise HTTPException(
            status_code=500,
            detail=(
                "The generated response failed "
                "the output safety checks."
            )
        )


    # =====================================================
    # STEP 11: LOG COMPLETION
    # =====================================================

    logger.info(
        f"request_id={request_id} | "
        f"session_id={session_id} | "
        f"status=completed | "
        f"latency_seconds="
        f"{timer.elapsed_seconds()}"
    )


    # =====================================================
    # STEP 12: RETURN RESULT
    # =====================================================

    return {

        "session_id":
            session_id,

        "status":
            "completed",

        "policy_number":
            claim_state[
                "policy_number"
            ],

        # Showing this is useful during our demo.
        #
        # In a production API we might not expose
        # all internal state to the frontend.
        "claim_state":
            claim_state,

        "result":
            result,
    }