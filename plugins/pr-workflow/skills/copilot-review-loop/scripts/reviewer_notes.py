"""The reviewer notes comment of a pull request: one conversation comment from the signed-in user that starts with a hidden marker, created once and edited afterwards. The review loop tells it from a person's own comment by author (the signed-in user) and by the marker at the very start of the text: a comment that only quotes the marker further down, or one from anyone else, is a person's comment."""

import github

_MARKER = "<!-- reviewer-notes -->"


def post(number: int | None, notes: str) -> dict:
    pull = github.pull_request(number)
    body = f"{_MARKER}\n{notes.strip()}\n"
    existing_notes = _reviewer_notes_comments(github.conversation_comments(pull["repo"], pull["number"]), github.viewer_login())
    if not existing_notes:
        return {"action": "created", "url": github.create_conversation_comment(pull["repo"], pull["number"], body)}
    url = github.edit_conversation_comment(pull["repo"], existing_notes[0]["id"], body)
    return {"action": "edited", "url": url, "duplicate_notes_urls": [comment["html_url"] for comment in existing_notes[1:]]}


def _reviewer_notes_comments(comments: list[dict], user_login: str) -> list[dict]:
    return [comment for comment in comments if is_reviewer_notes(comment, user_login)]


def is_reviewer_notes(comment: dict, user_login: str) -> bool:
    return comment["user"]["login"] == user_login and comment["body"].startswith(_MARKER)


def is_not_reviewer_notes(comment: dict, user_login: str) -> bool:
    return not is_reviewer_notes(comment, user_login)
