"""Fail if tracked or staged files contain secret-looking strings.

Run by the pre-commit hook (scripts/install_hooks.sh) and by CI.
"""
import re
import subprocess
import sys

PATTERNS = {
    "anthropic key": r"sk-ant-[A-Za-z0-9_\-]{20,}",
    "openai-style key": r"sk-[A-Za-z0-9]{32,}",
    "github token": r"gh[pousr]_[A-Za-z0-9]{30,}",
    "telegram bot token": r"\b\d{8,10}:[A-Za-z0-9_\-]{35}\b",
    "aws access key": r"AKIA[0-9A-Z]{16}",
    "bearer literal": r"Bearer\s+[A-Za-z0-9_\-\.]{32,}",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
}
SKIP_SUFFIX = (".png", ".jpg", ".pdf", ".db", ".sqlite")


def files(staged: bool):
    cmd = ["git", "diff", "--cached", "--name-only"] if staged else ["git", "ls-files"]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    return [f for f in out.splitlines() if f and not f.endswith(SKIP_SUFFIX)]


def main() -> int:
    staged = "--staged" in sys.argv
    bad = []
    for path in files(staged):
        if path.endswith("secret_scan.py"):
            continue
        try:
            text = open(path, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        for name, pat in PATTERNS.items():
            if re.search(pat, text):
                bad.append(f"{path}: looks like {name}")
    if bad:
        print("SECRET SCAN FAILED:\n  " + "\n  ".join(bad))
        return 1
    print("secret scan ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
