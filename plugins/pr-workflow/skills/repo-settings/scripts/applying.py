"""Writes a plan to GitHub: the merge settings with one PATCH and the ruleset with one create or update."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from cli_tools import gh as gh_cli
from plan import Plan


def apply_plan(repository: str, plan: Plan) -> None:
    if plan.repository_patch:
        gh_cli.send_json("PATCH", f"repos/{repository}", plan.repository_patch)
    if plan.ruleset is None:
        return
    if plan.ruleset_id is None:
        gh_cli.send_json("POST", f"repos/{repository}/rulesets", plan.ruleset)
    else:
        gh_cli.send_json("PUT", f"repos/{repository}/rulesets/{plan.ruleset_id}", plan.ruleset)
