"""The "This week" range of the report list (Analyze) and the product list (Publish).

The week's Monday was worked out as a day of the current month (today's day minus the weekday),
so on the days of a month that come before its first Monday the lists answered 500
(``day is out of range``): on Friday 1 January 2027, for one. The Monday may lie in the month,
or the year, before.

No database: the queries are built in an application context and looked at, never run.
"""

from __future__ import annotations

import importlib
from datetime import datetime, tzinfo
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Self

import pytest
from flask import Flask
from managers import db_manager

for _module in sorted((Path(__file__).parents[1] / "model").glob("*.py")):
    if _module.stem != "__init__":
        importlib.import_module(f"model.{_module.stem}")

from model import product as product_module  # noqa: E402 - after every mapper is registered
from model import report_item as report_item_module  # noqa: E402
from model.product import Product  # noqa: E402
from model.report_item import ReportItem  # noqa: E402
from shared.common import TZ  # noqa: E402
from sqlalchemy.dialects import postgresql  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Iterator

USER = SimpleNamespace(id=5, roles=[])

# Today, and the Monday its week starts with.
WEEKS = [
    pytest.param((2027, 1, 1), (2026, 12, 28), id="Friday 1 January: the Monday is in the year before"),
    pytest.param((2026, 12, 3), (2026, 11, 30), id="Thursday the 3rd: the Monday is in the month before"),
    pytest.param((2026, 12, 6), (2026, 11, 30), id="Sunday the 6th: the last day before the first Monday"),
    pytest.param((2026, 12, 16), (2026, 12, 14), id="a Wednesday in the middle of a month"),
    pytest.param((2026, 12, 14), (2026, 12, 14), id="a Monday"),
]


@pytest.fixture
def built(monkeypatch: pytest.MonkeyPatch) -> Iterator[list]:
    """An application context, so the lists' queries can be built; each is kept instead of run."""
    queries: list = []
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
    db_manager.db.init_app(app)
    with app.app_context():
        query_class = type(db_manager.db.session.query(ReportItem))
        monkeypatch.setattr(query_class, "all", lambda query: queries.append(query) or [])
        monkeypatch.setattr(query_class, "count", lambda _query: 0)
        yield queries


def _today_is(monkeypatch: pytest.MonkeyPatch, module: object, today: tuple[int, int, int]) -> None:
    class Clock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> Self:
            return cls(*today, 10, 30, 15, 250, tzinfo=tz)

    monkeypatch.setattr(module, "datetime", Clock)


def _dates_asked_for(query: object) -> list[datetime]:
    return [value for value in query.statement.compile(dialect=postgresql.dialect()).params.values() if isinstance(value, datetime)]


@pytest.mark.parametrize(("today", "monday"), WEEKS)
def test_this_week_of_the_report_list_starts_on_its_monday(
    monkeypatch: pytest.MonkeyPatch,
    built: list,
    today: tuple[int, int, int],
    monday: tuple[int, int, int],
) -> None:
    _today_is(monkeypatch, report_item_module, today)

    assert ReportItem.get(None, {"range": "WEEK"}, 0, 50, USER) == ([], 0)

    (query,) = built
    assert _dates_asked_for(query) == [datetime(*monday, tzinfo=TZ)]


@pytest.mark.parametrize(("today", "monday"), WEEKS)
def test_this_week_of_the_product_list_starts_on_its_monday(
    monkeypatch: pytest.MonkeyPatch,
    built: list,
    today: tuple[int, int, int],
    monday: tuple[int, int, int],
) -> None:
    _today_is(monkeypatch, product_module, today)

    assert Product.get({"range": "WEEK"}, 0, 50, USER) == ([], 0)

    (query,) = built
    assert _dates_asked_for(query) == [datetime(*monday, tzinfo=TZ)]
