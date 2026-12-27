# Run the example factory line

This guide takes you from a clone of this repository to a finished work item in Port's software factory: run the integration on Docker, create the example line in [`line.json`](line.json), and file a work item on it. The built-in mock agent does the work, so you don't need an agent platform or an LLM yet.

```mermaid
flowchart LR
  item([Work item]) --> implement[Implement<br/>external worker]
  implement --> review[Review<br/>external worker]
  review --> approval{Admin approves?}
  approval -->|yes| done([Done])
  approval -->|no| implement
```

## Before you start

- Docker with [Compose](https://docs.docker.com/compose/), plus `curl` and [`jq`](https://jqlang.org).
- A Port organization with the software factory and custom executors enabled. Ask Port to enable `FACTORY_CUSTOM_EXECUTORS`.
- The Admin role in Port, and your organization's [client ID and secret](https://docs.port.io/platform-administration/secrets-management/port-secrets/).

Run every command from the repository root.

## 1. Configure

```bash
cp .env.example .env
```

In `.env`, set:

| Variable | Value |
| --- | --- |
| `OCEAN__PORT__CLIENT_ID`, `OCEAN__PORT__CLIENT_SECRET` | Your organization credentials. |
| `OCEAN__PORT__BASE_URL` | `https://api.port.io` (EU) or `https://api.us.port.io` (US). |
| `OCEAN__INTEGRATION__IDENTIFIER` | Keep `acme-agents`, or choose your own and use it as `installation_id` in [`line.json`](line.json). |

Keep the other values as they are. `.env` holds your credentials, so don't commit it.

## 2. Run the integration

Build the image and start it with Docker Compose:

```bash
docker compose up -d --build
```

To run an image that your repository's CI already published instead of building one (run `docker login ghcr.io` first if the package is private):

```bash
IMAGE=ghcr.io/<owner>/<repository>:latest docker compose up -d --no-build --pull always
```

<details>
<summary>Without Compose</summary>

```bash
docker build -t ocean-factory-worker .
docker run -d --name factory-worker --env-file .env -p 8000:8000 --restart unless-stopped ocean-factory-worker
```

Use `docker logs -f factory-worker` wherever this guide uses `docker compose logs -f`.

</details>

## 3. Check that it started

```bash
curl -i http://localhost:8000/health/live   # 200 once the integration is up
docker compose logs -f
```

You don't create the integration in Port by hand. On its first start, Ocean creates it with your `OCEAN__INTEGRATION__IDENTIFIER`, and it appears on the [Data sources](https://app.port.io/settings/data-sources) page. It also publishes its definitions, which tell Port that this integration can run factory stages. Look for this line in the log:

```text
Synced integration definitions: ...
```

Ocean also logs that it could not connect to Redis. That's expected without Redis: it falls back to a local rate limiter.

Then confirm that Port lists the integration as a factory worker. The first command loads `.env` into your shell, and the second gets an API token. The next steps use both:

```bash
set -a; . ./.env; set +a
TOKEN=$(curl -s -X POST "$OCEAN__PORT__BASE_URL/v1/auth/access_token" \
  -H 'Content-Type: application/json' \
  -d "{\"clientId\":\"$OCEAN__PORT__CLIENT_ID\",\"clientSecret\":\"$OCEAN__PORT__CLIENT_SECRET\"}" | jq -r .accessToken)

curl -s "$OCEAN__PORT__BASE_URL/v1/factory/executor-installations" \
  -H "Authorization: Bearer $TOKEN" | jq '.installations[] | {installationId, title}'
```

The list should include `acme-agents`.

## 4. Create the secret for `apiToken`

The example line sets `apiToken` to `MY_AGENT_PLATFORM_TOKEN`. That is the name of a [Port organization secret](https://docs.port.io/platform-administration/secrets-management/port-secrets/), so create the secret before any stage runs. The mock agent accepts any value:

```bash
curl -s -X POST "$OCEAN__PORT__BASE_URL/v1/organization/secrets" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"secretName":"MY_AGENT_PLATFORM_TOKEN","secretValue":"replace-me"}' | jq
```

You can also add it in Port: open [Credentials](https://app.port.io/organization/home?openModal=credentials), choose the **Secrets** tab and select **+ Secret**.

## 5. Create the factory line

```bash
curl -s -X POST "$OCEAN__PORT__BASE_URL/v1/factory/lines" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d @examples/factory-line/line.json | jq 'del(.line)'
```

The response should have `"ok": true`. Each stage in [`line.json`](line.json) is wired to this integration like this:

| Field | Meaning |
| --- | --- |
| `executor` | `external_worker`: an integration does the work. |
| `executor_settings.installation_id` | Which integration. It matches `OCEAN__INTEGRATION__IDENTIFIER`. |
| `executor_settings.config.agentId` | The agent that runs the stage. `example-worker` is the mock. |
| `executor_settings.config.model` | The model the agent uses. The two stages differ to show that each stage has its own settings. |
| `executor_settings.config.apiToken` | The **name** of the secret with your agent platform's token. Never put the token itself here. |
| `instructions` | What the agent is asked to do. `{{ }}` inserts values from the work item. |
| `checkpoints` | What must be true to finish the stage: `implement` must report `pr_url`, and `review` needs an admin's approval. |

To change the line after you created it, edit `line.json` and send it again:

```bash
jq 'del(.identifier)' examples/factory-line/line.json |
  curl -s -X PUT "$OCEAN__PORT__BASE_URL/v1/factory/lines/example-factory-line" \
    -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d @- | jq 'del(.line)'
```

## 6. Run a work item

Create one with **+ Work item** in the [software factory](https://app.port.io/factory/my-work), or with the API:

```bash
ID=$(curl -s -X POST "$OCEAN__PORT__BASE_URL/v1/factory/work-items" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"line":"example-factory-line","title":"Fix the login redirect"}' | jq -r .workItem.identifier)

echo "https://app.port.io/_factory_work_itemEntity?identifier=$ID"
```

US organizations use `app.us.port.io` for this and the other app links.

Follow it in the integration's log, on the work item page, or with the API:

```bash
curl -s "$OCEAN__PORT__BASE_URL/v1/factory/work-items/$ID" -H "Authorization: Bearer $TOKEN" |
  jq '{state: .workItem.state, stage: .workItem.stage, runs: [.stageRuns[] | {stage, try, outcome}]}'
```

What happens:

1. `implement` runs on your integration. The mock agent reports success with the placeholder pull request `https://github.com/example/repo/pull/1`.
2. `review` runs the same way, then waits: the work item's state is `awaiting_input`.
3. Approve it on the work item page, and the work item is `done`. Reject it, and it goes back to `implement`.

The catalog also has the **Example factory worker** agent, its sessions and the pull request.

## Troubleshooting

| What you see | What to do |
| --- | --- |
| The log says `Skipping integration definitions sync (FACTORY_CUSTOM_EXECUTORS is disabled)` | Ask Port to enable the feature, then run `docker compose restart`. |
| The log says `Failed to sync integration definitions` | The rest of the line gives Port's reason. |
| Creating the line fails with `is not a factory-capable integration installation` | `installation_id` must equal `OCEAN__INTEGRATION__IDENTIFIER`, and step 3 must list it. |
| Creating the line fails with `Only admins can set or change a stage's secrets` | Use your organization credentials, or ask an admin to create the line. |
| A try fails with `Org secret MY_AGENT_PLATFORM_TOKEN was not found` | Create the secret (step 4), then retry the work item. |
| A stage stays `running` | Check that the container is up and `OCEAN__ACTIONS_PROCESSOR__ENABLED=true`, then read the log. |

Stop the integration with `docker compose down`.

## Make it yours

Connect your agent platform in [`factory/worker.py`](../../factory/worker.py) and add stage settings in [`factory/inputs.py`](../../factory/inputs.py); see [Connect your agent platform](../../README.md#connect-your-agent-platform). Then set your own `agentId` and `model` in `line.json`, and change the instructions and checkpoints to match your process. The [factory line docs](https://docs.port.io/factory-lines/overview) cover everything a line can do.
