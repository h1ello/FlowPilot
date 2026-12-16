# FlowPilot roadmap

## 0.1.0 • local support workbench

| Stage | Delivered | Reproduce |
| --- | --- | --- |
| #003 Provider integration | Capped synthetic DeepSeek verification and usage metadata | [Recorded run](results/live.json) |
| #004 Workflow reliability | SQLite review checkpoints, transaction guards and a mock outbox | `tests/test_store.py` |
| #005 Retrieval | 24 Markdown articles with bilingual BM25 and citation checks | `tests/test_ranking.py` |
| #006 MCP | Local status, article and ticket-scoped record reads, reviewed escalation | `tests/test_business.py` |
| #007 Workbench | Local Chinese UI, CLI, approval history and trace view | `python -m flowpilot serve` |
| #008 Evaluation | 34 workflows and 30 retrieval queries | `python -m flowpilot eval` |
| #009 Quality | Offline Windows and Ubuntu CI, Ruff and distribution audits | `python -m pytest -q` |
| #010 Packaging | Wheel, source archive, MIT license and demonstration material | [Chinese guide](guide-zh.md) |

The [architecture](architecture.md) explains how the plain agent loop, LangGraph
and the SDK share the same tool interface. The [interview demo](interview-zh.md)
walks through an approval and a failure case.

## Future work

- Evaluate a held-out document set before considering embedding retrieval.
- Add tenant isolation, authenticated reviewers and retention controls before accepting customer data.
- Introduce durable job leases and downstream idempotency before real delivery.
- Publishing, cloud deployment and real business connectors remain outside the local demo.
