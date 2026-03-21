"""Player profile management — persist per-student coaching profiles."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field, asdict
from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "shanktuary"
PROFILES_FILE = CONFIG_DIR / "profiles.json"


@dataclass
class PlayerProfile:
    """A single student/player profile."""

    id: str = ""
    name: str = "Default"
    gender: str = "male"
    handicap: int = 15
    active_club: str = "driver"

    def __post_init__(self) -> None:
        if not self.id:
            self.id = uuid.uuid4().hex[:8]


class ProfileStore:
    """Load, save, and manage player profiles.

    Profiles are stored in ``~/.config/shanktuary/profiles.json``.
    """

    def __init__(self) -> None:
        self._profiles: list[PlayerProfile] = []
        self._active_id: str = ""
        self._load()

    # -- public API --

    @property
    def profiles(self) -> list[PlayerProfile]:
        return list(self._profiles)

    @property
    def active(self) -> PlayerProfile:
        """Return the active profile (always non-None)."""
        for p in self._profiles:
            if p.id == self._active_id:
                return p
        # Fallback: first profile
        if self._profiles:
            self._active_id = self._profiles[0].id
            return self._profiles[0]
        # No profiles at all — create default
        default = PlayerProfile()
        self._profiles.append(default)
        self._active_id = default.id
        self._save()
        return default

    def set_active(self, profile_id: str) -> PlayerProfile | None:
        """Switch active profile by ID.  Returns the profile or None."""
        for p in self._profiles:
            if p.id == profile_id:
                self._active_id = profile_id
                self._save()
                return p
        return None

    def add(self, name: str, gender: str = "male", handicap: int = 15,
            active_club: str = "driver") -> PlayerProfile:
        """Create and persist a new profile."""
        profile = PlayerProfile(
            name=name, gender=gender, handicap=handicap,
            active_club=active_club,
        )
        self._profiles.append(profile)
        self._active_id = profile.id
        self._save()
        return profile

    def update(self, profile: PlayerProfile) -> None:
        """Persist changes to an existing profile."""
        for i, p in enumerate(self._profiles):
            if p.id == profile.id:
                self._profiles[i] = profile
                break
        self._save()

    def delete(self, profile_id: str) -> None:
        """Remove a profile.  Switches active to another if needed."""
        self._profiles = [p for p in self._profiles if p.id != profile_id]
        if self._active_id == profile_id:
            self._active_id = self._profiles[0].id if self._profiles else ""
        # Ensure at least one profile exists
        if not self._profiles:
            default = PlayerProfile()
            self._profiles.append(default)
            self._active_id = default.id
        self._save()

    # -- persistence --

    def _load(self) -> None:
        try:
            data = json.loads(PROFILES_FILE.read_text(encoding="utf-8"))
            self._profiles = [
                PlayerProfile(**p) for p in data.get("profiles", [])
            ]
            self._active_id = data.get("active_id", "")
        except (OSError, json.JSONDecodeError, ValueError, TypeError):
            self._profiles = []
            self._active_id = ""

        # Ensure at least one profile
        if not self._profiles:
            default = PlayerProfile()
            self._profiles.append(default)
            self._active_id = default.id
            self._save()

    def _save(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        data = {
            "profiles": [asdict(p) for p in self._profiles],
            "active_id": self._active_id,
        }
        PROFILES_FILE.write_text(
            json.dumps(data, indent=2), encoding="utf-8",
        )
