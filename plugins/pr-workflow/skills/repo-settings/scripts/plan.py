"""The result of comparing a repository with the standard: what differs, what can't be decided, and what apply would send."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Difference:
    setting: str
    current: str
    standard: str


@dataclass(frozen=True)
class Plan:
    differences: tuple[Difference, ...]
    notes: tuple[str, ...]
    other_mergers: tuple[str, ...]
    repository_patch: dict
    ruleset: dict | None
    ruleset_id: int | None
