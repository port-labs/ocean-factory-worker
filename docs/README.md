# Factory worker integration docs

## MCP and execution identity

Port connects your agent to **Port MCP** and **GitHub MCP** (or other MCP servers) using the **execution identity** of whoever triggered the factory stage — not the Ocean installation’s org token. Port does not auto-wire MCP for customers; you configure both sides.

### How it fits together

```mermaid
sequenceDiagram
  participant Port as Port factory
  participant Ocean as Ocean integration (external worker)
  participant Agent as Your agent runtime
  participant MCP as Port MCP / GitHub MCP

  Port->>Ocean: start (factory.task/v1 + execution_identity)
  Ocean->>Agent: start session (you implement)
  Note over Agent: Agent receives MCP URL + bearer<br/>scoped to execution identity
  Agent->>MCP: tool calls as the actor / service account
  Agent->>Port: POST .../report (per-try JWT only)
```

Three separate credentials:

| Credential | Used for | Who configures it |
| --- | --- | --- |
| Ocean install (`OCEAN__PORT__CLIENT_ID` / `SECRET`) | Claim action runs, upsert `_agent` / `_agent_session` | You, in the cluster / `.env` |
| **Execution identity** (optional service account on the stage) | Mint a short-lived Port API token for the **agent** to call Port MCP / GitHub MCP | You, on the factory stage `executor_settings.execution_identity` |
| **Report JWT** on `task.report.token` | `POST /v1/factory/work-items/:id/report` for this try only | Port factory (planned in Port P5); cookie-cutter tests use a mock token |

The Ocean org token must **not** be used for factory reports or as the agent’s MCP bearer. Devin and Claude managed-agents inject `MCP_PORT_TOKEN` from the workflow node’s execution identity; custom `external_worker` installs should follow the same pattern when you add MCP to your agent.

### What you must configure

1. **Ocean integration** — Self-hosted install with `OCEAN__ACTIONS_PROCESSOR__ENABLED=true`, `OCEAN__INTEGRATION__IDENTIFIER` matching the factory stage `installation_id`, and resync mapping for `_agent` / `_agent_session` (see `.port/resources/port-app-config.yml`).

2. **Factory stage** — `executor: external_worker`, `executor_settings.installation_id`, optional `config` (validated against your feature schema `settingsSchema`), and optional `execution_identity` referencing a Port service account.

3. **Execution identity service account** — Create in Port with the minimum scopes your agent needs (catalog read, GitHub via Port’s GitHub MCP integration, etc.). Assign it on the stage when you want the agent to act as that principal.

4. **Port MCP** — Enable Port MCP for the org and ensure the service account (or user, for actor identity) may use it. EU: `https://mcp.eu.port.io`, US: `https://mcp.us.port.io` (see Port docs for your region).

5. **GitHub MCP** — Install and authorize Port’s GitHub integration / MCP for the same execution identity your agent will use. The agent receives GitHub MCP through Port; you do not paste a PAT into the Ocean install.

6. **Your agent runtime** — Pass MCP server URLs and the **minted** bearer into the agent (env, `mcpServers`, or vendor-specific secrets). The cookie-cutter mock does not call MCP; copy `integrations/devin/actions/port_mcp_utils.py` or Cursor/Claude `enablePortMcp` behavior when you implement a real agent.

7. **Golden path for `create`** — Optional `agentGoldenPathIdentifier` on the install points at a self-service action that provisions an agent and returns `agentId` in the run output. Wire that action to your real provisioning flow.

Port cannot complete steps 4–6 for you from the Ocean side alone; they require org-level MCP and GitHub setup plus explicit injection into the agent process.

### Factory executor feature schema

| Mechanism | What this repo does |
| --- | --- |
| `.port/spec.json` → `factoryExecutor` | **Yes** — declarative feature schema bundled with the integration spec (`settingsSchema`, `actions.start` / `actions.abort`, `continueOn`, …). |
| Runtime upsert on the install | **No** — nothing in `main.py` calls Port to register the feature schema when the worker starts. |

When you **do** push the feature schema to a live installation (for example a fork that builds `settingsSchema` dynamically), use Port’s upsert endpoint:

```http
POST /v1/integration/:integration_id/runtime-feature-schema/factory-executor/:identifier
```

- `:integration_id` — the Ocean installation id (`OCEAN__INTEGRATION__IDENTIFIER`).
- `:identifier` — a stable executor slug you choose (often the integration’s `defaultInstallationId`).
- Body — the `factoryExecutor` JSON (same fields as in `.port/spec.json`).

Do **not** use `PUT` on that path. **POST** replaces the old PUT behavior and **upserts**, so registering again when the schema already exists does not fail.

Authenticate with the same Port credentials as the Ocean install (`OCEAN__PORT__CLIENT_ID` / `SECRET`), not the factory per-try report JWT.

### Related material

- Port proposal: [custom factory executors](https://github.com/port-labs/Port/pull/25529)
- Live status: `factory/examples/polling_live_status.py` (default) and `factory/examples/webhook_live_status.py` (optional)
- Cookie-cutter skill: `.cursor/skills/factory-worker/SKILL.md`