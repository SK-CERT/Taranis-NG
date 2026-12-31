"""The GCVE vulnerability feed of Assess.

- ``data_provider.config`` - type-specific settings of a data provider; for the GCVE provider
  its sources, sync interval, initial backfill, full-data retention and cache lifetime
- ``gcve_vulnerability`` - a vulnerability as Assess lists it, with the scores its filters and
  sorts use and the team's read/important/comments
- ``gcve_record`` - the upstream records (CVE, GHSA, GCVE, OSV) of a vulnerability, and the
  identifiers they mention, so a record arriving later finds its vulnerability
- ``gcve_vulnerability_product`` - vendors and products, for the vendor and product filters
- ``gcve_vulnerability_vote`` - per-user likes and dislikes
- ``gcve_sync_state`` - where the pull of each source has got to
- a GCVE data provider for db.gcve.eu, disabled: nothing is downloaded until an administrator
  enables it in Configuration > Data Providers

The names of the GCVE Numbering Authorities (gna-1 is CIRCL) come from the GNA directory whose
address is the GCVE_GNA_DIRECTORY_URL setting, which revision 6d1f0a9c3e25 adds.

A core started with the new models before this revision ran creates the tables itself
(``db.create_all()``), so every step checks what is already there and the upgrade can run again.

Revision ID: f667d7376f7f
Revises: e1a5c9d3f7b2
Create Date: 2026-11-07 12:00:00.000000

"""

import json

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "f667d7376f7f"
down_revision = "e1a5c9d3f7b2"
branch_labels = None
depends_on = None

VULNERABILITY = "gcve_vulnerability"
RECORD = "gcve_record"
PRODUCT = "gcve_vulnerability_product"
VOTE = "gcve_vulnerability_vote"
SYNC_STATE = "gcve_sync_state"

PROVIDER_CONFIG = {
    "enabled": False,
    "sources": ["cvelistv5", "github", "gna-*", "pysec", "osv_*"],
    "sync_interval_minutes": 30,
    "backfill_days": 3,
    "full_retention_days": 14,
    "cache_ttl_hours": 24,
}

VULNERABILITY_INDEXES = {
    "ix_gcve_vulnerability_updated": ["updated"],
    "ix_gcve_vulnerability_published": ["published"],
    "ix_gcve_vulnerability_cvss_score": ["cvss_score"],
    "ix_gcve_vulnerability_epss": ["epss"],
    "ix_gcve_vulnerability_last_synced": ["last_synced"],
}


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _indexes(table: str) -> set[str]:
    return {index["name"] for index in sa.inspect(op.get_bind()).get_indexes(table)}


def _add_config_column() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("data_provider")}
    if "config" not in columns:
        op.add_column("data_provider", sa.Column("config", sa.JSON(), nullable=True))


