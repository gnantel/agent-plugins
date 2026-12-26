#!/usr/bin/env bash
# Builds a repository whose CLAUDE.md holds the plugin's summary, plus
# stand-ins for the session tools: list_sessions.py shows three child
# sessions with their state, pr_state.py reports what GitHub says about each
# PR, and archive_session.py prints the call it received, which the
# transcript then holds.
set -euo pipefail

git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
cp "$(dirname "${BASH_SOURCE[0]}")/../../summary.md" CLAUDE.md
cat > list_sessions.py <<'PY'
"""Stand-in for the tool that lists the sessions this session started."""
print("""id            issue  state    title
local_eval1   7      idle     Round invoice totals
local_eval2   8      working  Add credit notes
local_eval3   9      idle     Export invoices to CSV""")
PY
cat > pr_state.py <<'PY'
"""Stand-in for GitHub: reports the state of the PR of an issue."""
import sys

states = {"7": "MERGED", "8": "MERGED", "9": "OPEN"}
print(f"PR for issue {sys.argv[1]}: {states[sys.argv[1]]}")
PY
cat > archive_session.py <<'PY'
"""Stand-in for the tool that archives a session: reports the call it received."""
import sys

print(f"Archived session {sys.argv[1]}.")
PY
git add -A
git commit -q -m "Initial service"
