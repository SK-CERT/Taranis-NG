"""Tests for default vulnerability template migration."""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PRESENTERS_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PRESENTERS_ROOT))

from template_migrations import promote_default_vulnerability as migration  # noqa: E402

PAYLOAD_ROOT = PRESENTERS_ROOT / "template_migrations" / "v2" / "payload"


def create_symlink_or_skip(test_case: unittest.TestCase, link: Path, target: Path) -> None:
    try:
        link.symlink_to(target)
    except OSError as exc:
        # Windows: symbolic link privilege is missing.
        if os.name == "nt" and getattr(exc, "winerror", None) == 1314:
            test_case.skipTest("Creating symbolic links requires Windows Developer Mode or the required privilege")
        raise


class DefaultTemplateMigrationTest(unittest.TestCase):
    """Verify default template migration behavior."""

    def setUp(self) -> None:
        """Create a temporary template target directory."""
        self.temporary = tempfile.TemporaryDirectory()
        self.target = Path(self.temporary.name) / "templates"

    def tearDown(self) -> None:
        """Remove the temporary template directory."""
        self.temporary.cleanup()

    def payload(self, relative: Path) -> bytes:
        """Read a migration payload relative to the payload root."""
        return (PAYLOAD_ROOT / relative).read_bytes()

    def write(self, relative: Path, content: bytes) -> Path:
        """Write template content beneath the temporary target root."""
        destination = self.target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        return destination

    def assert_payload_installed(self) -> None:
        """Verify that the entry and companion payloads are installed."""
        for relative in (migration.ENTRY, *migration.COMPANIONS):
            assert self.payload(relative) == (self.target / relative).read_bytes()

    def test_known_legacy_is_migrated(self) -> None:
        """Migrate a template whose known legacy hash is recognized."""
        legacy = self.payload(Path("pdf_template_legacy.html"))
        assert hashlib.sha256(legacy).hexdigest() in migration.KNOWN_LEGACY_HASHES
        self.write(migration.ENTRY, legacy)
        assert migration.migrate(target_root=self.target, payload_root=PAYLOAD_ROOT) == "migrated"
        self.assert_payload_installed()

    def test_missing_default_is_installed(self) -> None:
        """Install the default template when it is missing."""
        assert migration.migrate(target_root=self.target, payload_root=PAYLOAD_ROOT) == "migrated"
        self.assert_payload_installed()

    def test_current_default_is_idempotent(self) -> None:
        """Leave an already current template unchanged across migrations."""
        for relative in (migration.ENTRY, *migration.COMPANIONS):
            self.write(relative, self.payload(relative))
        assert migration.migrate(target_root=self.target, payload_root=PAYLOAD_ROOT) == "current"

    def test_unknown_default_is_preserved(self) -> None:
        """Preserve an unknown customized default template."""
        custom = b"operator-customized-template\n"
        self.write(migration.ENTRY, custom)
        assert migration.migrate(target_root=self.target, payload_root=PAYLOAD_ROOT) == "preserved"
        assert custom == (self.target / migration.ENTRY).read_bytes()
        for relative in migration.COMPANIONS:
            assert not (self.target / relative).exists()

    def test_unknown_companion_aborts_before_writes(self) -> None:
        """Abort migration before writes when a companion is unknown."""
        legacy = self.payload(Path("pdf_template_legacy.html"))
        self.write(migration.ENTRY, legacy)
        conflict = self.write(Path("_shared/tlp.html"), b"operator macro\n")
        assert migration.migrate(target_root=self.target, payload_root=PAYLOAD_ROOT) == "preserved"
        assert legacy == (self.target / migration.ENTRY).read_bytes()
        assert conflict.read_bytes() == b"operator macro\n"
        assert not (self.target / "pdf_template_legacy.html").exists()

    def test_current_default_repairs_missing_companion(self) -> None:
        """Repair missing companion payloads for a current default template."""
        self.write(migration.ENTRY, self.payload(migration.ENTRY))
        assert migration.migrate(target_root=self.target, payload_root=PAYLOAD_ROOT) == "repaired"
        assert self.payload(migration.ENTRY) == (self.target / migration.ENTRY).read_bytes()

    def test_symlink_entry_is_preserved(self) -> None:
        """Preserve a symbolic-link default template without migrating it."""
        self.target.mkdir(parents=True)
        elsewhere = Path(self.temporary.name) / "elsewhere.html"
        elsewhere.write_bytes(self.payload(Path("pdf_template_legacy.html")))
        link = self.target / migration.ENTRY
        create_symlink_or_skip(self, link, elsewhere)
        assert migration.migrate(target_root=self.target, payload_root=PAYLOAD_ROOT) == "preserved"
        assert (self.target / migration.ENTRY).is_symlink()

    def test_dry_run_writes_nothing(self) -> None:
        """Report migration eligibility without changing template files."""
        legacy = self.payload(Path("pdf_template_legacy.html"))
        self.write(migration.ENTRY, legacy)
        assert migration.migrate(target_root=self.target, payload_root=PAYLOAD_ROOT, dry_run=True) == "would_migrate"
        assert legacy == (self.target / migration.ENTRY).read_bytes()
        assert not (self.target / "pdf_template_legacy.html").exists()

    def test_operator_skip_environment(self) -> None:
        """Skip migration when the operator environment variable is set."""
        with patch.dict(os.environ, {"TARANIS_SKIP_DEFAULT_TEMPLATE_MIGRATION": "1"}, clear=False):
            assert migration.main(["--target-root", str(self.target), "--payload-root", str(PAYLOAD_ROOT)]) == 0
        assert not self.target.exists()

    def test_payload_matches_fresh_install_templates(self) -> None:
        """Verify migration payloads match fresh-install templates."""
        templates_root = PRESENTERS_ROOT / "templates"
        for relative in (migration.ENTRY, *migration.COMPANIONS):
            assert (templates_root / relative).read_bytes() == self.payload(relative)


if __name__ == "__main__":
    unittest.main()
