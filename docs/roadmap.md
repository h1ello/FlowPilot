# FlowPilot roadmap

Issue #001 establishes packaging, a CLI installation check, and development
tooling. All milestones below are planned.

| Stage | Completion criteria |
| --- | --- |
| 1. LLM client | Send a prompt through one provider interface and test timeouts and errors with a fake client. |
| 2. Hand-written agent loop | Validate tool arguments, return observations to the model, and stop on completion or a step limit. |
| 3. LangGraph and approval | Model the loop as a state graph. Pause before sensitive actions and test approval, rejection, and resume. |
| 4. RAG | Retrieve passages from sample documents and cite sources. Test questions with no supporting evidence. |
| 5. MCP | Discover and invoke an approved tool on a local test server and handle tool failures. |
| 6. Business integration | Demonstrate a support ticket workflow with sample data and approval before sending a reply. |
| 7. Agent evaluation | Run repeatable scenarios and report task success, tool selection errors, and approval violations. |
| 8. Release | Verify a clean installation, document a reproducible demo, confirm licensing with the owner, and prepare release notes. |
