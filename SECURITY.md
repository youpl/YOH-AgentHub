# Security

AgentHub is designed for local single-user operation. Do not expose its loopback server via a reverse proxy or shared port. Do not run it as administrator/root. Keep the generated local launch URL private.

No provider credentials are stored or requested. The installed model CLI may obtain credentials from its normal local account configuration or your environment. It may read project content and send relevant context to its provider when you start a live job. Only run it in a trusted, limited workspace; never use a directory containing private keys, production secrets, or unrelated personal files. Review the vendor CLI's own permissions and policies. Prompt instructions are not an OS security boundary.

Local state and provider logs may contain private outputs. Do not upload them. Use a dedicated test checkout and review generated edits. There is no automatic commit, push or deployment.

Please report vulnerabilities privately through GitHub's private vulnerability reporting if enabled for the repository. If that is unavailable, contact the repository maintainer through an established private channel. Never include API keys, real transcripts or unrelated personal information in public issues.
