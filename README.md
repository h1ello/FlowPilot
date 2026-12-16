# FlowPilot

**Reliable AI Agent for Business Automation**

FlowPilot is a personal project exploring how an AI agent can carry out business
tasks with explicit approval for sensitive actions and measurable outcomes.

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

The hand-written loop in `flowpilot.agent.run_agent` supports allowlisted
read-only tools and returns a transcript. It stops after five turns by default.

The sample knowledge base matches Chinese and English keywords and returns
one cited passage or an empty result. A bundled Model Context Protocol (MCP)
server exposes a fictional service status board over local standard I/O.

## Review a ticket

Run `python -m flowpilot demo` to review a sample reply. The offline policy
uses the retrieved passage and local MCP status. LangGraph pauses before
delivery. Type `approve` to add the draft to a simulated outbox. All other
interactive responses reject it. Checkpoints last only for this process.
Use `--live` only to send ticket text to your configured model provider.

## Evaluate offline

Run `python -m flowpilot eval` for a JSON regression report. The six scenarios
check final status, citation, tool order, and outbox contents. A failed case
sets exit code 1. The policy and status lookup are deterministic fixtures.
These metrics describe workflow behavior, not the accuracy of a hosted model.
See the [roadmap](docs/roadmap.md) for milestones and acceptance criteria.

## Project layout

```text
src/flowpilot/       Installation check and configuration loader
src/flowpilot/llm/   Chat client, response types, and exceptions
examples/chat.py     Live customer support example
tests/               Offline client tests and smoke tests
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

## Verify offline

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

with LLMClient() as client:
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
