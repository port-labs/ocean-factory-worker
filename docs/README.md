# MCP and execution identity

Your agent reaches Port, and the tools connected to Port such as GitHub, through the [Port MCP server](https://docs.port.io/agent-management/port-mcp-server/overview/). It should do so as the stage's **execution identity**, not with the integration's own credentials. The template passes you that identity's token; connecting your agent to MCP is up to you.

```mermaid
sequenceDiagram
  participant Port as Port factory
  participant Integration as This integration
  participant Agent as Your agent
  participant MCP as Port MCP server

  Port->>Integration: start (with the execution identity token)
  Integration->>Agent: start a session with the token
  Agent->>MCP: tool calls as the execution identity
  Integration->>Port: progress and outcome (integration credentials)
```

| Credential | Used for | Where it comes from |
| --- | --- | --- |
| `OCEAN__PORT__CLIENT_ID` / `SECRET` | Picking up runs, catalog updates, factory reports | Your deployment |
| Execution identity token | Your agent's MCP calls | `executor_settings.execution_identity` on the stage |
| `apiToken` stage setting | Your agent platform's API | `executor_settings.config` on the stage |

`StartExecutor` reads the identity token with `get_run_access_token(run)` and passes it to your worker's `start()` as `port_token`. It is `None` when the stage has no execution identity.

## Set it up

1. In Port, create a service account with only the permissions the agent needs, and set it as the stage's `execution_identity`.
2. In `start()`, give your agent the MCP server URL and `port_token`:
   - EU: `https://mcp.port.io/v1`
   - US: `https://mcp.us.port.io/v1`
3. To give the agent GitHub tools, connect the [GitHub MCP connector](https://docs.port.io/agent-management/mcp-connectors/github-mcp-connector/) and authorize it for the same identity. The integration then needs no GitHub token.

With an execution identity, Port also tells the agent it can report the try itself through Port MCP. That is safe alongside `run()`: once a try is closed, the integration's next report is refused and the session is terminated.
