"""Tests for the reviewer notes comment: it is created once and edited afterwards, and it never touches another comment, with GitHub replaced by stand-ins."""

import pytest

import github
import reviewer_notes

MARKER = "<!-- reviewer-notes -->"
PULL = {"repo": "owner/repo", "number": 1}


def comment(comment_id: int, login: str, body: str) -> dict:
    return {"id": comment_id, "user": {"login": login, "type": "User"}, "body": body, "html_url": f"url-{comment_id}"}


@pytest.fixture
def conversation(monkeypatch: pytest.MonkeyPatch):
    calls = {"created": [], "edited": []}

    def stand_in(*existing: dict) -> dict:
        monkeypatch.setattr(github, "pull_request", lambda number: PULL)
        monkeypatch.setattr(github, "viewer_login", lambda: "signed-in")
        monkeypatch.setattr(github, "conversation_comments", lambda repo, number: list(existing))
        monkeypatch.setattr(github, "create_conversation_comment",
                            lambda repo, number, body: calls["created"].append(body) or "url-new")
        monkeypatch.setattr(github, "edit_conversation_comment",
                            lambda repo, comment_id, body: calls["edited"].append((comment_id, body)) or f"url-{comment_id}")
        return calls
    return stand_in


def test_the_first_run_creates_a_comment_that_starts_with_the_marker(conversation) -> None:
    calls = conversation(comment(1, "signed-in", "Thanks"))
    result = reviewer_notes.post(1, "Size: 10 lines\n")
    assert result == {"action": "created", "url": "url-new"}
    assert calls["created"] == [f"{MARKER}\nSize: 10 lines\n"]


def test_a_later_run_edits_the_comment_instead_of_adding_one(conversation) -> None:
    calls = conversation(comment(1, "signed-in", "Thanks"), comment(2, "signed-in", f"{MARKER}\nold"))
    result = reviewer_notes.post(1, "new")
    assert result == {"action": "edited", "url": "url-2", "duplicate_notes_urls": []}
    assert calls["created"] == []
    assert calls["edited"] == [(2, f"{MARKER}\nnew\n")]


def test_a_marker_from_another_person_is_left_alone(conversation) -> None:
    calls = conversation(comment(1, "author", f"{MARKER}\ntheirs"))
    assert reviewer_notes.post(1, "mine")["action"] == "created"
    assert calls["edited"] == []


def test_with_several_matches_the_first_is_edited_and_the_others_reported(conversation) -> None:
    calls = conversation(comment(1, "signed-in", f"{MARKER}\na"), comment(2, "signed-in", f"{MARKER}\nb"))
    result = reviewer_notes.post(1, "new")
    assert [edit[0] for edit in calls["edited"]] == [1]
    assert result["duplicate_notes_urls"] == ["url-2"]
