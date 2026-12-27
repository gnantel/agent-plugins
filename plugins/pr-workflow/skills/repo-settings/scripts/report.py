"""Formats a plan as the text check and apply print."""

from plan import Plan


def format_plan(plan: Plan) -> str:
    lines = [f"- {difference.setting}: {difference.current} -> {difference.standard}"
             for difference in plan.differences] or ["No differences."]
    lines += [f"Note: {note}" for note in plan.notes]
    lines += [f"Can merge besides the owner: {merger}" for merger in plan.other_mergers]
    return "\n".join(lines)
