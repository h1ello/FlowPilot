## FlowPilot v0.3.0-rc.1

This prerelease includes the ticket workbench, human review, local MCP tools,
LangGraph checkpoints, evaluation fixtures and team workspaces.

- Compare BM25, local SVD vectors and hybrid rank fusion with
  `python -m flowpilot holdout --mode all`. All three tied on the small holdout.
- Review Odoo 19 sales order status and CRM stage. Send an approved draft
  to an explicitly configured Feishu group after a separate confirmation.
- Queue runs durably, apply backpressure and monitor workers with Prometheus.
- Stage two app processes on one Linux host behind Caddy with automatic TLS.

Install the attached wheel in a Python 3.11 Conda environment. Run
`python -m flowpilot serve` and open http://127.0.0.1:8000 for the offline demo.
Back up existing workspaces before upgrading.

### Validation limits

The connector tests use simulated responses. No live Odoo or Feishu tenant
was available. The recorded workload uses local offline jobs. Public DNS,
real certificates, host capacity and business delivery require staging checks.
The shared SQLite volume limits this configuration to a single host.

[Deployment guide](https://github.com/h1ello/FlowPilot/blob/v0.3.0-rc.1/docs/deployment.md)
· [Connectors](https://github.com/h1ello/FlowPilot/blob/v0.3.0-rc.1/docs/connectors.md)
· [Load sample](https://github.com/h1ello/FlowPilot/blob/v0.3.0-rc.1/docs/results/load.json)
