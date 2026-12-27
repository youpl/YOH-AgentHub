# Architecture

```text
Local browser — keyed loopback HTTP — Python supervisor
                                  ├─ agent registry (SQLite)
                                  ├─ serial queue, timeout, cancellation
                                  ├─ Claude / Codex / Gemini CLI adapters
                                  ├─ provider output → normalized metrics
                                  └─ optional Claude transcript metadata
```

The supervisor is the single coordinator. It does not recursively spawn unbounded teams, poll the model while idle, use expensive model calls for scheduling, or try new accounts when limits are hit. It keeps short handoffs and records status. All execution is explicitly started by the local operator.

## Extension points

- `parse_agent`, `command`, `metric`: configuration and provider adaptation.
- `git_evidence`, `run_build`, `Hub._evidence`: facts collected for read-only reviewer/tester stages.
- `StateLock`: one supervisor per state directory, held by the OS.
- `Hub.submit`, `Hub._work`: ordered jobs, limits, lifecycle, persistence.
- `ClaudeTelemetry`: optional project-scoped rolling usage.
- `web/`: frontend based on the original YOH supervisor's dark palette, live console and usage windows.

Provider commands are argument arrays with stdin prompts. The app binds only to 127.0.0.1. Browser access is same-origin and authenticated with an ephemeral random key. Nothing is sent to any external service except the installed model CLI when a real job is requested.

Open limitations: CLI output is buffered until process completion, provider versions can change, remote orchestration is not supported, and provider account quota APIs are not integrated. A complete OS-level sandbox is outside the supervisor's scope. Local usage data is not billing data.
