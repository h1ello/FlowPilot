# FlowPilot

**Reliable AI Agent for Business Automation**

FlowPilot is a personal project exploring how an AI agent can carry out business
tasks with explicit approval for sensitive actions and measurable outcomes.

## Current status

Issue #001 provides an installable Python package, a command-line installation
check, smoke tests, and Ruff configuration. The CLI prints a confirmation and
exits. It needs no API key and makes no network calls.

## Planned capabilities

Start with a small LLM client and a hand-written agent loop with tool calling.
Then explore LangGraph for workflow state and human approval, retrieval-augmented
generation (RAG) for grounded answers, and Model Context Protocol (MCP) for tool
integration. A business workflow and an evaluation suite will follow.
See the [roadmap](docs/roadmap.md) for milestones and acceptance criteria.

## Project layout

```text
src/flowpilot/       Python package and module entry point
tests/               Smoke tests
docs/roadmap.md      Planned milestones
pyproject.toml       Packaging, dev dependencies, pytest and Ruff
environment.yml      Conda environment
.env.example         Placeholder settings for future integrations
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

## Run and verify

```powershell
python -m flowpilot
python -m pytest
python -m ruff check .
python -m ruff format --check .
```

The expected CLI output is `FlowPilot is installed.` The smoke tests check
the package import and run the CLI in a separate Python process.
