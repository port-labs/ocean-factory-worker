## 0.1.0 (2026-12-14)

### Features

- Cookie-cutter Ocean **external_worker** factory executor: kinds `agent` / `session` /
  `pull_request` mapped onto `_agent` / `_agent_session` / `_pull_request`
  (`external_worker:<id>` for agents and sessions; `github:<repo>#<n>` for PRs).
- Actions `create`, `start`, and `abort` (Devin / Claude managed-agent shape).
  `start` is dispatch-and-return `{dispatched, sessionId, url}`; progress uses
  internal `report(progress=…)` (no Port heartbeat action). Finish is
  `POST /v1/factory/work-items/:id/report` with the Ocean install’s Port API
  credentials.
- Runtime upsert of factory stage `settingsSchema` on startup via
  `PUT /v1/factory/installations/:installation_id/executor` (`factory/runtime_feature_schema.py`).
- Deterministic mock agent so CI and local runs need no paid LLM.