#!/bin/bash
# leak-guard: gitleaks (generic rules) + machine-derived personal patterns.
# The personal patterns are computed here, at runtime, from the machine's
# own identity - so they exist in no tracked file, ever.
set -u
mode="${1:-staged}"
root="$(git rev-parse --show-toplevel)"
fail=0

if [ "$mode" = "staged" ]; then
  gitleaks git --pre-commit --staged --no-banner -c "$root/.gitleaks.toml" "$root" || fail=1
  scan() { git diff --cached -U0 | grep -nE "$1" | head -3; }
else
  gitleaks git --no-banner -c "$root/.gitleaks.toml" "$root" || fail=1
  scan() { git log -p origin/master..HEAD 2>/dev/null | grep -nE "$1" | head -3; }
fi

# Derived, never written: global email (unless noreply), $HOME, login name.
patterns=""
gmail="$(git config --global user.email || true)"
case "$gmail" in *users.noreply.github.com|"") ;; *) patterns="$gmail";; esac
patterns="$patterns|$HOME/|/Users/$(whoami)/"
hits="$(scan "${patterns#|}")"
if [ -n "$hits" ]; then
  echo "leak-guard: machine-identity pattern in outgoing changes:" >&2
  echo "$hits" >&2
  fail=1
fi
exit $fail
