from app.rag import retrieve_policy

query = "My car was damaged while parked. Is this covered?"

results = retrieve_policy(
    query=query,
    policy_number="POL-10234"
)

for i, result in enumerate(results, start=1):
    print(f"\nResult {i}")
    print(result)