"""Prints how a repository's settings differ from the standard set; never changes anything."""

import sys

from comparison import plan_changes
from report import format_plan
from repository_state import read_state
from cli_tools.gh import current_repository


def main() -> None:
    repository = sys.argv[1] if len(sys.argv) > 1 else current_repository()
    print(format_plan(plan_changes(read_state(repository))))


if __name__ == "__main__":
    main()
