"""public-web shows reports in the visitor's language, and decides the same in every language.

Core shows a product in the language asked for with ``lang``: ``value`` is what to show, and a
choice constant keeps the value it was written with in ``source_value``. What the app and the
templates decide on - the TLP, what ``attrs`` compares - must read the written value, or a
translated "CLEAR" would hide a report. Reports are cached per language, a language picked with
``?lang=`` is carried into the page's links, and report text shown in another language than the
page's is marked with its own.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from cachelib import SimpleCache
from flask import Flask, g, render_template, url_for
from lib import web
from lib.report.product import build_product, displayable
from lib.report.renderer import ReportRenderer
from lib.web import cache as web_cache
from lib.web import site as web_site
from lib.web.taranis_client import TaranisClient

if TYPE_CHECKING:
    from types import ModuleType


def _attribute(key: str, value: str, source_value: str | None = None, attribute_type: str = "STRING") -> dict:
    attribute = {"key": key, "attribute_type": attribute_type, "value": value, "description": None, "multiple": False}
    if source_value is not None:
        attribute["source_value"] = source_value
    return attribute


def _slovak_product() -> dict:
    """A Czech report shown in Slovak, with translated constants and a translated affected system."""
    item = {
        "title": "Chyba v jadre",
        "type": "Vulnerability Report",
        "attributes": [
            _attribute("description", "Útočník môže spustiť kód."),
            _attribute("tlp", "TLP:CLEAR (sk)", "CLEAR", "ENUM"),
            _attribute("severity", "Vysoká", "High", "RADIO"),
        ],
    }
    return {
        "id": 7,
        "title": "Bulletin (sk)",
        "description": "Prehľad",
        "links": [],
        "created": "2026-10-01T10:00:00",
        "user": {"name": "Analyst", "username": "analyst"},
        "report_items": [item],
        "product_preset": {"id": 4, "title": "Bulletin"},
        "language": "sk",
        "available_languages": ["cs", "sk"],
    }


def test_decisions_read_what_was_written_and_the_page_shows_the_translation() -> None:
    product = build_product(_slovak_product())

    assert product["max_tlp"] == "CLEAR"
    assert displayable(product, vulnerability_only=True) == (True, "")
    item = product["body_items"][0]
    # Templates compare the constant as written, and show its translation.
    assert item["attrs"]["severity"] == "High"
    assert item["attrs_display"]["severity"] == "Vysoká"
    assert [field["value_list"] for field in item["fields"] if field["key"] == "severity"] == [["Vysoká"]]
    assert item["attrs"]["description"] == "Útočník môže spustiť kód."
    assert product["language"] == "sk"


def test_a_core_without_languages_is_read_as_before() -> None:
    data = _slovak_product()
    for item in data["report_items"]:
        for attribute in item["attributes"]:
            attribute["value"] = attribute.pop("source_value", attribute["value"])
    del data["language"], data["available_languages"]

    product = build_product(data)

    assert product["max_tlp"] == "CLEAR"
    assert product["body_items"][0]["attrs_display"] == product["body_items"][0]["attrs"]
    assert product["language"] is None


@pytest.mark.parametrize(("page_language", "marked"), [("cs", True), ("sk", False)])
def test_report_text_in_another_language_than_the_page_says_which(page_language: str, marked: bool) -> None:
    product = build_product(_slovak_product())

    detail = str(ReportRenderer([]).render(product, "detail", lang=page_language))
    summary = str(ReportRenderer([]).render(product, "summary", lang=page_language))

    assert ('lang="sk"' in detail) is marked
    assert ('lang="sk"' in summary) is marked


class _Response:
    status_code = 200

    @staticmethod
    def json() -> dict:
        return _slovak_product()


def test_the_client_asks_core_for_the_language() -> None:
    client = TaranisClient("https://core.example", "key")
    calls: list[dict] = []
    client._session.get = lambda url, **kwargs: calls.append({"url": url, **kwargs}) or _Response()

    client.get_product(7, web_id=3, language="sk")
    client.get_product(7)

    assert calls[0]["params"] == {"web_id": 3, "lang": "sk"}
    assert calls[1]["params"] is None


class _Client:
    """Core as the cache sees it: one product, shown in whatever language is asked for."""

    def __init__(self) -> None:
        self.languages: list[str | None] = []

    def list_published_products(self, offset: int, limit: int, **options: str | None) -> tuple[list[dict], int]:  # noqa: ARG002
        self.languages.append(options.get("language"))
        return [self._product(options.get("language"))], 1

    @staticmethod
    def get_report_templates() -> dict[str, list]:
        return {"items": [], "disabled_builtins": []}

    def get_product(self, product_id: int, web_id: int | None = None, language: str | None = None) -> dict:  # noqa: ARG002
        self.languages.append(language)
        return self._product(language)

    @staticmethod
    def _product(language: str | None) -> dict:
        return {**_slovak_product(), "title": f"Bulletin ({language})", "language": language}


def test_reports_are_cached_per_language(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(web_cache, "FileSystemCache", lambda **_options: SimpleCache())
    client = _Client()
    cache = web_cache.WebCache(client)

    assert cache.get_all_reports(3, "sk")[0]["title"] == "Bulletin (sk)"
    assert cache.get_all_reports(3, "en")[0]["title"] == "Bulletin (en)"
    report = cache.get_report("7", 3, "sk")
    assert report is not None
    assert report["title"] == "Bulletin (sk)"
    assert client.languages == ["sk", "en"]


WEB = {"id": 3, "hostname": "feed.example", "config": {"languages": ["cs", "en", "sk"], "default_language": "cs"}}


@pytest.mark.parametrize(
    ("query", "accept", "expected"),
    [
        ("?lang=sk", "en", ("sk", True)),
        ("", "en", ("en", False)),
        ("?lang=de", "", ("cs", False)),
        # Not a language tag: it names a catalog file and would be carried into links.
        ("?lang=../../x", "", ("cs", False)),
    ],
)
def test_the_language_is_picked_from_the_url_then_the_browser(query: str, accept: str, expected: tuple) -> None:
    app = Flask(__name__)
    with app.test_request_context(f"/{query}", headers={"Accept-Language": accept, "Host": "feed.example"}):
        site = web_site.load_site([WEB])

        assert (site.language, site.chosen) == expected


@pytest.fixture
def routes(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The app's routes, with the reports cache in memory rather than under /tmp."""
    monkeypatch.setattr(web_cache, "FileSystemCache", lambda **_options: SimpleCache())
    # Its client is made on import too, and needs the node's ApiKey.
    monkeypatch.setenv("PUBLIC_WEB_API_KEY", "test-key")
    from lib.web import routes  # noqa: PLC0415 - its cache is made on import

    return routes


