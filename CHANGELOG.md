## 0.1.0 (2026-12-14)

### Features

- Cookie-cutter Ocean factory worker: kinds `agent` / `session` mapped onto
  `_agent` / `_agent_session` (cost, tokens, model, prompt, url).
- Factory actions `start`, `heartbeat`, and `abort` (Devin create/send/terminate,
  Claude trigger/cancel). `start` is dispatch-and-return; finish is
  `POST /v1/factory/work-items/:id/report` only.
- Deterministic mock agent so CI and local runs need no paid LLM.
