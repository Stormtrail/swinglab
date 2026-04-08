"""Tests for update manifest validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError


class TestUpdateManifest:
    def test_valid_manifest_parses(self):
        from wbb_golf.updater import UpdateManifest
        m = UpdateManifest.model_validate({
            "version": "0.5.42",
            "windows_url": "https://releases.shanktuary.com/ShanktaurySwingLab-Setup-0.5.42.exe",
            "linux_url": "https://releases.shanktuary.com/ShanktaurySwingLab-0.5.42.AppImage",
            "notes": "bug fixes",
        })
        assert m.version == "0.5.42"
        assert str(m.windows_url).endswith(".exe")
        assert m.notes == "bug fixes"

    def test_missing_version_rejected(self):
        from wbb_golf.updater import UpdateManifest
        with pytest.raises(ValidationError):
            UpdateManifest.model_validate({
                "windows_url": "https://releases.shanktuary.com/x.exe",
            })

    def test_bad_version_string_rejected(self):
        from wbb_golf.updater import UpdateManifest
        with pytest.raises(ValidationError):
            UpdateManifest.model_validate({
                "version": "not-a-version",
                "windows_url": "https://releases.shanktuary.com/x.exe",
            })

    def test_bad_url_rejected(self):
        from wbb_golf.updater import UpdateManifest
        with pytest.raises(ValidationError):
            UpdateManifest.model_validate({
                "version": "0.5.42",
                "windows_url": "not a url",
            })

    def test_extra_field_rejected(self):
        from wbb_golf.updater import UpdateManifest
        with pytest.raises(ValidationError):
            UpdateManifest.model_validate({
                "version": "0.5.42",
                "windows_url": "https://releases.shanktuary.com/x.exe",
                "tampered_field": "evil",
            })

    def test_linux_url_optional(self):
        from wbb_golf.updater import UpdateManifest
        m = UpdateManifest.model_validate({
            "version": "0.5.42",
            "windows_url": "https://releases.shanktuary.com/x.exe",
        })
        assert m.linux_url is None

    def test_notes_defaults_to_empty_string(self):
        from wbb_golf.updater import UpdateManifest
        m = UpdateManifest.model_validate({
            "version": "0.5.42",
            "windows_url": "https://releases.shanktuary.com/x.exe",
        })
        assert m.notes == ""


class TestCheckForUpdate:
    def test_check_for_update_returns_none_on_malformed_manifest(self, monkeypatch):
        """If the remote manifest fails validation, check_for_update returns None."""
        from wbb_golf import updater

        class FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self):
                return b'{"version": "0.5.99", "bogus_field": 1}'

        def fake_urlopen(*args, **kwargs):
            return FakeResp()

        monkeypatch.setattr(updater, "urlopen", fake_urlopen)
        monkeypatch.setattr(updater, "current_version", lambda: "0.5.41")
        result = updater.check_for_update()
        assert result is None

    def test_check_for_update_returns_dict_on_valid_newer_manifest(self, monkeypatch):
        from wbb_golf import updater

        class FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self):
                return (
                    b'{"version": "0.5.99", '
                    b'"windows_url": "https://releases.shanktuary.com/x.exe", '
                    b'"linux_url": "https://releases.shanktuary.com/x.AppImage", '
                    b'"notes": "test"}'
                )

        def fake_urlopen(*args, **kwargs):
            return FakeResp()

        monkeypatch.setattr(updater, "urlopen", fake_urlopen)
        monkeypatch.setattr(updater, "current_version", lambda: "0.5.41")
        result = updater.check_for_update()
        assert result is not None
        assert result["version"] == "0.5.99"
        assert result["windows_url"] == "https://releases.shanktuary.com/x.exe"
