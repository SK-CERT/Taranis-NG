"""The settings of the GCVE data provider, kept in its ``config`` column."""

from __future__ import annotations

from dataclasses import dataclass, field

API_TYPE = "GCVE"
DEFAULT_API_URL = "https://db.gcve.eu/api/"
DEFAULT_WEB_URL = "https://db.gcve.eu/vuln/"
# What the instance pulls unless an administrator says otherwise: CVE records, GitHub's
# advisories, every GNA's GCVE-native records and the OSV ecosystems. Malicious-package
# reports (ossf_malicious_packages) are not vulnerabilities and stay out.
DEFAULT_SOURCES = ("cvelistv5", "github", "gna-*", "pysec", "osv_*")

DEFAULTS = {
    "enabled": False,
    "sources": list(DEFAULT_SOURCES),
    "sync_interval_minutes": 30,
    "backfill_days": 3,
    "full_retention_days": 14,
    "cache_ttl_hours": 24,
}
LIMITS = {
    "sync_interval_minutes": (5, 1440),
    "backfill_days": (1, 90),
    "full_retention_days": (1, 365),
    "cache_ttl_hours": (1, 720),
}
MAX_SOURCES = 100


@dataclass
class GcveSettings:
    """The validated settings of the provider."""

    enabled: bool = False
    sources: list[str] = field(default_factory=lambda: list(DEFAULT_SOURCES))
    sync_interval_minutes: int = 30
    backfill_days: int = 3
    full_retention_days: int = 14
    cache_ttl_hours: int = 24
    api_url: str = DEFAULT_API_URL
    web_url: str = DEFAULT_WEB_URL
    api_key: str | None = None
    user_agent: str | None = None


def clean_config(config: object) -> dict:
    """The provider's config with every value checked: unknown keys dropped, numbers clamped."""
    source = config if isinstance(config, dict) else {}
    result = dict(DEFAULTS)
    result["enabled"] = bool(source.get("enabled", DEFAULTS["enabled"]))
    sources = source.get("sources")
    if isinstance(sources, list):
        cleaned = []
        for value in sources:
            name = str(value or "").strip()
            if name and len(name) <= 64 and name not in cleaned:  # noqa: PLR2004 - the column width of a source
                cleaned.append(name)
        result["sources"] = cleaned[:MAX_SOURCES]
    for name, (low, high) in LIMITS.items():
        try:
            value = int(source.get(name, DEFAULTS[name]))
        except (TypeError, ValueError):
            value = int(DEFAULTS[name])
        result[name] = min(max(value, low), high)
    return result


def from_provider(provider: object | None) -> GcveSettings | None:
    """The settings of a data provider row, ``None`` when there is no GCVE provider."""
    if provider is None:
        return None
    config = clean_config(getattr(provider, "config", None))
    return GcveSettings(
        enabled=config["enabled"],
        sources=config["sources"],
        sync_interval_minutes=config["sync_interval_minutes"],
        backfill_days=config["backfill_days"],
        full_retention_days=config["full_retention_days"],
        cache_ttl_hours=config["cache_ttl_hours"],
        api_url=(getattr(provider, "api_url", None) or DEFAULT_API_URL).strip(),
        web_url=(getattr(provider, "web_url", None) or DEFAULT_WEB_URL).strip(),
        api_key=(getattr(provider, "api_key", None) or "").strip() or None,
        user_agent=(getattr(provider, "user_agent", None) or "").strip() or None,
    )
