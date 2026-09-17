from app.rag import retrieve_policy


query = "My checked baggage was lost during my flight."

results = retrieve_policy(
    query=query,
    policy_number="POL-30102"
)


for i, result in enumerate(results, start=1):

    print(f"\nResult {i}")
    print("Policy:", result["policy_number"])
    print("Policyholder:", result["policyholder"])
    print("Insurance Type:", result["insurance_type"])
    print("Section:", result["section"])
    print("Content:")
    print(result["content"])