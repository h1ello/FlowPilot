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

## 0.2.0 • reliability and team review

| Stage | Delivered | Reproduce |
| --- | --- | --- |
| #011 Independent retrieval test | 8 new articles, 24 distractors, 20 labeled queries | [Ranked results](results/holdout.json) |
| #012 Team workspaces | Tenant-specific databases, local authentication, reviewer-only decisions and attribution | [Team walkthrough](guide-zh.md#团队模式) |
| #013 Retention | Per-workspace age cutoff, preview, checkpoint deletion and receipt minimization | `tests/test_retention.py` |
| #013 Recovery | Durable leases, stale worker rejection and duplicate-safe simulated delivery | `tests/test_delivery.py` |

## 0.3.0-rc.1 • enterprise staging

| Stage | Delivered | Reproduce |
| --- | --- | --- |
| Retrieval | Local SVD vectors, BM25 and hybrid rank fusion | [Comparison](results/comparison.json) |
| Connectors | Odoo 19 sales and CRM reads, confirmed Feishu delivery | [Mocked contracts and tenant setup](connectors.md) |
| Concurrency | Persistent queues, worker claims, saturation limits | [Offline load sample](results/load.json) |
| Operations | Two processes, Caddy, Prometheus, alert rules | [Staging runbook](deployment.md) |

Outstanding acceptance work includes live sandbox tenants, DNS and TLS on
the target host, restore drills, on-call routing and workload-specific
capacity testing. Compare retrievers on a larger blind set before claiming
a quality improvement.

## Unreleased • recovery drill

| Stage | Delivered | Reproduce |
| --- | --- | --- |
| Offline snapshot | Single-workspace database backup, manifest verification and isolated restore | `tests/test_snapshot.py` |

Whole-team backup and recovery on the target host remain outstanding.