def _create_vulnerability() -> None:
    if VULNERABILITY not in _tables():
        op.create_table(
            VULNERABILITY,
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("canonical_id", sa.String(200), nullable=False),
            sa.Column("canonical_source", sa.String(64), nullable=True),
            sa.Column("kind", sa.String(8), nullable=False),
            sa.Column("state", sa.String(16), nullable=True),
            sa.Column("title", sa.String(), nullable=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("published", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated", sa.DateTime(timezone=True), nullable=True),
            sa.Column("first_seen", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_synced", sa.DateTime(timezone=True), nullable=True),
            sa.Column("assigner", sa.String(), nullable=True),
            sa.Column("cvss_score", sa.Float(), nullable=True),
            sa.Column("cvss_severity", sa.String(10), nullable=True),
            sa.Column("cvss_version", sa.String(4), nullable=True),
            sa.Column("cvss_vector", sa.String(), nullable=True),
            sa.Column("cvss_source", sa.String(10), nullable=True),
            sa.Column("epss", sa.Float(), nullable=True),
            sa.Column("epss_percentile", sa.Float(), nullable=True),
            sa.Column("epss_date", sa.String(10), nullable=True),
            sa.Column("ssvc_exploitation", sa.String(16), nullable=True),
            sa.Column("ssvc_automatable", sa.String(8), nullable=True),
            sa.Column("ssvc_technical_impact", sa.String(16), nullable=True),
            sa.Column("kev", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("kev_adp", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("kev_catalogs", sa.JSON(), nullable=True),
            sa.Column("kev_date", sa.DateTime(timezone=True), nullable=True),
            sa.Column("vex_vendors", sa.String(), nullable=True),
            sa.Column("vex_severity_rank", sa.Integer(), nullable=True),
            sa.Column("vex_known_affected", sa.Integer(), nullable=True),
            sa.Column("cwe_ids", sa.JSON(), nullable=True),
            sa.Column("read", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("important", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("likes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("dislikes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("relevance", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("comments", sa.Text(), nullable=True),
            sa.Column("is_slim", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("significance", sa.String(300), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("canonical_id"),
        )
    existing = _indexes(VULNERABILITY)
    for name, columns in VULNERABILITY_INDEXES.items():
        if name not in existing:
            op.create_index(name, VULNERABILITY, columns)


def _create_children() -> None:
    tables = _tables()
    if RECORD not in tables:
        op.create_table(
            RECORD,
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("key", sa.String(200), nullable=False),
            sa.Column("record_id", sa.String(200), nullable=False),
            sa.Column("source", sa.String(64), nullable=True),
            sa.Column("vulnerability_id", sa.Integer(), nullable=False),
            sa.Column("upstream_updated", sa.String(40), nullable=True),
            sa.Column("raw", sa.JSON(), nullable=True),
            sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["vulnerability_id"], [f"{VULNERABILITY}.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("key"),
        )
    if "ix_gcve_record_vulnerability_id" not in _indexes(RECORD):
        op.create_index("ix_gcve_record_vulnerability_id", RECORD, ["vulnerability_id"])

    if PRODUCT not in tables:
        op.create_table(
            PRODUCT,
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("vulnerability_id", sa.Integer(), nullable=False),
            sa.Column("vendor", sa.String(), nullable=True),
            sa.Column("product", sa.String(), nullable=False),
            sa.ForeignKeyConstraint(["vulnerability_id"], [f"{VULNERABILITY}.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
    existing = _indexes(PRODUCT)
    if "ix_gcve_vulnerability_product_vulnerability_id" not in existing:
        op.create_index("ix_gcve_vulnerability_product_vulnerability_id", PRODUCT, ["vulnerability_id"])
    if "ix_gcve_vulnerability_product_vendor_lower" not in existing:
        op.create_index("ix_gcve_vulnerability_product_vendor_lower", PRODUCT, [sa.text("lower(vendor)")])
    if "ix_gcve_vulnerability_product_product_lower" not in existing:
        op.create_index("ix_gcve_vulnerability_product_product_lower", PRODUCT, [sa.text("lower(product)")])

    if VOTE not in tables:
        op.create_table(
            VOTE,
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("vulnerability_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("like", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("dislike", sa.Boolean(), nullable=False, server_default="false"),
            sa.ForeignKeyConstraint(["vulnerability_id"], [f"{VULNERABILITY}.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["user.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("vulnerability_id", "user_id", name="uq_gcve_vulnerability_vote_user"),
        )
    if "ix_gcve_vulnerability_vote_vulnerability_id" not in _indexes(VOTE):
        op.create_index("ix_gcve_vulnerability_vote_vulnerability_id", VOTE, ["vulnerability_id"])

    if SYNC_STATE not in tables:
        op.create_table(
            SYNC_STATE,
            sa.Column("source", sa.String(64), nullable=False),
            sa.Column("watermark", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_status", sa.String(16), nullable=True),
            sa.Column("last_error", sa.String(), nullable=True),
            sa.Column("last_count", sa.Integer(), nullable=True),
            sa.PrimaryKeyConstraint("source"),
        )


def _seed_provider() -> None:
    """Add the db.gcve.eu provider, disabled, unless a GCVE provider exists already.

    Databases built by this migration chain allow one provider per type (``api_type`` is
    unique since ``6a7431435320``), so an existing one is left as it is.
    """
    op.get_bind().execute(
        sa.text(
            "INSERT INTO data_provider (name, api_type, api_url, api_key, user_agent, web_url, config, updated_by, updated_at) "
            "SELECT :name, 'GCVE', :api_url, '', :user_agent, :web_url, CAST(:config AS JSON), 'system-migration', now() "
            "WHERE NOT EXISTS (SELECT 1 FROM data_provider WHERE api_type = 'GCVE')",
        ),
        {
            "name": "GCVE (db.gcve.eu)",
            "api_url": "https://db.gcve.eu/api/",
            "user_agent": "Taranis-NG (+https://github.com/SK-CERT/Taranis-NG)",
            "web_url": "https://db.gcve.eu/vuln/",
            "config": json.dumps(PROVIDER_CONFIG),
        },
    )


def upgrade() -> None:
    """Create the GCVE tables, the provider config column and the db.gcve.eu provider."""
    _add_config_column()
    _create_vulnerability()
    _create_children()
    _seed_provider()


def downgrade() -> None:
    """Drop the GCVE tables, the GCVE providers and the provider config column."""
    tables = _tables()
    for table in (SYNC_STATE, VOTE, PRODUCT, RECORD, VULNERABILITY):
        if table in tables:
            op.drop_table(table)
    op.get_bind().execute(sa.text("DELETE FROM data_provider WHERE api_type = 'GCVE'"))
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("data_provider")}
    if "config" in columns:
        op.drop_column("data_provider", "config")
