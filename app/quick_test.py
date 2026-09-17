from app.agent import run_claim_agent

claim = """
My policy number is POL-20201.
There was a fire in my kitchen and the estimated repair cost is $18000.
"""

result = run_claim_agent(claim)

print(result)