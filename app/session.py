"""In-memory session store — scopes chat history to each authenticated user."""

import json
from pathlib import Path
from typing import Optional

_USERS_PATH = Path(__file__).parent.parent / "data" / "users.json"

# user_id → list of {"role": "user"|"assistant", "content": str}
_chat_sessions: dict[str, list[dict]] = {}
# user_id → financial profile dict (may be overridden mid-session)
_user_profiles: dict[str, dict] = {}


def _load_users() -> dict:
    with open(_USERS_PATH) as f:
        return json.load(f)


def authenticate(token: str) -> Optional[dict]:
    """Return user record if token is valid, else None."""
    users = _load_users()
    for user in users.values():
        if user["token"] == token:
            return user
    return None


def get_history(user_id: str) -> list[dict]:
    return _chat_sessions.get(user_id, [])


def append_message(user_id: str, role: str, content: str) -> None:
    if user_id not in _chat_sessions:
        _chat_sessions[user_id] = []
    _chat_sessions[user_id].append({"role": role, "content": content})


def clear_history(user_id: str) -> None:
    _chat_sessions[user_id] = []


def get_profile(user_id: str, default_profile: dict) -> dict:
    return _user_profiles.get(user_id, default_profile)


def update_profile(user_id: str, profile: dict) -> None:
    _user_profiles[user_id] = profile
