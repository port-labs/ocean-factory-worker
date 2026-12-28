# Changelog

## Unreleased

- CI no longer publishes Docker images to GHCR; build and push from your fork instead.

## 0.1.0

- Run Port software factory stages on your own agent platform, on the Ocean 1.0.0 Factory Executor SDK.
- `start`, `abort` and `create` actions, with optional agent creation through a self-service action.
- Stage settings `agentId`, `model` and the sensitive `apiToken`.
- Agents, sessions and pull requests in the Port catalog, with live status from resyncs or webhooks.
- Mock agent, so tests and local runs need no paid LLM.
- Example factory line, `docker-compose.yml` and a step-by-step guide in `examples/factory-line`, including creating a Port organization secret for the sensitive `apiToken` stage setting.
