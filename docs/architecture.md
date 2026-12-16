# Architecture and operating boundaries

## Components

```mermaid
flowchart LR
  Browser --> API[FastAPI on loopback]
  API --> Store[Ticket store]
  Store --> Graph[LangGraph]
  CLI --> Graph
  Graph --> Step[Bounded agent step]
  Loop[Plain Python loop] --> Step
  Step --> Model[Offline policy or OpenAI SDK]
  Step --> KB[Local BM25 index]
  Step --> MCP[Local stdio MCP]
  Graph --> Checkpoints[(Checkpoint database)]
  Store --> Ledger[(Business database)]
  API --> Cases[Offline evaluation]
  Cases --> Graph
```

The CLI and workbench use the same function-call validator. Every function accepts
one named string. Only registered reads enter the model's tool schema. The third
identical request stops the loop. One turn accepts at most four tool calls.

The workbench uses in-process article search to avoid a subprocess per search.
The same search is discoverable through MCP. Incident, account and order reads
run on a fresh local MCP child with a 20-second timeout. A separate scoped
MCP invocation returns an escalation reference after an operator requests it.
Only the application can persist that mock action. No remote writes occur.

## Approval state

```mermaid
stateDiagram-v2
  [*] --> new
  new --> running
  running --> running: tool observations
  running --> pending: supported draft
  running --> escalated: insufficient evidence
  running --> limit: exhausted budget
  running --> failed: exception
  pending --> sent: approve
  pending --> rejected: reject
  pending --> escalated: manual escalation
```

Review is a separate LangGraph node. A resume does not regenerate the draft.
The CLI uses an in-memory saver. The workbench resumes the same run ID in a
SQLite saver and rechecks the draft before recording the result. The manual
escalation path rejects delivery in the graph and writes an escalation in the
application ledger. A missing source triggers handoff without a write.

## SQLite relationships

```mermaid
erDiagram
  TICKETS ||--o| RUNS : starts
  RUNS ||--o| DECISIONS : receives
  RUNS ||--o| OUTBOX : queues
  RUNS ||--o{ CHECKPOINTS : resumes
  TICKETS { int id PK }
  RUNS { string id PK }
  DECISIONS { string run PK }
  OUTBOX { string run PK }
  CHECKPOINTS { string thread_id }
  EVALUATIONS { int id PK }
```

Run IDs are checkpoint thread IDs. The graph and business databases are separate.
An immediate SQLite transaction serializes approval, status updates and outbox
insertion. Unique run keys prevent duplicate decisions and deliveries. A graph
resume can complete before the ledger transaction commits. Retrying the same
decision can reconcile a matching completed checkpoint. The databases do not
provide a distributed transaction. Real delivery needs durable dispatch,
authenticated reviewers and downstream idempotency keys.

## HTTP boundary

The browser sends its page token as `X-CSRF-Token` with matching Origin for
every POST. Only loopback hosts are accepted. This does not authenticate users.

| Method | Endpoint | Input or result |
| --- | --- | --- |
| GET / POST | /api/tickets | List tickets or create with `body` |
| GET | /api/tickets/{id} | One ticket and run status |
| POST | /api/tickets/{id}/run | `mode` defaults to offline. Live requires `confirm_cost: true` |
| GET | /api/runs/{id} | Draft, trace, usage, timing, status and review |
| POST | /api/runs/{id}/decision | `action` is approve, reject or escalate |
| POST / GET | /api/evaluations and /api/evaluations/{id} | Run or retrieve a fixture report |
| GET | /api/metrics | Latest evaluation ID and aggregate run metrics |

## Measurement

Each retrieval label has one expected document. Recall@3 and reciprocal rank
use the first three results on 25 answerable queries. Five additional queries
measure abstention. The tiny corpus uses explicit topic anchors, Chinese
character bigrams and English words. The scores do not establish generalization
to unfamiliar vocabulary. An ID match does not guarantee factual entailment.

The 34 workflow cases use a deterministic policy and in-process fixtures.
Success requires expected status, source, tool sequence and delivery contents.
The tests separately exercise the actual stdio transport. Successful live calls
record provider usage, elapsed milliseconds and finish reasons. Missing usage is
reported as unavailable. No hidden model reasoning is stored.
