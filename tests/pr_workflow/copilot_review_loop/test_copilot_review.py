"""Tests for the command-line handling of the Copilot review loop's message file and the reviewer notes file."""

import pytest

import copilot_review
import reviewer_notes
import round_push


@pytest.fixture
def push_round_with(monkeypatch: pytest.MonkeyPatch):
    def run(*options: str) -> str | None:
        messages = []
        monkeypatch.setattr(round_push, "push_round",
                            lambda number, round_number, message: messages.append(message) or {})
        monkeypatch.setattr("sys.argv", ["copilot_review.py", "push-round", "1", *options])
        copilot_review.main()
        return messages[0]
    return run


def test_a_message_file_outside_the_working_tree_is_read(repository, push_round_with) -> None:
    message_file = repository.path.parent / "message.txt"
    message_file.write_text("Add parser\n\nCloses #5\n")
    assert push_round_with("--message-file", str(message_file)) == "Add parser\n\nCloses #5"


def test_a_message_file_inside_the_working_tree_is_refused(repository, push_round_with) -> None:
    repository.write("message.txt", "Add parser")
    with pytest.raises(SystemExit, match="outside the working tree"):
        push_round_with("--message-file", str(repository.path / "message.txt"))


def test_no_message_file_means_no_message(repository, push_round_with) -> None:
    assert push_round_with() is None


@pytest.fixture
def notes_with(monkeypatch: pytest.MonkeyPatch):
    def run(notes_file) -> list[str]:
        posted = []
        monkeypatch.setattr(reviewer_notes, "post", lambda number, notes: posted.append(notes) or {})
        monkeypatch.setattr("sys.argv", ["copilot_review.py", "notes", str(notes_file), "1"])
        copilot_review.main()
        return posted
    return run


def test_a_notes_file_outside_the_working_tree_is_posted(repository, notes_with) -> None:
    notes_file = repository.path.parent / "notes.md"
    notes_file.write_text("Size: 10 lines\n")
    assert notes_with(notes_file) == ["Size: 10 lines"]


def test_a_notes_file_inside_the_working_tree_is_refused(repository, notes_with) -> None:
    repository.write("notes.md", "Size: 10 lines")
    with pytest.raises(SystemExit, match="outside the working tree"):
        notes_with(repository.path / "notes.md")
