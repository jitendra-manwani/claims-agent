
from app.agent import run_claim_agent


claim = """
My policy number is POL-10234.

My car was damaged while parked in a shopping mall parking lot.

The estimated repair cost is $3200.
"""


result = run_claim_agent(claim)

print("\n-----------------------")
print("FINAL AGENT RESPONSE")
print("-----------------------")

print(result)