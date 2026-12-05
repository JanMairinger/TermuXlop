# Security policy

TermuXlop is a development preview, not a certified or independently audited security product.

- Never share real server profiles, SSH keys, tokens, logs or credentials in GitHub issues or commits.
- Keep Android/Termux and OpenSSH updated; lock the device and encrypt SSH keys with a passphrase.
- Verify a new SSH host key fingerprint through an independent trusted channel. Stop if a known host key changes unexpectedly.
- Use dedicated least-privilege SSH accounts. Docker access (including docker group membership or unrestricted sudo docker) is effectively root-equivalent on typical hosts. Do not change sudo policy to avoid prompts.
- Configuration lives in the local private config directory. It is not application-level encrypted; avoid shared storage and unencrypted backups. Same-UID programs, a compromised device and privileged users are outside this protection boundary.
- Secure Access stores passphrase-encrypted Ed25519 keys in the private home directory. The dedicated agent uses a private socket and an eight-hour key lifetime; explicit lock or normal exit stops it. Same-UID processes can potentially access its socket while unlocked; forced termination may leave keys active until expiry. Public-key installation requires explicit confirmation and normal host verification. It does not change server password or sudo policy; locking is not server-side revocation.
- Saved application commands may execute arbitrary local programs when explicitly approved. Do not put credentials in their names or arguments. The pattern check is heuristic, not a vault or a guarantee. Existing commands containing secrets must be edited or removed; rotate exposed credentials if needed.
- Docker output filtering removes terminal control characters but does not redact secret text. Do not publish logs.
- Updates are manual. Inspect changes and verify the source before installation. No signed release or supply-chain attestation is currently provided.
- Never expose the Docker socket to the public internet.
- Report suspected vulnerabilities privately to the maintainer using GitHub private vulnerability reporting if available; do not include live credentials. If unavailable, request a private contact channel without disclosing details publicly.

The automated repository check is a heuristic for tracked files. It does not scan all history, prevent a push, or prove that no secret exists. Enable repository secret scanning/push protection and required checks separately where available.
