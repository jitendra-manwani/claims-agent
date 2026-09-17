from app.agent import run_claim_agent

claim = """
My policy number is POL-50102.
I suffered an accidental injury and my treatment cost is $6000.
"""

result = run_claim_agent(claim)

print(result)