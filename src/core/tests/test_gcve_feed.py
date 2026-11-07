"""The GCVE feed around its records: provider settings, sources, list filters, schema and API.

None of these need a database: they check the pure helpers, and that the migration creates what
the models declare (the way the other migration tests do).
"""

from __future__ import annotations

import ast
import importlib.util
import re
from pathlib import Path
from typing import TYPE_CHECKING

from api import gcve as gcve_api
from managers.gcve import settings
from managers.gcve.sync import expand_sources
from model.data_provider import DataProvider
from model.gcve import GcveRecord, GcveSyncState, GcveVulnerability, GcveVulnerabilityProduct, GcveVulnerabilityVote, clean_comments
from werkzeug.datastructures import MultiDict

if TYPE_CHECKING:
    from types import ModuleType

CORE_ROOT = Path(__file__).parents[1]
VERSIONS = CORE_ROOT / "migrations" / "versions"
MIGRATION = VERSIONS / "f667d7376f7f_gcve.py"
MODELS = (GcveVulnerability, GcveRecord, GcveVulnerabilityProduct, GcveVulnerabilityVote, GcveSyncState)


def _load_migration() -> ModuleType:
    spec = importlib.util.spec_from_file_location("gcve_migration", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- provider settings -------------------------------------------------------------------


def test_the_provider_config_is_cleaned_and_clamped() -> None:
    config = settings.clean_config(
        {
            "enabled": 1,
            "sources": ["cvelistv5", " cvelistv5 ", "", "x" * 65],
            "sync_interval_minutes": 1,
            "cache_ttl_hours": "9999",
            "junk": True,
        },
    )
    assert config["enabled"] is True
    assert config["sources"] == ["cvelistv5"]
    assert config["sync_interval_minutes"] == 5
    assert config["cache_ttl_hours"] == 720
    assert config["full_retention_days"] == 14
    assert "junk" not in config


def test_the_defaults_pull_cves_ghsa_gcve_and_the_osv_ecosystems() -> None:
    config = settings.clean_config(None)
    assert config["enabled"] is False
    assert config["sources"] == ["cvelistv5", "github", "gna-*", "pysec", "osv_*"]
    assert (config["sync_interval_minutes"], config["backfill_days"], config["full_retention_days"], config["cache_ttl_hours"]) == (
        30,
        3,
        14,
        24,
    )


def test_a_gcve_provider_gets_its_config_cleaned_others_keep_theirs() -> None:
    gcve = DataProvider("GCVE", "GCVE", "https://db.gcve.eu/api/", config={"enabled": True})
    assert gcve.config["enabled"] is True
    assert gcve.config["sources"] == list(settings.DEFAULT_SOURCES)
    epss = DataProvider("EPSS", "EPSS", "https://api.first.org/data/v1/epss")
    assert epss.config is None


def test_settings_come_from_the_provider_row() -> None:
    provider = DataProvider(
        "GCVE",
        "GCVE",
        "https://example.org/api",
        api_key=" key ",
        web_url="https://example.org/vuln/",
        config={"enabled": True},
    )
    result = settings.from_provider(provider)
    assert result.api_key == "key"
    assert result.web_url == "https://example.org/vuln/"
    assert settings.from_provider(None) is None


def test_sources_expand_patterns_and_cves_go_first() -> None:
    available = ["github", "osv_ubuntu", "ossf_malicious_packages", "gna-1988", "cvelistv5", "osv_rustsec", "gna-1", "pysec", "nvd"]
    result = expand_sources(["cvelistv5", "github", "gna-*", "pysec", "osv_*"], available)
    assert result == ["cvelistv5", "gna-1", "gna-1988", "github", "osv_rustsec", "osv_ubuntu", "pysec"]
    assert "ossf_malicious_packages" not in result
    # Without the instance's list the plain names are still pulled.
    assert expand_sources(["github", "osv_*", "cvelistv5"], []) == ["cvelistv5", "github"]


# --- list filters ------------------------------------------------------------------------


def test_list_filters_keep_only_what_is_understood() -> None:
    filters = GcveVulnerability.parse_filters(
        MultiDict(
            [
                ("severity", "critical,HIGH"),
                ("severity", "bogus"),
                ("cvss_min", "11"),
                ("epss_max", "-1"),
                ("ssvc_exploitation", "Active"),
                ("vex_severity", "important"),
                ("vex_vendor", "RedHat"),
                ("vendor", "Google"),
                ("vendor", ""),
                ("read", "false"),
                ("kev", "maybe"),
                ("range", "week"),
                ("sort", "epss_asc"),
            ],
        ),
    )
    assert filters["severity"] == ["CRITICAL", "HIGH"]
    assert filters["cvss_min"] == 10
    assert filters["epss_max"] == 0
    assert filters["ssvc_exploitation"] == ["active"]
    assert filters["vex_severity"] == ["IMPORTANT"]
    assert filters["vex_vendor"] == ["redhat"]
    assert filters["vendor"] == ["Google"]
    assert filters["read"] is False
    assert filters["kev"] is None
    assert filters["range"] == "WEEK"
    assert filters["sort"] == "EPSS_ASC"
    assert filters["rejected"] is None  # rejected and withdrawn ones stay hidden


def test_the_list_shows_the_newest_publications_first() -> None:
    assert GcveVulnerability.parse_filters(MultiDict())["sort"] == "PUBLISHED_DESC"


def test_a_vulnerability_is_touched_by_a_star_a_vote_or_a_comment() -> None:
    item = GcveVulnerability("CVE-2026-1")
    assert not item.touched
    item.read = True
    assert not item.touched  # reading is not keeping
    for change in ({"important": True}, {"likes": 1}, {"dislikes": 1}, {"comments": "<p>x</p>"}):
        other = GcveVulnerability("CVE-2026-2")
        for name, value in change.items():
            setattr(other, name, value)
        assert other.touched, change


def test_comments_keep_markup_but_only_web_and_mail_links() -> None:
    html = "<p>Hi <a href='javascript:alert(1)'>x</a> <a href='https://example.org'>y</a></p><script>bad()</script>"
    assert clean_comments(html) == '<p>Hi <a>x</a> <a href="https://example.org">y</a></p>'
    assert clean_comments("   ") == ""


# --- schema ------------------------------------------------------------------------------


def test_the_migration_follows_the_celebration_settings_one() -> None:
    module = _load_migration()
    assert module.revision == "f667d7376f7f"
    assert module.down_revision == "e1a5c9d3f7b2"
    revises = re.compile(r'^down_revision = "e1a5c9d3f7b2"$', re.MULTILINE)
    children = [path.name for path in VERSIONS.glob("*.py") if revises.search(path.read_text(encoding="utf-8"))]
    assert children == [MIGRATION.name]


def test_the_migration_creates_what_the_models_declare() -> None:
    module = _load_migration()
    source = MIGRATION.read_text(encoding="utf-8")
    assert [model.__tablename__ for model in MODELS] == [module.VULNERABILITY, module.RECORD, module.PRODUCT, module.VOTE, module.SYNC_STATE]
    for model in MODELS:
        for column in model.__table__.columns:
            assert f'"{column.name}"' in source, f"{model.__tablename__}.{column.name}"
        for index in model.__table__.indexes:
            assert index.name in source, index.name
    assert set(module.VULNERABILITY_INDEXES) == {index.name for index in GcveVulnerability.__table__.indexes}
    assert '"config"' in source
    assert "config" in DataProvider.__table__.columns
    for model in (GcveRecord, GcveVulnerabilityProduct, GcveVulnerabilityVote):
        foreign_key = next(iter(model.__table__.c.vulnerability_id.foreign_keys))
        assert foreign_key.ondelete == "CASCADE"


def test_tables_made_by_create_all_are_reused_and_the_seed_runs_once() -> None:
    module = _load_migration()
    tree = ast.parse(MIGRATION.read_text(encoding="utf-8"))
    bodies = {node.name: ast.unparse(node) for node in tree.body if isinstance(node, ast.FunctionDef)}
    assert "if VULNERABILITY not in _tables()" in bodies["_create_vulnerability"]
    for table in ("RECORD", "PRODUCT", "VOTE", "SYNC_STATE"):
        assert f"if {table} not in tables" in bodies["_create_children"]
    assert "WHERE NOT EXISTS (SELECT 1 FROM data_provider WHERE api_type = 'GCVE')" in bodies["_seed_provider"]
    assert settings.clean_config(module.PROVIDER_CONFIG) == module.PROVIDER_CONFIG
    assert module.PROVIDER_CONFIG["enabled"] is False


# --- API and scheduler -------------------------------------------------------------------


def test_reading_needs_assess_access_and_marking_assess_update() -> None:
    source = Path(gcve_api.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    permissions = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for method in node.body:
                if isinstance(method, ast.FunctionDef):
                    for decorator in method.decorator_list:
                        if isinstance(decorator, ast.Call) and getattr(decorator.func, "id", None) == "auth_required":
                            permissions[f"{node.name}.{method.name}"] = decorator.args[0].value
    assert permissions["GcveVulnerabilities.get"] == "ASSESS_ACCESS"
    assert permissions["GcveVulnerabilityResource.get"] == "ASSESS_ACCESS"
    assert permissions["GcveVulnerabilityPart.get"] == "ASSESS_ACCESS"
    assert permissions["GcveVulnerabilityResource.put"] == "ASSESS_UPDATE"
    assert permissions["GcveGroupAction.put"] == "ASSESS_UPDATE"
    assert permissions["GcveSync.post"] == "CONFIG_DATA_PROVIDER_UPDATE"
    assert permissions["GcveSources.get"] == "CONFIG_DATA_PROVIDER_ACCESS"
    assert not any(name.endswith(".delete") for name in permissions)  # the data stays upstream


def test_the_scheduler_runs_the_feed() -> None:
    scheduler = (CORE_ROOT / "scheduler.py").read_text(encoding="utf-8")
    assert "gcve_manager.schedule(SchedulerManager, app)" in scheduler
