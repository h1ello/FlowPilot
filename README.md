# FlowPilot

**Reliable AI Agent for Business Automation**

FlowPilot turns a support ticket into a cited reply for human review.
The default demo runs locally without an API key. Approval writes to a
simulated outbox. An explicitly configured team reviewer can separately send
the approved text to Feishu. See [business connections](docs/connectors.md).

**v0.3.0-rc.1** adds hybrid retrieval, a durable job queue, optional business
connectors and a [Linux staging stack](docs/deployment.md) with private
Prometheus monitoring. Live enterprise tenants and public hosting still need
validation. See [prerelease notes](docs/release-0.3.0-rc.1.md).

Unreleased changes add a [single-workspace offline snapshot and
restore drill](docs/deployment.md#single-workspace-offline-restore-drill). It
checks pending-review checkpoints and local delivery receipts; the whole-team
encrypted backup and host recovery remain separate operations.

Version 0.2 adds [team review](#optional-local-team-workspace),
tenant isolation, leased dispatch, and retention controls. The single-user
demo does not require a password. Use a separate team workspace to test roles.

[中文指南](docs/guide-zh.md) · [Architecture](docs/architecture.md) ·
[Evaluation data](docs/results/offline.json) · [Interview walkthrough](docs/interview-zh.md)

![FlowPilot workbench with fictional tickets](docs/images/overview.png)

Unreleased workbench refinements make the overview, tickets, approval queue
and evaluation results easier to scan on desktop and narrow screens. The
workflow breakdown derives from actual workspace ticket states; it is not
a simulated monitoring feed. See the [mobile preview](docs/images/overview-mobile.png)
and [design and verification notes](docs/ui-design.md).

## Quick start

Run `python -m flowpilot serve` and open http://127.0.0.1:8000 after installation.
Select a sample, create a ticket, run the offline agent and review the sources.
The browser uses the same local database after restart. Only select the paid
mode for synthetic tickets you intend to send to your configured provider.

From the repository root in Conda-enabled PowerShell, run these commands for
a new environment. For an existing environment, see [installation](#install-with-conda).

```powershell
conda env create -f environment.yml
conda activate flowpilot
python -m flowpilot demo
python -m flowpilot eval
python -m flowpilot serve
```

The CLI demo reports 30 employees unable to sign in. Review the draft
against article `KB-101` and incident `INC-42` before typing `approve`.
The simulated outbox should contain one item after approval and zero after rejection.

```mermaid
flowchart LR
    T[Ticket] --> A[Agent]
    A --> R[Article search / MCP status]
    R --> A
    A --> C{Sources match?}
    C -->|No| E[Escalate]
    C -->|Yes| H{Human review}
    H -->|Approve| O[Simulated outbox]
    H -->|Reject| X[Stop]
```

## Current status

FlowPilot includes an offline installation check and a synchronous LLM client.
`LLMClient.chat()` accepts text messages with system, user, and assistant roles.
It uses the OpenAI Python SDK to send one non-streaming chat completion with
SDK retries disabled. DeepSeek is the default provider.

The returned `LLMResponse` contains the reply, the provider's model name,
the finish reason, and token usage. Missing usage is represented by `None`.
Configuration, authentication, timeout, rate limit, connection, and invalid
response errors are exposed as subclasses of `LLMError`.

## Tool calling and reference data

Set `FLOWPILOT_RETRIEVAL` to `bm25`, `vector` or `hybrid` (default).
The vector index uses local TF-IDF and truncated SVD with cosine similarity.
Hybrid retrieval combines rankings with reciprocal rank fusion. Compare
`python -m flowpilot holdout --mode all` against [the recorded run](docs/results/comparison.json).
All three modes tied on this small corpus. No hosted embeddings are used.

The hand-written loop in `flowpilot.agent.run_agent` supports allowlisted
read-only tools and returns a transcript. It stops after five turns by default.

The 24 Markdown articles use topic anchors and bilingual BM25 ranking.
`retrieve(query, k=3)` returns ranked passages. The agent uses the top
passage and escalates on missing evidence. A bundled Model Context Protocol (MCP)
server exposes knowledge search, service status, orders (`ORD-1001`, `ORD-1002`)
and accounts (`ACC-101`, `ACC-102`) over local standard I/O. Only the approval
handler can request a mock escalation reference and persist it in the outbox.

## Review a ticket

The CLI uses memory checkpoints. The local workbench stores tickets, run
traces, decisions and a simulated outbox in SQLite under `.flowpilot/`.
Use synthetic data only. Each ticket has a single run and at most one decision.

Run `python -m flowpilot demo` to review a sample reply. The offline policy
uses the retrieved passage and local MCP status. LangGraph pauses before
delivery. Type `approve` to add the draft to a simulated outbox. All other
interactive responses reject it. Checkpoints last only for this process.
Use `--live` only to send ticket text to your configured model provider.
Live mode requires a tool-capable model and interactive review. The offline
policy is deterministic. Citation checks compare source IDs and cannot verify
every claim. An operator must still check the draft.

![An interrupted login ticket with two cited sources](docs/images/review.png)

```powershell
python -m flowpilot demo --ticket "invoice request" --decision reject
python -m flowpilot demo --ticket "office furniture"
```

The first run ends in `rejected`. The second ends in `escalated` because
there is no matching article. Both leave the simulated outbox empty.

## Evaluate offline

Run `python -m flowpilot eval` for JSON or add `--format markdown` for a table.
The 34 scenarios check final status, citation, tool order, and outbox contents. A failed case
sets exit code 1. The policy and status lookup are deterministic fixtures.
These metrics describe workflow behavior, not the accuracy of a hosted model.
See the [roadmap](docs/roadmap.md) for milestones and acceptance criteria.

## Project layout

```text
src/flowpilot/       CLI, configuration, agent, support graph, MCP and evaluation
src/flowpilot/llm/   Chat client, response types, and exceptions
examples/chat.py     Live customer support example
tests/               Offline unit, workflow, MCP and CLI tests
docs/roadmap.md      Planned milestones
pyproject.toml       Packaging, dev dependencies, pytest and Ruff
environment.yml      Conda environment
.env.example         Local LLM configuration template
.gitignore           Local files excluded from Git
AGENTS.md            Coding and review guidelines
CHANGELOG.md         Unreleased changes
```

## Install with Conda

Run these commands from the repository root in a Conda-enabled PowerShell.
Conda manages Python 3.11 and pip. Pip installs the package in editable mode
with the `dev` extra for pytest and Ruff.

For a new environment, run

```powershell
conda env create -f environment.yml
conda activate flowpilot
```

If the Python 3.11 environment already exists, run

```powershell
conda activate flowpilot
python -m pip install -e ".[dev]"
```

### Optional local team workspace

Use a separate directory for a shared demo. Set a different password of at
least 12 characters for each user at the interactive prompts.

```powershell
python -m flowpilot member east amy operator --data-dir .flowpilot/team
python -m flowpilot member east ben reviewer --data-dir .flowpilot/team
python -m flowpilot serve --team --data-dir .flowpilot/team
```

The browser uses HTTP Basic on loopback. A registry automatically enables
authentication on startup. Each tenant gets separate databases. Only reviewers
may decide. Use separate browser profiles for separate identities. Running
`member` again rotates a password or changes a role within the same tenant.
Keep the demo on loopback. The browser requests asynchronous execution
with `Prefer: respond-async`. Poll the returned run ID until the status leaves
`queued` or `running`. Each tenant can queue 128 runs. Two workers per
process claim tasks from SQLite. A full queue returns HTTP 429 and a busy
process returns 503. Both provide Retry-After. Existing local synchronous
clients can omit the header.

Run `python scripts/load_test.py` for the [loopback workload](docs/results/load.json).
It checks 32 offline jobs and 640 reads in batches of 64, without TLS or
external services. These measurements do not predict production capacity.

### Recover and retain

Run `python -m flowpilot recover` to reclaim expired mock deliveries and
reconcile interrupted model runs. The app also checks on first workspace
access after startup. It never automatically repeats a paid call.
Run `python -m flowpilot prune --days 30` for a preview. With the server
stopped, repeat with `--apply` to delete eligible records. For team data
add `--data-dir .flowpilot/team --tenant east` to either command.
See [operating boundaries](docs/architecture.md) before deleting records.

## Verify offline

Run `python -m flowpilot holdout` for a separate benchmark on eight unseen
synthetic articles alongside the original 24 distractors. It uses the same
BM25 parameters and includes paraphrases and out-of-domain negatives.
The [holdout run](docs/results/holdout.json) found 14 of 16 desired articles
in the first three results and abstained on 3 of 4 unsupported queries.
These figures are separate from the original 30-query regression set.

The CI workflow runs the same checks on Windows and Ubuntu with Python 3.11.
No provider keys are needed. External graph tracing is disabled.

```powershell
python -m flowpilot
python -m pytest -v
python -m ruff check .
python -m ruff format --check .
```

The CLI prints a FlowPilot startup confirmation. These checks need no
API key. Client tests isolate environment settings and use a mock HTTP
transport so SDK requests never reach a provider.

## Configure and run the live example

For a paid, synthetic DeepSeek integration check, run `python examples/verify_live.py`.
It reserves at most six requests across runs in the same working directory,
limits each completion to 512 tokens and prints metrics without reply text.
Add `--invoice` for the shorter invoice workflow. The quota is local to this
verification script. Other opt-in live commands have separate costs.

For an editable install, copy `.env.example` to `.env` in the repository root
if you do not already have one. Set the key locally and keep the file out of
Git. Existing environment variables take precedence, including empty values.
Settings are loaded when you create a client without an explicit configuration.

| Setting | Default | Purpose |
| --- | --- | --- |
| `LLM_API_KEY` | Required | Key for the selected provider |
| `LLM_BASE_URL` | `https://api.deepseek.com` | OpenAI-compatible endpoint |
| `LLM_MODEL` | `deepseek-flash` | Model ID available to your account |
| `LLM_TIMEOUT` | `30` | Finite positive timeout in seconds |

For another provider, change the endpoint, model, and key together.
Only requests to `api.deepseek.com` include the instruction to disable thinking.
Use HTTPS for remote endpoints. HTTP is allowed only for `localhost`,
`127.0.0.1`, and `[::1]`. API paths such as `/v1` are preserved. If specified,
the port must be between 1 and 65535. Keep credentials, query strings, and
fragments out of the base URL.

Use a context manager to release the SDK connection pool even if a request
fails. You can also call `close()` explicitly more than once. If you supply
an SDK client via `client=`, you remain responsible for closing it.

```python
from flowpilot.llm.client import LLMClient

with LLMClient.live() as client:
    response = client.chat([{"role": "user", "content": "Hello"}])
    print(response.content)
```

The following command sends a fictional login incident to the configured
provider and may incur charges. Run it only when you want a live response.

```powershell
python examples/chat.py
```

The example prints the model, reply, input/output/total tokens when available,
and elapsed request time. It does not take action on customer accounts.

## Build and license

Run `python -m build` to generate a wheel and source archive under `dist/`.
See the [release notes](CHANGELOG.md) and [MIT license](LICENSE).
