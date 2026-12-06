#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Run from a TermuXlop checkout on a disposable GitHub-hosted Ubuntu runner:
#   bash scripts/gitea-live.sh
# Requires working Docker, curl, ssh/sshd, Git, Python, and runner sudo.
# Loopback only; do not run on a shared or production server.
set -Eeuo pipefail
umask 077
test -f termuxlop/infra_memory.py
for tool in docker curl ssh ssh-keygen sudo python3; do command -v "$tool" >/dev/null; done
test -x /usr/sbin/sshd
sudo -n true
dir=$(mktemp -d)
container="termuxlop-gitea-${GITHUB_RUN_ID:-local}-$$"
image=docker.gitea.com/gitea:1.25.5
cleanup() {
  result=$?
  trap - EXIT
  if [ "$result" -ne 0 ]; then
    docker logs --tail 50 "$container" >&2 || :
    if [ -f "$dir/sshd.log" ]; then tail -50 "$dir/sshd.log" >&2; fi
  fi
  if [ -s "$dir/sshd.pid" ]; then sudo -n kill "$(cat "$dir/sshd.pid")" || :; fi
  docker rm -fv "$container" >/dev/null 2>&1 || :
  rm -rf -- "$dir"
  exit "$result"
}
trap cleanup EXIT
mkdir "$dir/bin" "$dir/home"
docker run -d --name "$container" --publish 127.0.0.1::3000 \
  --env GITEA__server__DISABLE_SSH=true \
  --env GITEA__server__SSH_ROOT_PATH=/data/git/.ssh \
  --env GITEA__database__DB_TYPE=sqlite3 \
  --env GITEA__database__PATH=/data/gitea/gitea.db \
  --env GITEA__repository__ROOT=/data/git/repositories \
  --env GITEA__security__INSTALL_LOCK=true \
  --env GITEA__service__DISABLE_REGISTRATION=true "$image" >/dev/null
http=$(docker port "$container" 3000/tcp)
[[ "$http" =~ ^127\.0\.0\.1:[0-9]+$ ]]
api="http://$http/api/v1"
for attempt in {1..100}; do
  if curl --noproxy '*' -fsS "$api/version" > "$dir/version.json" 2>/dev/null; then break; fi
  sleep .5
done
python3 - "$dir" <<'PY'
import base64, json, secrets, sys
from pathlib import Path
d = Path(sys.argv[1])
assert json.loads((d / "version.json").read_text())["version"] == "1.25.5"
pw = secrets.token_urlsafe(27)
(d / "fixture-password").write_text(pw)
(d / "curl-netrc").write_text(f"machine 127.0.0.1 login txfixture password {pw}\n")
doc = {"schema": 1, "servers": [{"name": "Fixture", "containers": [
    {"name": "example-npm", "image": "jc21/nginx-proxy-manager:2", "state": "running"}]}]}
encoded = json.dumps(doc).encode()
(d / "fixture.json").write_bytes(encoded)
(d / "put-content.json").write_text(json.dumps({
    "branch": "SmokeRef", "message": "Add smoke fixture", "content": base64.b64encode(encoded).decode()}))
PY
docker exec --user git "$container" gitea --config /data/gitea/conf/app.ini admin user create --admin --username TxFixture \
  --email fixture@example.invalid --password "$(cat "$dir/fixture-password")" --must-change-password=false >/dev/null
rm -f -- "$dir/fixture-password"
curl=(curl --noproxy '*' -fsS --netrc-file "$dir/curl-netrc" -H 'Content-Type: application/json')
"${curl[@]}" -X POST -d '{"name":"InfraCase","private":true,"auto_init":true,"default_branch":"SmokeRef"}' \
  "$api/user/repos" > "$dir/repo.json"
"${curl[@]}" -X POST --data-binary @"$dir/put-content.json" \
  "$api/repos/TxFixture/InfraCase/contents/infrastructure.json" > "$dir/put-result.json"
rm -f -- "$dir/curl-netrc"

port=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
runner=$(id -un)
ssh-keygen -q -t ed25519 -N '' -f "$dir/ssh-host"
ssh-keygen -q -t ed25519 -N '' -f "$dir/ssh-client"
printf '[127.0.0.1]:%s %s\n' "$port" "$(cut -d' ' -f1-2 "$dir/ssh-host.pub")" > "$dir/known_hosts"
cat > "$dir/sshd_config" <<EOF
Port $port
ListenAddress 127.0.0.1
HostKey $dir/ssh-host
PidFile $dir/sshd.pid
AuthorizedKeysFile $dir/ssh-client.pub
StrictModes no
PubkeyAuthentication yes
AuthenticationMethods publickey
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM yes
AllowUsers $runner
DisableForwarding yes
UseDNS no
EOF
cat > "$dir/bin/ssh" <<EOF
#!/usr/bin/env bash
exec /usr/bin/ssh -F /dev/null -o UserKnownHostsFile="$dir/known_hosts" -o IdentitiesOnly=yes "\$@"
EOF
chmod 700 "$dir/bin/ssh"
sudo -n mkdir -p /run/sshd
sudo -n /usr/sbin/sshd -t -f "$dir/sshd_config"
sudo -n /usr/sbin/sshd -E "$dir/sshd.log" -f "$dir/sshd_config"
HOME="$dir/home" PATH="$dir/bin:$PATH" python3 - "$dir" "$port" "$runner" "$container" <<'PY'
import json
from pathlib import Path
import stat
import sys
from termuxlop import ai_diagnostics, infra_memory, monitor

d = Path(sys.argv[1])
profile = {"name": "Fixture", "host": "127.0.0.1", "port": int(sys.argv[2]),
           "user": sys.argv[3], "key": str(d / "ssh-client")}
container = sys.argv[4]
target = d / "home" / "documented.json"
result = infra_memory.sync_gitea(profile, "TxFixture/InfraCase", ref="SmokeRef", container_name=container, store=target)
assert result["commit"] == json.loads((d / "put-result.json").read_text())["commit"]["sha"]
assert result["manifest"] == json.loads((d / "fixture.json").read_text())
assert stat.S_IMODE(target.stat().st_mode) == 0o600
assert infra_memory.documented_matches(result, "nginx proxy manager")[0][:2] == ("Fixture", "example-npm")

before = target.read_bytes()
try:
    infra_memory.sync_gitea(profile, "TxFixture/InfraCase", ref="missingbranch", container_name=container, store=target)
except ValueError as exc:
    assert "Gitea SSH read failed:" in str(exc), exc
else:
    raise AssertionError("Missing Gitea branch was accepted")
assert target.read_bytes() == before
print("PASS: live Gitea API -> committed manifest -> strict SSH and Docker exec -> 0600 local snapshot; offline lookup and failed-refresh integrity")

probe = monitor.probe(profile, docker=True)
assert probe["state"] == "ONLINE" and probe["docker_requested"], probe
status, rows, _ = ai_diagnostics.query(profile, "service_find")
assert status == "OK" and any(row[0] == container for row in rows), (status, rows)
print("PASS: real Linux monitoring and read-only Docker inventory over SSH")
PY
