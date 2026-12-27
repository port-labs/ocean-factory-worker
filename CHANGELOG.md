## 0.1.0 (2026-12-27)

### Features

- Cookie-cutter Port Software Factory executor on the Ocean 1.0.0 Factory Executor SDK.
- Actions `create`, `start` and `abort`, published to Port with the factory executor
  definition on startup.
- Stage settings `agentId`, `model` and the sensitive `apiToken`.
- Kinds `agent`, `session` and `pull_request` mapped onto `_agent`, `_agent_session`
  and `_pull_request`.
- Progress and outcome reports to the factory, and polling and webhook live-status examples.
- Deterministic mock agent, so CI and local runs need no paid LLM.
