#!/usr/bin/env bash
# Remove the demo again: AWS resources and the local Superset.
#
#   1. infra/13_teardown.sh --execute: asks for every AWS resource; type its
#      name to delete it. For the budget press Enter to keep it.
#   2. Local Superset: container, volume (metadata, users, dashboards) and
#      the project image.
#   3. Local AWS profile rag-bot-obs-superset and superset/.env.aws: both
#      hold the access key of the deleted IAM user.
# superset/.env (secret key, passwords) is kept, so a rebuild uses the same
# logins.
#
# Usage: bash infra/16_demo_down.sh   (run in Git Bash; it asks before each step)
set -euo pipefail
cd "$(dirname "$0")/.."

PROFILE="rag-bot-obs-superset"
IMAGE="rag-bot-obs-superset:6.1.0"

ask() {
  local answer
  read -r -p "$1 [y/N] " answer < /dev/tty
  [[ "$answer" == "y" || "$answer" == "Y" ]]
}

echo "######## 1. AWS resources"
bash infra/13_teardown.sh --execute

echo
echo "######## 2. Local Superset"
if ask "Remove the Superset container, its volume and the image $IMAGE?"; then
  docker compose -f superset/docker-compose.yml down -v
  docker image rm "$IMAGE" 2> /dev/null || echo "Image $IMAGE not present."
fi

echo
echo "######## 3. Local AWS profile $PROFILE and superset/.env.aws"
if ask "Remove the profile $PROFILE from ~/.aws/credentials and ~/.aws/config?"; then
  # Removes only the profile's section; other profiles stay unchanged.
  python - "$HOME/.aws/credentials" "$PROFILE" "$HOME/.aws/config" "profile $PROFILE" <<'EOF'
import re, sys
from pathlib import Path

args = sys.argv[1:]
for path, section in zip(args[0::2], args[1::2]):
    p = Path(path)
    if not p.exists():
        continue
    out, skip, removed = [], False, 0
    for line in p.read_text(encoding="utf-8").splitlines(keepends=True):
        m = re.match(r"\s*\[(.+?)\]\s*$", line)
        if m:
            skip = m.group(1).strip() == section
            removed += skip
        if not skip:
            out.append(line)
    p.write_text("".join(out), encoding="utf-8", newline="")
    print(f"{p.name}: {removed} section(s) removed")
EOF
  rm -f superset/.env.aws
  echo "superset/.env.aws removed."
fi

echo
echo "Done. Check: bash infra/13_teardown.sh   (dry run; should list nothing but the budget)"