def test_a_language_picked_in_the_url_lasts_beyond_one_page(routes: ModuleType) -> None:
    app = Flask(__name__)
    app.register_blueprint(routes.reports_bp)
    with app.test_request_context("/?lang=sk"):
        g.site = web_site.SiteContext(WEB, "sk", chosen=True)

        assert url_for("reports.show", report_id=7) == "/reports/7?lang=sk"
        assert url_for("reports.home", page=2) == "/?page=2&lang=sk"
        assert url_for("reports.branding", kind="logo") == "/branding/logo"

        g.site = web_site.SiteContext(WEB, "sk")
        assert url_for("reports.show", report_id=7) == "/reports/7"


def _bulletin() -> dict:
    """A bulletin shown in English: one report translated into English, one written in Czech only."""

    def item(title: str, language: str, description: str, exposed: str) -> dict:
        return {
            "title": title,
            "type": "Vulnerability Report",
            "language": language,
            "attributes": [
                _attribute("description", description),
                _attribute("tlp", "TLP:CLEAR", "CLEAR", "ENUM"),
                _attribute("affected_systems", "Linux: kernel; <6.1"),
                _attribute("cve", "CVE-2026-12345", attribute_type="CVE"),
                _attribute("exposure_date", exposed, attribute_type="DATE"),
            ],
        }

    return {
        "id": 7,
        "title": "Bulletin",
        "description": "",
        "links": ["https://example.test/advisory"],
        "created": "2026-10-01T10:00:00",
        "user": {"name": "Analyst", "username": "analyst"},
        "report_items": [
            item("Kernel flaw", "en", "An attacker can run code.", "2026.10.01"),
            item("Chyba v prohlížeči", "cs", "Útočník může spustit kód.", "2026.10.02"),
        ],
        "language": "en",
        "available_languages": ["cs", "en"],
    }


@pytest.fixture
def app(routes: ModuleType) -> Flask:  # noqa: ARG001 - importing the app needs what routes prepares
    from lib.web.app import app  # noqa: PLC0415 - its routes make their cache on import

    return app


def _page(app: Flask, routes: ModuleType, product: dict, language: str) -> str:
    """The report page for a visitor reading in ``language``, its whitespace collapsed."""
    with app.test_request_context("/reports/7"):
        g.site = web_site.SiteContext(WEB, language)
        report = build_product(product)
        html = render_template(
            "report.html",
            report=report,
            detail=ReportRenderer([]).render(report, "detail", **routes._render_options()),
            items=[],
            feedback_q=g.site.feedback_questions,
            warning_seen=None,
        )
    return " ".join(html.split())


