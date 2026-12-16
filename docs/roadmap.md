# FlowPilot roadmap

## 0.1.0rc1 scope

The release candidate demonstrates a complete local support workflow.
The online provider path needs separate live validation.

| Stage | Implementation | How to verify |
| --- | --- | --- |
| LLM client | Synchronous OpenAI-compatible chat, sanitized errors, explicit ownership | `tests/test_llm_client.py` |
| Agent loop | Function schemas, argument checks, observations and bounded turns | `tests/test_agent.py` |
| LangGraph | Per-ticket memory checkpoints, review interrupt, approve or reject | `tests/test_support.py` |
| Retrieval | Bilingual keyword matching over three passages, source IDs and abstention | `tests/test_knowledge.py` |
| MCP | Discover and call one allowlisted tool over local stdio | `tests/test_knowledge.py` |
| Business workflow | Draft a ticket response and simulate delivery only after approval | `python -m flowpilot demo` |
| Evaluation | Compare tool order, expected outcome, citations and mock delivery | `python -m flowpilot eval` |
| Packaging | MIT license, source archive and wheel | `python -m build` |

## Limits and future work

- Verify the configured provider's model ID, tool support, and actual usage before reporting live results.
- The offline policy follows a fixed script. It is useful for regressions, not for measuring model quality.
- The knowledge base is small. New articles and representative queries are needed to assess retrieval quality.
- Review checkpoints and the mock outbox live in one process. Real delivery would need authenticated reviewers, durable storage, and idempotent writes.
- A public release, production integrations and real customer data are outside this demo.
