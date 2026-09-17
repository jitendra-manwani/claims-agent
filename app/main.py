from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app.agent import run_claim_agent
from app.guardrails import (
    validate_claim_input,
    validate_agent_output,
    mask_pii,
)

app = FastAPI(
    title="Claims Processing Agent",
    version="2.0"
)

from app.logging_utils import (
    logger,
    create_request_id,
    RequestTimer,
)

class ClaimRequest(BaseModel):
    claim_text: str


@app.get("/health")
def health():
    return {
        "status": "ok"
    }


@app.post("/claim")
def process_claim(request: ClaimRequest):
    request_id = create_request_id()
    timer = RequestTimer()

    logger.info(
        f"request_id={request_id} | "
        f"claim_received={mask_pii(request.claim_text)}"
    )

    # -----------------------------------------
    # INPUT GUARDRAIL
    # -----------------------------------------

    validation = validate_claim_input(
        request.claim_text
    )

    if not validation["allowed"]:

        raise HTTPException(
            status_code=400,
            detail=validation["reason"]
        )


    # -----------------------------------------
    # ONLY VALID CLAIMS REACH THE AGENT
    # -----------------------------------------

    result = run_claim_agent(
        request.claim_text
    )
    # -----------------------------------------
    # OUTPUT GUARDRAIL
    # -----------------------------------------

    output_validation = validate_agent_output(
        result
    )

    if not output_validation["allowed"]:

        raise HTTPException(
            status_code=500,
            detail=(
                "The generated response failed "
                "the output safety checks."
            )
        )

    logger.info(
        f"request_id={request_id} | "
        f"status=completed | "
        f"latency_seconds={timer.elapsed_seconds()}"
    )
    return {
        "result": result
}
