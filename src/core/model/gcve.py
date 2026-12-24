"""Vulnerabilities from the GCVE feed, shown in their own tab of Assess.

A vulnerability (:class:`GcveVulnerability`) is what an analyst triages. It is described by one
or more upstream records (:class:`GcveRecord`): a CVE, the GHSA and OSV advisories that name it
as an alias, the GCVE-native record a GNA published for it. Records the feed merely mentions
are kept as references (no source, no data), so that a record arriving later finds the
vulnerability it belongs to.

The upstream data is kept in full for a configurable period. After that a vulnerability someone
starred, voted on or commented on keeps its scalar columns (what the list and its filters need)
and loses the records' data, which is downloaded again when it is opened; every other
vulnerability is deleted (see :mod:`managers.gcve.sync`).

Read, important and the comments are shared by the whole team; votes are per user, as they are
for news items.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import sqlalchemy as sa
from managers.db_manager import db
from shared.common import TZ

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from flask_sqlalchemy.model import Model
    from model.user import User
    from sqlalchemy.orm import Query

KINDS = ("CVE", "GCVE", "GHSA", "OSV")
SEVERITIES = ("NONE", "LOW", "MEDIUM", "HIGH", "CRITICAL")
VEX_SEVERITIES = {"LOW": 1, "MODERATE": 2, "IMPORTANT": 3, "CRITICAL": 4}
SSVC_EXPLOITATION = ("none", "poc", "active")
SSVC_AUTOMATABLE = ("yes", "no")
SSVC_TECHNICAL_IMPACT = ("partial", "total")
RANGES = ("TODAY", "WEEK", "MONTH", "LAST_7_DAYS", "LAST_31_DAYS")
HIDDEN_STATES = ("REJECTED", "WITHDRAWN")
# Newest first by publication: an old CVE that GCVE touches again does not jump to the top.
DEFAULT_SORT = "PUBLISHED_DESC"
MAX_LIMIT = 200
LIST_DESCRIPTION_LENGTH = 1200
LIST_PRODUCTS = 5
SLIM_DESCRIPTION_LENGTH = 500


class GcveVulnerability(db.Model):
    """A vulnerability from the GCVE feed: one row per CVE, GHSA, GCVE or OSV identifier shown."""

    __tablename__ = "gcve_vulnerability"

    id = db.Column(db.Integer, primary_key=True)
    canonical_id = db.Column(db.String(200), nullable=False, unique=True)
    canonical_source = db.Column(db.String(64))
    kind = db.Column(db.String(8), nullable=False, default="CVE")
    state = db.Column(db.String(16))
    title = db.Column(db.String())
    description = db.Column(db.Text())
    published = db.Column(db.DateTime(timezone=True))
    updated = db.Column(db.DateTime(timezone=True))
    first_seen = db.Column(db.DateTime(timezone=True))
    last_synced = db.Column(db.DateTime(timezone=True))
    assigner = db.Column(db.String())

    cvss_score = db.Column(db.Float)
    cvss_severity = db.Column(db.String(10))
    cvss_version = db.Column(db.String(4))
    cvss_vector = db.Column(db.String())
    cvss_source = db.Column(db.String(10))

    epss = db.Column(db.Float)
    epss_percentile = db.Column(db.Float)
    epss_date = db.Column(db.String(10))

    ssvc_exploitation = db.Column(db.String(16))
    ssvc_automatable = db.Column(db.String(8))
    ssvc_technical_impact = db.Column(db.String(16))

    # Listed in a KEV catalog: by CISA-ADP in the record (kev_adp) or by a catalog the KEV
    # pull saw asserting exploitation (kev_catalogs, their origin UUIDs).
    kev = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    kev_adp = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    kev_catalogs = db.Column(db.JSON)
    kev_date = db.Column(db.DateTime(timezone=True))

    vex_vendors = db.Column(db.String())
    vex_severity_rank = db.Column(db.Integer)
    vex_known_affected = db.Column(db.Integer)
    cwe_ids = db.Column(db.JSON)

    read = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    important = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    likes = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    dislikes = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    relevance = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    comments = db.Column(db.Text(), default="")

    is_slim = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    significance = db.Column(db.String(300))

    records = db.relationship("GcveRecord", back_populates="vulnerability", cascade="all, delete-orphan", passive_deletes=True)
    products = db.relationship(
        "GcveVulnerabilityProduct",
        back_populates="vulnerability",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="GcveVulnerabilityProduct.id",
    )
    votes = db.relationship("GcveVulnerabilityVote", cascade="all, delete-orphan", passive_deletes=True)

    __table_args__ = (
        db.Index("ix_gcve_vulnerability_updated", "updated"),
        db.Index("ix_gcve_vulnerability_published", "published"),
        db.Index("ix_gcve_vulnerability_cvss_score", "cvss_score"),
        db.Index("ix_gcve_vulnerability_epss", "epss"),
        db.Index("ix_gcve_vulnerability_last_synced", "last_synced"),
    )

    def __init__(self, canonical_id: str) -> None:
        """Create an empty vulnerability; :mod:`managers.gcve.sync` fills it."""
        now = datetime.now(TZ)
        self.canonical_id = canonical_id
        self.kind = "CVE"
        self.first_seen = now
        self.last_synced = now
        self.read = False
        self.important = False
        self.likes = 0
        self.dislikes = 0
        self.relevance = 0
        self.comments = ""
        self.kev = False
        self.kev_adp = False
        self.is_slim = False

    @classmethod
    def find(cls, vulnerability_id: int) -> GcveVulnerability | None:
        """Find a vulnerability by ID."""
        return db.session.get(cls, vulnerability_id)

    @property
    def touched(self) -> bool:
        """Whether somebody marked it: such a vulnerability is slimmed, never deleted."""
        return bool(self.important or self.likes or self.dislikes or (self.comments or "").strip())

    @property
    def vex_vendor_list(self) -> list[str]:
        """The vendors with a VEX statement."""
        return [vendor for vendor in (self.vex_vendors or "").split(",") if vendor]

    # --- user actions --------------------------------------------------------------------

    def vote(self, value: int, user_id: int) -> None:
        """Toggle the user's like (value > 0) or dislike, as news items do."""
        vote = GcveVulnerabilityVote.find(self.id, user_id)
        if vote is None:
            vote = GcveVulnerabilityVote(self.id, user_id)
            db.session.add(vote)
        if value > 0:
            vote.like = not vote.like
            if vote.like:
                vote.dislike = False
        else:
            vote.dislike = not vote.dislike
            if vote.dislike:
                vote.like = False
        db.session.flush()
        self.recount_votes()

    def recount_votes(self) -> None:
        """Count the votes again (after a vote or a merge)."""
        likes, dislikes = (
            db.session.query(
                sa.func.count().filter(GcveVulnerabilityVote.like.is_(True)),
                sa.func.count().filter(GcveVulnerabilityVote.dislike.is_(True)),
            )
            .filter(GcveVulnerabilityVote.vulnerability_id == self.id)
            .one()
        )
        self.likes = likes or 0
        self.dislikes = dislikes or 0
        self.relevance = self.likes - self.dislikes

    def apply(self, data: Mapping, user_id: int) -> None:
        """Apply a change from the GUI: an explicit read/important value, a vote, comments.

        Unlike news items the values are explicit rather than toggles, so a repeated request
        does not undo itself.
        """
        if "read" in data:
            self.read = bool(data["read"])
        if "important" in data:
            self.important = bool(data["important"])
        if "vote" in data:
            self.vote(int(data["vote"]), user_id)
        if "comments" in data:
            self.comments = clean_comments(str(data["comments"] or ""))

    @classmethod
    def group_action(cls, action: str, ids: list[int], user_id: int) -> int:
        """Apply READ, UNREAD, IMPORTANT, UNIMPORTANT, LIKE or DISLIKE to several vulnerabilities.

        READ and IMPORTANT set the flag unless every selected one has it already, in which case
        they clear it (the toggle the multi-select toolbar of news items offers).

        Returns:
            The number of vulnerabilities changed.
        """
        items = cls.query.filter(cls.id.in_(ids)).all() if ids else []
        if action in ("READ", "IMPORTANT"):
            column = action.lower()
            value = not all(getattr(item, column) for item in items)
            for item in items:
                setattr(item, column, value)
        elif action in ("LIKE", "DISLIKE"):
            for item in items:
                item.vote(1 if action == "LIKE" else -1, user_id)
        else:
            msg = f"Unknown action {action}"
            raise ValueError(msg)
        db.session.commit()
        return len(items)

    # --- listing -------------------------------------------------------------------------

    @staticmethod
    def parse_filters(args: Mapping) -> dict:
        """Read the list filters from the query string, dropping what is not understood."""

        def values(name: str, allowed: tuple[str, ...], *, upper: bool = True) -> list[str]:
            getlist = getattr(args, "getlist", None)
            raw = getlist(name) if callable(getlist) else [args.get(name)]
            result = []
            for chunk in raw:
                for value in str(chunk or "").split(","):
                    value = value.strip().upper() if upper else value.strip().lower()  # noqa: PLW2901
                    if value in allowed and value not in result:
                        result.append(value)
            return result

        def number(name: str, low: float, high: float) -> float | None:
            try:
                value = float(args.get(name))
            except (TypeError, ValueError):
                return None
            return min(max(value, low), high)

        def three_state(name: str) -> bool | None:
            value = str(args.get(name) or "").lower()
            return True if value == "true" else False if value == "false" else None

        def names(name: str) -> list[str]:
            getlist = getattr(args, "getlist", None)
            raw = getlist(name) if callable(getlist) else [args.get(name)]
            return [str(value).strip() for value in raw if value and str(value).strip()][:50]

        filters: dict = {
            "search": str(args.get("search") or "").strip()[:200],
            "read": three_state("read"),
            "important": three_state("important"),
            "relevant": three_state("relevant"),
            "kev": three_state("kev"),
            "commented": three_state("commented"),
            "vex_known_affected": three_state("vex_known_affected"),
            "rejected": three_state("rejected"),
            "kind": values("kind", KINDS),
            "severity": values("severity", (*SEVERITIES, "UNSCORED")),
            "cvss_min": number("cvss_min", 0, 10),
            "cvss_max": number("cvss_max", 0, 10),
            "epss_min": number("epss_min", 0, 1),
            "epss_max": number("epss_max", 0, 1),
            "vex_vendor": [vendor.lower() for vendor in names("vex_vendor")],
            "vex_severity": values("vex_severity", tuple(VEX_SEVERITIES)),
            "ssvc_exploitation": values("ssvc_exploitation", SSVC_EXPLOITATION, upper=False),
            "ssvc_automatable": values("ssvc_automatable", SSVC_AUTOMATABLE, upper=False),
            "ssvc_technical_impact": values("ssvc_technical_impact", SSVC_TECHNICAL_IMPACT, upper=False),
            "vendor": names("vendor"),
            "product": names("product"),
            "range": str(args.get("range") or "").upper() if str(args.get("range") or "").upper() in RANGES else None,
            "sort": str(args.get("sort") or DEFAULT_SORT).upper(),
        }
        return filters

    @classmethod
    def _filtered(cls, filters: dict) -> Query:
        query = cls.query
        if filters["search"]:
            pattern = "%" + filters["search"].lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            matches = [
                sa.func.lower(cls.canonical_id).like(pattern, escape="\\"),
                sa.func.lower(cls.title).like(pattern, escape="\\"),
                sa.func.lower(cls.description).like(pattern, escape="\\"),
                sa.exists().where(GcveRecord.vulnerability_id == cls.id, GcveRecord.key.like(pattern, escape="\\")),
                sa.exists().where(
                    GcveVulnerabilityProduct.vulnerability_id == cls.id,
                    sa.or_(
                        sa.func.lower(GcveVulnerabilityProduct.vendor).like(pattern, escape="\\"),
                        sa.func.lower(GcveVulnerabilityProduct.product).like(pattern, escape="\\"),
                    ),
                ),
            ]
            if filters.get("search_keys"):
                # The records an identifier stored nowhere names: an EUVD or RHSA identifier resolved to its CVEs.
                matches.append(sa.exists().where(GcveRecord.vulnerability_id == cls.id, GcveRecord.key.in_(filters["search_keys"])))
            query = query.filter(sa.or_(*matches))
        if filters.get("rejected") is True:
            query = query.filter(cls.state.in_(HIDDEN_STATES))
        else:
            # Rejected CVEs and withdrawn advisories only show when asked for.
            query = query.filter(sa.or_(cls.state.is_(None), cls.state.notin_(HIDDEN_STATES)))
        for name in ("read", "important", "kev"):
            if filters[name] is not None:
                query = query.filter(getattr(cls, name).is_(filters[name]))
        if filters["relevant"] is True:
            query = query.filter(cls.likes > 0)
        elif filters["relevant"] is False:
            query = query.filter(cls.dislikes > 0)
        if filters["commented"] is True:
            query = query.filter(sa.func.coalesce(cls.comments, "") != "")
        elif filters["commented"] is False:
            query = query.filter(sa.func.coalesce(cls.comments, "") == "")
        if filters["kind"]:
            query = query.filter(cls.kind.in_(filters["kind"]))
        if filters["severity"]:
            severities = [severity for severity in filters["severity"] if severity != "UNSCORED"]
            conditions = [cls.cvss_severity.in_(severities)] if severities else []
            if "UNSCORED" in filters["severity"]:
                conditions.append(cls.cvss_score.is_(None))
            query = query.filter(sa.or_(*conditions))
        if filters["cvss_min"] is not None and filters["cvss_min"] > 0:
            query = query.filter(cls.cvss_score >= filters["cvss_min"])
        if filters["cvss_max"] is not None and filters["cvss_max"] < 10:  # noqa: PLR2004 - the top of the CVSS scale
            query = query.filter(cls.cvss_score <= filters["cvss_max"])
        if filters["epss_min"] is not None and filters["epss_min"] > 0:
            query = query.filter(cls.epss >= filters["epss_min"])
        if filters["epss_max"] is not None and filters["epss_max"] < 1:
            query = query.filter(cls.epss <= filters["epss_max"])
        if filters["vex_vendor"]:
            query = query.filter(sa.or_(*[cls.vex_vendors.like(f"%,{vendor.replace('%', '')},%") for vendor in filters["vex_vendor"]]))
        if filters["vex_severity"]:
            query = query.filter(cls.vex_severity_rank.in_([VEX_SEVERITIES[severity] for severity in filters["vex_severity"]]))
        if filters["vex_known_affected"] is True:
            query = query.filter(cls.vex_known_affected > 0)
        elif filters["vex_known_affected"] is False:
            query = query.filter(sa.func.coalesce(cls.vex_known_affected, 0) == 0)
        for name in ("ssvc_exploitation", "ssvc_automatable", "ssvc_technical_impact"):
            if filters[name]:
                query = query.filter(getattr(cls, name).in_(filters[name]))
        for name in ("vendor", "product"):
            if filters[name]:
                column = getattr(GcveVulnerabilityProduct, name)
                query = query.filter(
                    sa.exists().where(
                        GcveVulnerabilityProduct.vulnerability_id == cls.id,
                        sa.func.lower(column).in_([value.lower() for value in filters[name]]),
                    ),
                )
        if filters["range"]:
            query = query.filter(cls.published >= range_start(filters["range"]))
        return query

    @classmethod
    def _sorted(cls, query: Query, sort: str) -> Query:
        columns = {
            "UPDATED": cls.updated,
            "PUBLISHED": cls.published,
            "CVSS": cls.cvss_score,
            "EPSS": cls.epss,
            "VEX_SEVERITY": cls.vex_severity_rank,
            "VEX_AFFECTED": cls.vex_known_affected,
            "RELEVANCE": cls.relevance,
        }
        name, _, direction = sort.rpartition("_")
        column = columns.get(name)
        if column is None:
            column, direction = cls.published, "DESC"
        if direction == "ASC":
            return query.order_by(column.asc().nulls_last(), cls.id.asc())
        return query.order_by(column.desc().nulls_last(), cls.id.desc())

    @classmethod
    def get_list(cls, filters: dict, offset: int, limit: int) -> tuple[list[GcveVulnerability], int]:
        """A page of vulnerabilities and how many match the filters."""
        query = cls._filtered(filters)
        total = query.count()
        items = cls._sorted(query, filters["sort"]).offset(max(offset, 0)).limit(min(max(limit, 1), MAX_LIMIT)).all()
        return items, total

    @classmethod
    def get_list_json(cls, filters: dict, offset: int, limit: int, user: User, web_url: str | None) -> dict:
        """A page of vulnerabilities as the list shows them, with the user's own votes."""
        items, total = cls.get_list(filters, offset, limit)
        return {"total_count": total, "items": cls.cards(items, user, web_url)}

    @classmethod
    def cards(cls, items: list[GcveVulnerability], user: User, web_url: str | None) -> list[dict]:
        """Vulnerabilities as cards show them: with the user's votes, first products and other IDs."""
        ids = [item.id for item in items]
        votes = {}
        products: dict[int, list[GcveVulnerabilityProduct]] = {}
        counts: dict[int, int] = {}
        aliases: dict[int, list[str]] = {}
        if ids:
            votes = {
                vote.vulnerability_id: vote
                for vote in GcveVulnerabilityVote.query.filter(
                    GcveVulnerabilityVote.vulnerability_id.in_(ids),
                    GcveVulnerabilityVote.user_id == user.id,
                )
            }
            for product in GcveVulnerabilityProduct.query.filter(GcveVulnerabilityProduct.vulnerability_id.in_(ids)).order_by(
                GcveVulnerabilityProduct.id,
            ):
                counts[product.vulnerability_id] = counts.get(product.vulnerability_id, 0) + 1
                if len(products.setdefault(product.vulnerability_id, [])) < LIST_PRODUCTS:
                    products[product.vulnerability_id].append(product)
            for vulnerability_id, record_id in db.session.execute(cls.record_ids(ids)):
                aliases.setdefault(vulnerability_id, []).append(record_id)
        result = []
        for item in items:
            vote = votes.get(item.id)
            entry = item.to_list_dict(web_url)
            entry["me_like"] = bool(vote and vote.like)
            entry["me_dislike"] = bool(vote and vote.dislike)
            entry["products"] = [{"vendor": product.vendor, "product": product.product} for product in products.get(item.id, [])]
            entry["products_count"] = counts.get(item.id, 0)
            entry["other_ids"] = [identifier for identifier in aliases.get(item.id, []) if identifier.lower() != item.canonical_id.lower()]
            result.append(entry)
        return result

    @staticmethod
    def record_ids(ids: list[int]) -> sa.Select:
        """The identifiers of the records of some vulnerabilities, oldest record first.

        Two columns only: loading the records themselves brings their data along, up to hundreds
        of kilobytes each, for a list that shows an identifier.
        """
        return (
            sa.select(GcveRecord.vulnerability_id, GcveRecord.record_id).where(GcveRecord.vulnerability_id.in_(ids)).order_by(GcveRecord.id)
        )

    def to_list_dict(self, web_url: str | None) -> dict:
        """The vulnerability as a card shows it."""
        from managers.gcve import gna  # noqa: PLC0415 - keeps the managers out of model loading
        from managers.gcve.normalize import VEX_SEVERITY_LABEL, gcve0_id  # noqa: PLC0415 - keeps the cvss import out of model loading

        description = self.description or ""
        if len(description) > LIST_DESCRIPTION_LENGTH:
            description = description[: LIST_DESCRIPTION_LENGTH - 1].rstrip() + "…"
        base = (web_url or "").rstrip("/")
        return {
            "id": self.id,
            "canonical_id": self.canonical_id,
            "gcve0_id": gcve0_id(self.canonical_id) if self.kind == "CVE" else None,
            "kind": self.kind,
            "source": self.canonical_source,
            "state": self.state,
            "title": self.title,
            "description": description,
            "published": self.published.isoformat() if self.published else None,
            "updated": self.updated.isoformat() if self.updated else None,
            "assigner": self.assigner,
            "cvss_score": finite(self.cvss_score),
            "cvss_severity": self.cvss_severity,
            "cvss_version": self.cvss_version,
            "cvss_vector": self.cvss_vector,
            "epss": finite(self.epss),
            "epss_percentile": finite(self.epss_percentile),
            "ssvc_exploitation": self.ssvc_exploitation,
            "ssvc_automatable": self.ssvc_automatable,
            "ssvc_technical_impact": self.ssvc_technical_impact,
            "kev": bool(self.kev),
            "kev_date": self.kev_date.isoformat() if self.kev_date else None,
            "vex_vendors": self.vex_vendor_list,
            "vex_severity": VEX_SEVERITY_LABEL.get(self.vex_severity_rank) if self.vex_severity_rank else None,
            "vex_known_affected": self.vex_known_affected,
            "cwe_ids": list(self.cwe_ids or []),
            "read": bool(self.read),
            "important": bool(self.important),
            "likes": self.likes or 0,
            "dislikes": self.dislikes or 0,
            "relevance": self.relevance or 0,
            "comments": self.comments or "",
            "is_slim": bool(self.is_slim),
            "web_url": f"{base}/{self.canonical_id}" if base else None,
            # The GNA a GCVE-native record comes from (gna-1 is CIRCL), from the GCVE directory.
            "source_gna": gna.describe(self.canonical_source),
        }

    @classmethod
    def facets(cls, field: str, search: str, vendors: list[str] | None = None, limit: int = 50) -> list[dict]:
        """The vendors or products to pick from, most frequent first."""
        column = GcveVulnerabilityProduct.vendor if field == "vendor" else GcveVulnerabilityProduct.product
        query = db.session.query(column, sa.func.count(sa.distinct(GcveVulnerabilityProduct.vulnerability_id)).label("count")).filter(
            column.isnot(None),
        )
        if search:
            query = query.filter(sa.func.lower(column).like("%" + search.lower().replace("%", "") + "%"))
        if field == "product" and vendors:
            query = query.filter(sa.func.lower(GcveVulnerabilityProduct.vendor).in_([vendor.lower() for vendor in vendors]))
        rows = query.group_by(column).order_by(sa.desc("count"), column).limit(min(max(limit, 1), 200)).all()
        return [{"value": value, "count": count} for value, count in rows]

    @classmethod
    def unread_count(cls) -> int:
        """How many vulnerabilities nobody has read yet (rejected ones do not count)."""
        return cls.query.filter(cls.read.is_(False), sa.or_(cls.state.is_(None), cls.state.notin_(HIDDEN_STATES))).count()


