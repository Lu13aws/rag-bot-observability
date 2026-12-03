#!/usr/bin/env bash
# S4.2.2: install a git pre-commit hook that runs tools/check_secrets.py.
# A finding blocks the commit. The hook lives in .git/hooks/ (not versioned),
# so run this once per clone. An existing, different pre-commit hook is not
# overwritten.
# Usage: bash tools/install_hooks.sh
set -euo pipefail

ROOT="$(git rev-parse --show-toplevel)"
HOOK="$ROOT/.git/hooks/pre-commit"

if [[ -e "$HOOK" ]] && ! grep -q "check_secrets" "$HOOK"; then
  echo "A different pre-commit hook already exists: $HOOK - not overwritten." >&2
  exit 1
fi

cat > "$HOOK" <<'EOF'
#!/usr/bin/env bash
# Installed by tools/install_hooks.sh: block the commit if the credential
# check finds an account ID, ARN, access key, private key or e-mail address.
ROOT="$(git rev-parse --show-toplevel)"
for PY in "$ROOT/.venv/Scripts/python.exe" "$ROOT/.venv/bin/python" python3 python; do
  if command -v "$PY" > /dev/null 2>&1; then
    exec "$PY" "$ROOT/tools/check_secrets.py"
  fi
done
echo "pre-commit: no Python found, credential check not run - commit blocked." >&2
exit 1
EOF
chmod +x "$HOOK"
echo "Installed $HOOK"
