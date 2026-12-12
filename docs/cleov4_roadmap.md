# Cleo v4 — Enterprise Claims Analyst Copilot

Base: `feature/claims-agent-v3`; upgrade branch: `feature/claims-analyst-copilot`.

## Objective
Build an internal, analyst-facing, end-to-end insurance claims application on FastAPI, Streamlit, Azure SQL, Azure AI Search and Azure OpenAI. The model assists analysts; only authorized humans make final claim decisions.

## Delivery stages
1. **Secure foundation**: isolated branch, safe Docker context, typed/structured claim dossier, unit tests.
2. **Identity & authorization**: Microsoft Entra ID sign-in, FastAPI access-token validation, roles (analyst, investigator, manager, admin, auditor), per-claim assignment checks, denial by default, security tests.
3. **Data protection**: tenant/team/claim scoped Azure SQL RLS with trusted connection context and secure query handling; equivalent document access filtering for Azure AI Search and claim-scoped cache keys. Test cross-user and cross-tenant access.
4. **Claim intelligence**: incident timeline; claimant reports vs third-party allegations vs verified evidence; policy corrections; provenance; versioning and invalidation; durable state store.
5. **Orchestration**: route based on current analyst question and changed facts; reuse previously verified SQL/RAG results; deterministic fraud and payout functions; focused answer or explicit manager summary; no autonomous approval or rejection.
6. **Observability**: request/trace IDs, spans around SQL, Search, LLM and business tools; logs without secrets/PII; metrics (latency, errors, tool calls, cache hit rate, retrieval relevance); separately protected audit records.
7. **FinOps**: actual token counts, estimated costs by claim/team/model, budget alerts and application-side caps, unnecessary-call and cache savings, reconciliation with Azure costs.
8. **Analyst UI and operations**: authenticated work queue; claim and incident panels; coverage clauses with citations; fraud/financial panels; analyst chat; action history; CI/CD, deployment, secrets management, automated regression tests.

## Security invariants
- Never trust an analyst ID, role, policy number or claim ID merely because it is in a browser request or an LLM tool call.
- Validate identity and authorize every relevant FastAPI operation before fetching claim data or loading cached state.
- Enforce Azure SQL row-level security from trusted, verified application context. SQL RLS does not automatically secure search results, logs, cache, or object storage.
- Segregate analyst-facing internal fraud signals from customer-facing content.
- Preserve previous account statements and their sources, but do not promote allegations into verified findings.
- Do not expose API keys, Azure connection strings or unredacted customer details in Docker images, logs, telemetry or Git.

## Evaluation gates
- Unauthorized requests get 401/403; out-of-scope claim and RAG requests return no data.
- Correcting `POL-12345` to `POL- 10234` stores `POL-10234`, invalidating all previous-policy results.
- Changing the repair estimate from $3,200 to $4,000 changes payout from $2,700 to $3,500 without unnecessary Search retrieval.
- An unverified illegal-racing allegation creates a second, sourced incident account; it does not overwrite the parked-vehicle report as if proven.
- A question like "What is the deductible?" receives a focused answer.
- A request for secrets is blocked before LLM/tool execution.
- Every material coverage conclusion has traceable policy evidence; every model request has trace/usage and cost records.

## Scope of first commit
`.dockerignore`, `app/state.py`, `tests/test_state.py`, this roadmap. These are an isolated foundation; the existing app is *not yet* wired to use the new state module.
