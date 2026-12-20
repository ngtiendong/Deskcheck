#!/usr/bin/env bash
# Create the GitHub repo (private by default) and push. Usage: ./scripts/publish.sh [--public]
set -euo pipefail
cd "$(dirname "$0")/.."
VIS=--private; [[ "${1:-}" == "--public" ]] && VIS=--public
OWNER=$(gh api user -q .login)
grep -rl "OWNER/deskcheck" README.md pyproject.toml 2>/dev/null | xargs sed -i.bak "s#OWNER/deskcheck#${OWNER}/deskcheck#g"
find . -name '*.bak' -delete
git add -A && git commit -qm "chore: set repository owner" || true
gh repo create "${OWNER}/deskcheck" $VIS --source . --push \
  --description "Find what gets your ML paper desk-rejected before reviewers do: page limit, AI disclosure, anonymity, hidden prompts, unverifiable references."
gh api -X PUT "repos/${OWNER}/deskcheck/topics" -f names[]=latex -f names[]=linter -f names[]=icml \
  -f names[]=neurips -f names[]=peer-review -f names[]=citations -f names[]=bibtex -f names[]=anonymity \
  -f names[]=machine-learning -f names[]=academic-writing -f names[]=claude-code -f names[]=agent-skills \
  -f names[]=desk-reject >/dev/null
echo "https://github.com/${OWNER}/deskcheck"