def test_a_reports_own_phrases_are_in_its_language_and_only_the_page_in_the_visitors(app: Flask, routes: ModuleType) -> None:
    page = _page(app, routes, _bulletin(), "en")

    # The page around the reports is in the visitor's language.
    assert "Give feedback" in page
    # Each report's own phrases are in the language it is shown in: English where it was translated...
    assert "More information:</b>" in page
    assert "CVE-2026-12345 at <a" in page
    assert "The vulnerability was publicly disclosed 1. 10. 2026." in page
    # ...and Czech, marked as such, where nobody translated it.
    assert "Více informací:</b>" in page
    assert "CVE-2026-12345 na <a" in page
    assert "Zranitelnost byla veřejně oznámena 2. 10. 2026." in page
    assert 'id="accordionCVE-1">' in page
    assert 'id="accordionCVE-2" lang="cs">' in page


def test_a_report_in_another_language_than_the_pages_has_its_links_and_byline_in_it(app: Flask, routes: ModuleType) -> None:
    product = _bulletin()
    product.update(report_items=product["report_items"][1:], language="cs", available_languages=["cs"])

    page = _page(app, routes, product, "en")

    assert "This report is not available in this language, so it is shown in Czech." in page
    assert "Odkazy </h5>" in page
    assert "dne 1. 10. 2026." in page
    assert "More information" not in page


def test_a_homepage_entry_belongs_to_the_page_and_reads_in_its_language(app: Flask, routes: ModuleType) -> None:
    product = _bulletin()
    product.update(report_items=product["report_items"][1:], language="cs", available_languages=["cs"])

    with app.test_request_context("/"):
        g.site = web_site.SiteContext(WEB, "en")
        summary = str(ReportRenderer([]).render(build_product(product), "summary", **routes._render_options()))
    summary = " ".join(summary.split())

    # The report's title is marked as Czech, but the entry around it is the page's.
    assert '<h5 class="m-0 me-2 mb-1" lang="cs">' in summary
    assert "Published on 1. 10. 2026." in summary


def test_a_visitor_can_switch_the_page_to_each_language_the_web_offers(app: Flask) -> None:
    with app.test_request_context("/reports/7?items=1&lang=sk"):
        g.site = web_site.SiteContext(WEB, "sk", chosen=True)

        choices = web.language_choices()

    # Each named in itself, opening this same page - its other arguments kept - in that language.
    assert choices == [
        {"code": "cs", "name": "Čeština", "url": "/reports/7?items=1&lang=cs", "current": False},
        {"code": "en", "name": "English", "url": "/reports/7?items=1&lang=en", "current": False},
        {"code": "sk", "name": "Slovenčina", "url": "/reports/7?items=1&lang=sk", "current": True},
    ]


def test_the_report_page_offers_the_other_languages(app: Flask, routes: ModuleType) -> None:
    page = _page(app, routes, _bulletin(), "en")

    assert 'data-test="language-picker"' in page
    assert '<a class="dropdown-item" href="/reports/7?lang=cs" hreflang="cs" data-language-choice="cs" lang="cs">Čeština</a>' in page
    assert 'href="/reports/7?lang=en" hreflang="en" data-language-choice="en" lang="en" aria-current="true">English</a>' in page


def test_a_web_in_one_language_offers_no_choice(app: Flask) -> None:
    with app.test_request_context("/"):
        g.site = web_site.SiteContext({"id": 4, "config": {"languages": ["cs"], "default_language": "cs"}}, "cs")

        assert web.language_choices() == []


def test_a_page_read_from_an_unreviewed_ai_translation_warns_and_links_the_original(app: Flask, routes: ModuleType) -> None:
    page = _page(app, routes, {**_slovak_product(), "ai_translation": "unreviewed", "original_language": "cs"}, "sk")

    assert 'data-ai-translation="unreviewed"' in page
    assert "alert-warning" in page
    assert "Tento report bol preložený pomocou AI; preklad zatiaľ nikto neskontroloval. Pôvodný jazyk: " in page
    assert '<a class="alert-link" href="/reports/7?lang=cs" lang="cs">čeština</a>.' in page


def test_a_page_read_from_a_reviewed_ai_translation_says_a_person_reviewed_it(app: Flask, routes: ModuleType) -> None:
    page = _page(app, routes, {**_slovak_product(), "ai_translation": "reviewed", "original_language": "cs"}, "sk")

    assert 'data-ai-translation="reviewed"' in page
    assert "Tento report bol preložený pomocou AI a preklad skontroloval človek. Pôvodný jazyk: " in page
    assert "neskontroloval" not in page


def test_a_page_a_person_translated_has_no_ai_notice(app: Flask, routes: ModuleType) -> None:
    page = _page(app, routes, {**_slovak_product(), "ai_translation": None, "original_language": "cs"}, "sk")

    assert "data-ai-translation" not in page
    assert "pomocou AI" not in page


def test_an_original_the_web_does_not_offer_is_named_without_a_link(app: Flask, routes: ModuleType) -> None:
    page = _page(app, routes, {**_slovak_product(), "ai_translation": "unreviewed", "original_language": "pl"}, "en")

    assert "This report was translated by AI; nobody has reviewed the translation yet. Original language: pl." in page
    assert 'lang="pl"' not in page