def finite(value: float | None) -> float | None:
    """A score as JSON can carry it: NaN and infinity, which a float column holds, are no score."""
    return value if value is None or math.isfinite(value) else None


def clean_comments(html: str) -> str:
    """Comments as stored: the markup the rich-text editor writes, links only to the web or mail."""
    if not html.strip():
        return ""
    from bs4 import BeautifulSoup  # noqa: PLC0415 - only needed when comments are saved
    from shared.common import sanitize_content_html  # noqa: PLC0415

    soup = BeautifulSoup(sanitize_content_html(html, ""), "html.parser")
    for link in soup.find_all("a", href=True):
        if not str(link["href"]).strip().lower().startswith(("http://", "https://", "mailto:")):
            del link["href"]
    return str(soup).strip()


def range_start(name: str) -> datetime:
    """The start of a day range of the toolbar (the ranges news items offer)."""
    now = datetime.now(TZ)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if name == "WEEK":
        return today - timedelta(days=today.weekday())
    if name == "MONTH":
        return today.replace(day=1)
    if name == "LAST_7_DAYS":
        return now - timedelta(days=7)
    if name == "LAST_31_DAYS":
        return now - timedelta(days=31)
    return today


class GcveRecord(db.Model):
    """An upstream record of a vulnerability, or a reference to one the feed only mentioned."""

    __tablename__ = "gcve_record"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(200), nullable=False, unique=True)
    record_id = db.Column(db.String(200), nullable=False)
    source = db.Column(db.String(64))
    vulnerability_id = db.Column(db.Integer, db.ForeignKey("gcve_vulnerability.id", ondelete="CASCADE"), nullable=False, index=True)
    upstream_updated = db.Column(db.String(40))
    raw = db.Column(db.JSON)
    synced_at = db.Column(db.DateTime(timezone=True))

    vulnerability = db.relationship("GcveVulnerability", back_populates="records")

    def __init__(self, key: str, record_id: str, source: str | None = None) -> None:
        """Create a record (or a reference, without a source)."""
        self.key = key
        self.record_id = record_id
        self.source = source

    @classmethod
    def find_by_keys(cls, keys: list[str]) -> list[GcveRecord]:
        """The records with any of the given keys."""
        return cls.query.filter(cls.key.in_(keys)).all() if keys else []


