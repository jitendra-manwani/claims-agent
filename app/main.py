from fastapi import FastAPI
from pydantic import BaseModel

from app.agent import run_claim_agent


app = FastAPI(
    title="Claims Processing Agent",
    version="1.0"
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
    result = run_claim_agent(
        request.claim_text
    )

    return {
        "result": result
    }