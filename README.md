# YOH AgentHub

**A lightweight, local-first workspace for building and supervising AI agent teams.**
Claude Code · Codex CLI · Gemini CLI · offline demo mode

AgentHub adapts the principles of YOH's original project supervisor into a portable, independent application: specialist roles, bounded handoffs, one-at-a-time workflows, usage dashboards and explicit control over edits. It is not affiliated with any model vendor.

## Quick start (Windows / macOS / Linux)

Install [Python 3.11+](https://www.python.org/downloads/), then download or clone this repository. No pip dependencies, server account, API proxy or Docker required.

```sh
python agenthub.py --project .
```

To let the team compile your project, add its exact build command:

```sh
python agenthub.py --project /path/to/plugin --build-command "./gradlew build"
```

On macOS/Linux, use `python3` if needed. The browser opens on a loopback-only dashboard. For a different project, pass its directory in quotes. The default private SQLite database lives under `~/.agenthub/<project-id>/`, not in the repository.

1. Add **Plan**, **Implement**, **Review**, and **Verify** demo agents to your workflow.
2. Enter a simulated task and press **Run workflow**.
3. Watch the live console and rolling usage. Demo agents never call a model or edit files.
4. Create your own specialist, select a provider, choose a role and enter instructions.
5. Sign in to the official CLI separately, then run that agent. Model-backed execution may consume your own allowance or incur charges.

## Providers

| Provider | Install / authentication | Runtime |
|---|---|---|
| Claude Code | [Official setup](https://code.claude.com/docs/en/setup) | Headless JSON; plan mode / limited read tools by default; max turns and provider USD cap; native agent export |
| Codex | [Official CLI setup](https://developers.openai.com/codex/cli/) | JSON events; read-only or explicitly selected workspace-write sandbox |
| Gemini CLI | [Official CLI docs](https://geminicli.com/docs/) | Headless JSON; plan mode or explicitly selected auto-edit mode, if supported by your installed version |
| Demo | Included | Fully local/synthetic; no API use |

Install official clients and authenticate according to your provider's instructions. AgentHub uses installed CLI authentication; it does not collect credentials, rotate accounts, circumvent limits or silently switch providers. Availability means the executable was detected, not that sign-in or billing is verified. Windows npm installations start the installed package's own program or Node entrypoint, not string-built shell commands. If Claude Code shows as not installed after an npm install, its install script may have been skipped (npm 12+ does this by default): see Claude Code's official installation troubleshooting. If an updated CLI changes its layout or flags, the run fails closed.

### Agent creation and workflows

- Define a named agent with provider, model (optional), role, instructions, access mode, timeout and Claude-specific budget/turn limit.
- Add up to eight distinct agents and reorder them into a pipeline. The latest handoff is clipped to 6,000 characters for economy; the full task remains visible to each stage.
- Runs execute serially in the selected workspace. A failed stage skips remaining stages. No automatic retries or pushes.
- Real reviewer and tester agents receive the uncommitted Git changes (up to 20,000 characters, plus the names of new files). This includes edits you made yourself before the workflow.
- With `--build-command`, Claude edit agents may run that exact command and nothing broader, and AgentHub runs it itself before each real tester agent, then hands over the exit code and the end of the output. The default 180 s agent timeout is short for a first Gradle build; raise it for your developer agent. `--build-timeout` (600 s) applies only to builds run by AgentHub.
- Status **attention** means the step finished but Claude was refused an action or the build failed. Later stages still run and are told about it; read the log before trusting the result.
- Only one AgentHub can run per state directory, so two windows cannot edit the same project at once.
- Click **Stop** to interrupt a running process and skip queued stages.
- Claude profiles can be exported as native Markdown; inspect the file, then save it into your project's `.claude/agents/` directory and invoke it with Claude Code. AgentHub's supervisor also directly executes the role via the provider CLI, independently of native subagent registration.

### Usage / credits

The two rolling windows (5 hours and 7 days) show **local recorded usage**, not account quotas, renewal times or remaining subscription credits. Tokens use provider-reported fields, which have different cache semantics; do not sum them to estimate bills across services. Missing data remains unknown.

Claude can report an estimated USD amount in its output. AgentHub records it as reported and passes the selected per-run USD cap and max turns to Claude. The cap's precise behavior depends on your CLI version. Codex and Gemini do not report a comparable dollar cost in the supported output, so AgentHub never makes one up. Their local controls are a daily run ceiling and timeout, not hard token/dollar caps. Aborted, failed or timed-out model calls can still consume credits; the local daily run ceiling counts attempted jobs conservatively.

For a **specific existing Claude project** you may enable local history aggregation:

```sh
python agenthub.py --project /path/to/project --claude-project-dir /path/to/.claude/projects/your-exact-project-folder
```

Select the exact transcript folder yourself, never the entire home folder. AgentHub reads only the needed message usage fields, deduplicates message IDs, groups by model and main/subagent type, and includes up to 400 recent files (16 MiB tail per file). History is labelled separately to prevent double counting; no transcript content or filename is returned. Its scope is the selected local project, **not** an official account-wide quota. For vendor account usage and remote project settings use the provider's official UI.

## Design and safety

- Loopback web interface, random per-launch request key, strict Host/Origin checks and no external scripts.
- Explicit opt-in for developer/custom edit runs. No unsafe permission-bypass flags. Read-only behavior depends on the provider/client and existing CLI configuration; use only projects you trust. For write runs use a disposable Git worktree or backup. Review all diffs before committing or deploying.
- No automatic remote control bridge or live account scraping. No system-wide install; no use of your private project config in this repository.
- Runtime state can contain private task results. Never commit or share the SQLite file or transcripts. Use a distinct state directory for each workspace if overriding the default.
- See [SECURITY.md](SECURITY.md) for the threat model and disclosure guidance.

## Development

```sh
python -m unittest discover -s tests -v
node --check web/app.js  # optional, if Node is installed
```

CI runs Python tests on Windows and Ubuntu. Tests use synthetic provider output and an offline demo; real provider accounts require separate installation/authentication and can incur charges. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/README.fr.md](docs/README.fr.md).

Licensed under MIT.