class GcveVulnerabilityProduct(db.Model):
    """A vendor and product a vulnerability affects, for the vendor and product filters."""

    __tablename__ = "gcve_vulnerability_product"

    id = db.Column(db.Integer, primary_key=True)
    vulnerability_id = db.Column(db.Integer, db.ForeignKey("gcve_vulnerability.id", ondelete="CASCADE"), nullable=False, index=True)
    vendor = db.Column(db.String())
    product = db.Column(db.String(), nullable=False)

    vulnerability = db.relationship("GcveVulnerability", back_populates="products")

    __table_args__ = (
        db.Index("ix_gcve_vulnerability_product_vendor_lower", sa.func.lower(vendor)),
        db.Index("ix_gcve_vulnerability_product_product_lower", sa.func.lower(product)),
    )

    def __init__(self, vendor: str | None, product: str) -> None:
        """Create a product row."""
        self.vendor = vendor
        self.product = product


class GcveVulnerabilityVote(db.Model):
    """A user's like or dislike of a vulnerability."""

    __tablename__ = "gcve_vulnerability_vote"

    id = db.Column(db.Integer, primary_key=True)
    vulnerability_id = db.Column(db.Integer, db.ForeignKey("gcve_vulnerability.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    like = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    dislike = db.Column(db.Boolean, nullable=False, default=False, server_default="false")

    __table_args__ = (db.UniqueConstraint("vulnerability_id", "user_id", name="uq_gcve_vulnerability_vote_user"),)

    def __init__(self, vulnerability_id: int, user_id: int) -> None:
        """Create an empty vote."""
        self.vulnerability_id = vulnerability_id
        self.user_id = user_id
        self.like = False
        self.dislike = False

    @classmethod
    def find(cls, vulnerability_id: int, user_id: int) -> GcveVulnerabilityVote | None:
        """The user's vote on a vulnerability."""
        return cls.query.filter_by(vulnerability_id=vulnerability_id, user_id=user_id).first()


class GcveSyncState(db.Model):
    """Where the pull of one source (or of the KEV catalogs, ``kev``) has got to."""

    __tablename__ = "gcve_sync_state"

    source = db.Column(db.String(64), primary_key=True)
    watermark = db.Column(db.DateTime(timezone=True))
    last_run_at = db.Column(db.DateTime(timezone=True))
    last_success_at = db.Column(db.DateTime(timezone=True))
    last_status = db.Column(db.String(16))
    last_error = db.Column(db.String())
    last_count = db.Column(db.Integer)

    def __init__(self, source: str) -> None:
        """Create the state of a source that was never pulled."""
        self.source = source

    @classmethod
    def get(cls, source: str) -> GcveSyncState:
        """The state of a source, created when missing (not yet added to the session)."""
        # The name is the key: cut here, the same row is found again the next time.
        source = source[: cls.source.type.length]
        return db.session.get(cls, source) or cls(source)

    @classmethod
    def summary(cls) -> dict:
        """What the provider list shows about the sync."""
        states = cls.query.order_by(cls.source).all()
        if not states:
            return {}
        runs = [state.last_run_at for state in states if state.last_run_at]
        successes = [state.last_success_at for state in states if state.last_success_at]
        errors = [{"source": state.source, "error": state.last_error} for state in states if state.last_status == "error"]
        return {
            "last_run_at": max(runs).isoformat() if runs else None,
            "last_success_at": max(successes).isoformat() if successes else None,
            "last_count": sum(state.last_count or 0 for state in states),
            "errors": errors,
            "sources": [
                {
                    "source": state.source,
                    "watermark": state.watermark.isoformat() if state.watermark else None,
                    "last_status": state.last_status,
                    "last_count": state.last_count,
                }
                for state in states
            ],
        }


# --- what the columns can hold -----------------------------------------------------------


def _fitting(length: int | None) -> Callable[..., object]:
    def fit(_target: object, value: object, _old: object, _initiator: object) -> object:
        if isinstance(value, str):
            value = value.replace("\x00", "")
            if length and len(value) > length:
                value = value[:length]
        return value

    return fit


def fit_text_columns(model: type[Model], identifiers: tuple[str, ...] = ()) -> None:
    """Make every text written to a model fit its column.

    The feed's values are stored as upstream wrote them: a state of twenty letters for a column
    of sixteen, a NUL character in a description. Postgres refuses the whole row for either, so
    a text is cut to its column's length and loses its NUL characters here, when the attribute
    is set, which is how the pull and the API write. Identifiers are left alone, since a cut one
    could be another record's: one that does not fit is not stored at all
    (``normalize.MAX_ID_LENGTH``).
    """
    for column in model.__table__.columns:
        if isinstance(column.type, sa.String) and column.name not in identifiers:
            sa.event.listen(getattr(model, column.name), "set", _fitting(column.type.length), retval=True)


fit_text_columns(GcveVulnerability, identifiers=("canonical_id",))
fit_text_columns(GcveRecord, identifiers=("key", "record_id"))
fit_text_columns(GcveVulnerabilityProduct)
fit_text_columns(GcveSyncState, identifiers=("source",))
