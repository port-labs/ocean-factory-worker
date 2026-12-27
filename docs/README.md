# MCP and execution identity

Your agent reaches Port MCP, and GitHub MCP through Port, as the **execution identity** of the factory stage. It should not use the installation's org credentials for that. Port does not wire MCP into your agent; you configure both sides.

```mermaid
sequenceDiagram
  participant Port as Port factory
  participant Ocean as This integration
  participant Agent as Your agent
  participant MCP as Port MCP / GitHub MCP

  Port->>Ocean: start (prompt, settings, task, encrypted identity token)
  Ocean->>Agent: start session with the decrypted token
  Agent->>MCP: tool calls as the execution identity
  Ocean->>Port: report progress and outcome (installation credentials)
```

| Credential | Used for | Where it comes from |
| --- | --- | --- |
| Installation (`OCEAN__PORT__CLIENT_ID` / `SECRET`) | Claiming runs, catalog upserts, factory reports | Your deployment |
| Execution identity token | Your agent's MCP calls | `executor_settings.execution_identity` on the stage |
| `apiToken` stage setting | Your agent platform's API | `executor_settings.config` on the stage |

`StartExecutor` reads the identity token with `get_run_access_token(run)` and passes it to your worker's `start()` as `port_token`. It is `None` when the stage has no execution identity. The `actor` and `service_account` identity types are allowed (`ACTION_EXECUTION_IDENTITIES`).

## Set it up

1. Deploy the integration with `OCEAN__ACTIONS_PROCESSOR__ENABLED=true` and an `OCEAN__INTEGRATION__IDENTIFIER` that matches the stage's `installation_id`.
2. To run the agent as a service account, create one in Port with the smallest scopes it needs and set it as the stage's `execution_identity`.
3. Enable Port MCP for your org and let that identity use it: `https://mcp.eu.port.io` (EU) or `https://mcp.us.port.io` (US).
4. Authorize Port's GitHub integration for the same identity. The agent gets GitHub through Port MCP, so the installation needs no GitHub token.
5. In `start()`, pass the MCP server URL and `port_token` to your agent. The mock worker does not call MCP.
6. Optionally, set `agentGoldenPathIdentifier` to a self-service action that provisions an agent and returns `agentId` in its run output.

## Related

- [Port Ocean](https://github.com/port-labs/ocean), which defines `FactoryExecutor` and syncs it to Port
- [Factory worker skill](../.cursor/skills/factory-worker/SKILL.md)
