# Changelog

## 0.1.1

### Fixed
- Windows: Claude Code and Gemini CLI installed with npm are detected again (package layouts changed). A Claude package whose install script was skipped is reported as not installed.
- Claude steps that were refused an action now show `attention` instead of `complete`.
- A failed step now shows the provider's own explanation (turn limit, cost cap, login, unknown option) instead of one generic message.
- A second AgentHub on the same state directory is refused instead of marking the first one's runs as interrupted.

### Added
- `--build-command` and `--build-timeout`: Claude edit agents may run one exact build command, and AgentHub runs it before real tester agents.
- Real reviewer and tester agents receive the uncommitted Git changes.

## 0.1.0
- Initial release.
