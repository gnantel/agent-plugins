"""Makes a repository's settings meet the standard set, changing only what differs, then prints what it changed."""

import sys

from applying import apply_plan
from comparison import plan_changes
from report import format_plan
from repository_state import read_state
from cli_tools.gh import current_repository


def main() -> None:
    repository = sys.argv[1] if len(sys.argv) > 1 else current_repository()
    plan = plan_changes(read_state(repository))
    apply_plan(repository, plan)
    print(format_plan(plan))


if __name__ == "__main__":
    main()
