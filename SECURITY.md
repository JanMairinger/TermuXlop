# Security policy

TermuXlop is a development preview, not a certified or independently audited security product.

- Never share real server profiles, SSH keys, tokens, logs or credentials in GitHub issues or commits.
- Keep Android/Termux and OpenSSH updated; lock the device and encrypt SSH keys with a passphrase.
- Verify a new SSH host key fingerprint through an independent trusted channel. Stop if a known host key changes unexpectedly.
- Use dedicated least-privilege SSH accounts. Docker access (including docker group membership or unrestricted sudo docker) is effectively root-equivalent on typical hosts. Do not change sudo policy to avoid prompts.
- Configuration lives in the local private config directory. It is not application-level encrypted; avoid shared storage and unencrypted backups. Same-UID programs, a compromised device and privileged users are outside this protection boundary.
- The SSH key manager uses a dedicated local agent for keys explicitly unlocked there, with a default 15-minute lifetime. It never writes to the inherited agent. Generated keys are passphrase-encrypted and are never overwritten by the app. Installation sends only the selected public key after confirmation and preserves SSH host-key verification. Key lock is not server-side revocation, and already-open connections can remain active.
- Saved application commands may execute arbitrary local programs when explicitly approved. Do not put credentials in their names or arguments. The pattern check is heuristic, not a vault or a guarantee. Existing commands containing secrets must be edited or removed; rotate exposed credentials if needed.
- Docker output filtering removes terminal control characters but does not redact secret text. Do not publish logs.
- Updates are manual. Inspect changes and verify the source before installation. No signed release or supply-chain attestation is currently provided.
- Never expose the Docker socket to the public internet.
- Report suspected vulnerabilities privately to the maintainer using GitHub private vulnerability reporting if available; do not include live credentials. If unavailable, request a private contact channel without disclosing details publicly.

The automated repository check is a heuristic for tracked files. It does not scan all history, prevent a push, or prove that no secret exists. Enable repository secret scanning/push protection and required checks separately where available.


## Secure Vault

The master passphrase is the passphrase of one encrypted OpenSSH key under
~/.ssh/termuxlop. OpenSSH handles the prompt. Only the idle setting is saved
in vault.json. Profiles reference the key path. A separate local agent signs
for enrolled profiles and closes on manual lock, inactivity or normal exit.
An abrupt process kill may leave the agent alive until the key expires
(maximum 24 hours). Processes running as the same OS user can potentially
use an unlocked agent. Do not share the key across unrelated trust domains.
