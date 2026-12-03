"""S4.2.2: credential and privacy check before a commit (public repository).

Scans every file that git would commit (tracked files plus untracked files
that are not ignored) and any extra files or folders given as arguments,
for example the QuickSight export (output of describe-dashboard-definition).

Findings:
  ACCOUNT_ID      12-digit number (AWS account ID)
  ARN             ARN without a placeholder (${VAR}, $VAR, __VAR__, <var>);
                  AWS-managed policy ARNs (arn:aws:iam::aws:policy/...) pass
  ACCESS_KEY_ID   AWS access key ID (AKIA..., ASIA...)
  SECRET_KEY      aws_secret_access_key with a 40-character value
  PRIVATE_KEY     PEM header of a private key (RSA, EC, OPENSSH, ...)
  EMAIL           e-mail address; example.com/.org/.net pass
  BUCKET          the real bucket name from infra/config.env (git-ignored)

Matches are printed masked, so the check itself does not leak them.
Exit code 0: no findings. Exit code 1: findings (all of them are listed).

To block commits automatically, install the pre-commit hook once:
  bash tools/install_hooks.sh

Usage:
  python tools/check_secrets.py                       # repository
  python tools/check_secrets.py quicksight/export     # repository + export
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Account ID: exactly 12 digits, not part of a longer number, word or UUID
# (UUIDs in the sample data can end in 12 digits after a hyphen).
ACCOUNT_RE = re.compile(r"(?<![0-9A-Za-z_-])[0-9]{12}(?![0-9A-Za-z_-])")
ARN_RE = re.compile(r"arn:aws[a-z-]*:[a-z0-9-]+:[^\s\"',)\]}]*")
ACCESS_KEY_RE = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
SECRET_KEY_RE = re.compile(
    r"aws_secret_access_key\s*[=:]\s*[\"']?[A-Za-z0-9/+]{40}", re.IGNORECASE)
PRIVATE_KEY_RE = re.compile(r"-{5}BEGIN (?:[A-Z]+ )?PRIVATE KEY-{5}")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

PLACEHOLDER_RE = re.compile(r"\$\{?[A-Za-z_]+\}?|__[A-Z_]+__|<[^>]+>")
ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org", "example.net")
MANAGED_POLICY_PREFIX = "arn:aws:iam::aws:policy/"


def mask(value: str) -> str:
    """Show only the first 4 characters of a match."""
    return value[:4] + "*" * max(len(value) - 4, 4)


def bucket_name() -> str | None:
    """Real bucket name from the git-ignored config, if it exists."""
    cfg = ROOT / "infra" / "config.env"
    if not cfg.exists():
        return None
    for line in cfg.read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("BUCKET="):
            value = line.split("=", 1)[1].strip().strip("\"'\r")
            return value or None
    return None


def files_to_scan(extra: list[str]) -> list[Path]:
    """Files git would commit, plus extra files or folders."""
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, capture_output=True, text=True, check=True).stdout
    files = {ROOT / p for p in out.splitlines() if p}
    for arg in extra:
        path = Path(arg).resolve()
        if path.is_dir():
            files.update(p for p in path.rglob("*") if p.is_file())
        elif path.is_file():
            files.add(path)
        else:
            sys.exit(f"Path not found: {arg}")
    return sorted(f for f in files if f.is_file())


def scan_line(line: str, bucket: str | None) -> list[tuple[str, str]]:
    found = []
    found += [("ACCOUNT_ID", m) for m in ACCOUNT_RE.findall(line)]
    for m in ARN_RE.findall(line):
        if not m.startswith(MANAGED_POLICY_PREFIX) and not PLACEHOLDER_RE.search(m):
            found.append(("ARN", m))
    found += [("ACCESS_KEY_ID", m) for m in ACCESS_KEY_RE.findall(line)]
    found += [("SECRET_KEY", m) for m in SECRET_KEY_RE.findall(line)]
    found += [("PRIVATE_KEY", m) for m in PRIVATE_KEY_RE.findall(line)]
    for m in EMAIL_RE.findall(line):
        if not m.lower().endswith(ALLOWED_EMAIL_DOMAINS):
            found.append(("EMAIL", m))
    if bucket and bucket in line:
        found.append(("BUCKET", bucket))
    return found


def main() -> int:
    bucket = bucket_name()
    files = files_to_scan(sys.argv[1:])
    findings = []
    for path in files:
        data = path.read_bytes()
        if b"\0" in data:  # binary file
            continue
        text = data.decode("utf-8", errors="replace")
        for no, line in enumerate(text.splitlines(), start=1):
            for kind, match in scan_line(line, bucket):
                findings.append((path, no, kind, match))

    print(f"Scanned {len(files)} files"
          + ("" if bucket else " (no infra/config.env: bucket name not checked)"),
          flush=True)
    if not findings:
        print("Credential check passed: no findings.")
        return 0
    print(f"FAILED: {len(findings)} finding(s). Remove them before committing:",
          file=sys.stderr)
    for path, no, kind, match in findings:
        try:
            shown = path.relative_to(ROOT)
        except ValueError:
            shown = path
        print(f"  {shown}:{no}  {kind:<13} {mask(match)}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
