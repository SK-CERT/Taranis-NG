"""add settings_user table.

Revision ID: f7cb2a18ff73
Revises: 146979f5f4c2
Create Date: 2025-09-29 14:18:16.589131

"""

import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session, declarative_base

Base = declarative_base()

# revision identifiers, used by Alembic.
revision = "f7cb2a18ff73"
down_revision = "146979f5f4c2"
branch_labels = None
depends_on = None


class SettingS2(Base):
    """Settings table."""

    __tablename__ = "settings"
    id = sa.Column(sa.Integer, primary_key=True)
    key = sa.Column(sa.String(40), unique=True, nullable=False)
    type = sa.Column(sa.String(1), unique=True, nullable=False)
    value = sa.Column(sa.String(), nullable=False)
    default_val = sa.Column(sa.String(), nullable=False)
    description = sa.Column(sa.String(), nullable=False)
    is_global = sa.Column(sa.Boolean(), nullable=False)
    options = sa.Column(sa.String(), nullable=False)
    updated_by = sa.Column(sa.String(), nullable=True)

    def __init__(self, key: str, set_type: str, value: str, description: str, is_global: bool, options: str) -> None:
        """Initialize setting."""
        self.id = None
        self.key = key
        self.type = set_type
        self.value = value
        self.default_val = value
        self.description = description
        self.is_global = is_global
        self.options = options
        self.updated_by = "system-migration"

    @staticmethod
    def add(session: Session, key: str, set_type: str, value: str, description: str, is_global: bool, options: str) -> None:
        """Add setting if not exists."""
        setting = session.query(SettingS2).filter_by(key=key).first()
        if not setting:
            session.add(SettingS2(key, set_type, value, description, is_global, options))


def upgrade() -> None:
    """Create settings_user table."""
    conn = op.get_bind()
    session = Session(bind=conn)

    inspector = inspect(conn)
    if "settings_user" in inspector.get_table_names():
        return

    op.create_table(
        "settings_user",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("settings_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["settings_id"], ["settings.id"], ondelete="CASCADE"),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], ondelete="CASCADE"),
        sa.Column("value", sa.String(), nullable=False),
        sa.Column("updated_at", postgresql.TIMESTAMP(), nullable=True, server_default=sa.func.current_timestamp()),
        sa.PrimaryKeyConstraint("id", name="settings_user_pkey"),
        sa.UniqueConstraint("settings_id", "user_id", name="settings_user_settings_id_user_id_uniq"),
    )

    op.add_column("settings", sa.Column("is_global", sa.Boolean(), nullable=False, server_default=sa.sql.expression.true()))
    op.add_column("settings", sa.Column("options", sa.String()))
    op.alter_column("settings", "updated_at", existing_type=postgresql.TIMESTAMP(), nullable=True, server_default=sa.func.current_timestamp())

    SettingS2.add(session, "SPELLCHECK", "B", "true", "Spellcheck", is_global=False, options="")
    SettingS2.add(session, "DARK_THEME", "B", "false", "Dark theme", is_global=False, options="")
    options = [
        {"id": "en", "txt": "English"},
        {"id": "cs", "txt": "Czech"},
        {"id": "sk", "txt": "Slovak"},
    ]
    SettingS2.add(session, "LANGUAGE", "S", "en", "Language", is_global=False, options=json.dumps(options))

    session.commit()

    # Migrate user_profile_word_list -> user_word_list
    if "user_word_list" in inspector.get_table_names():
        return

    op.create_table(
        "user_word_list",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("word_list_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], name="fk_user_word_list_user"),
        sa.ForeignKeyConstraint(["word_list_id"], ["word_list.id"], name="fk_user_word_list_word_list"),
        sa.PrimaryKeyConstraint("user_id", "word_list_id", name="user_word_list_pkey"),
    )
    if "user_profile_word_list" in inspector.get_table_names():
        conn.execute(
            sa.text("DELETE FROM user_word_list"),
        )
        conn.execute(
            sa.text(
                """
                INSERT INTO user_word_list (user_id, word_list_id)
                SELECT "user".id, uwl.word_list_id FROM "user"
                JOIN user_profile up ON up.id = "user".profile_id
                JOIN user_profile_word_list uwl ON uwl.user_profile_id = up.id
                 """,
            ),
        )
        op.drop_table("user_profile_word_list")

    if "user_profile" in inspector.get_table_names():
        op.drop_constraint("user_profile_id_fkey", "user", type_="foreignkey")
        op.drop_table("user_profile")

    columns = [column["name"] for column in inspector.get_columns("user")]
    if "profile_id" in columns:
        op.drop_column("user", "profile_id")


def downgrade() -> None:
    """Bring the user profiles back and drop the settings_user table.

    The revisions below this one expect user_profile, user_profile_word_list and user.profile_id.
    """
    conn = op.get_bind()
    if "user_profile" not in inspect(conn).get_table_names():
        restore_user_profiles(conn)

    op.drop_table("settings_user")
    op.drop_table("user_word_list")

    # Left behind, these rows would come back as global settings on the next upgrade.
    conn.execute(sa.text("DELETE FROM settings WHERE key IN ('SPELLCHECK', 'DARK_THEME', 'LANGUAGE')"))
    op.alter_column("settings", "updated_at", existing_type=postgresql.TIMESTAMP(), server_default=None)
    op.drop_column("settings", "is_global")
    op.drop_column("settings", "options")


def restore_user_profiles(conn: sa.Connection) -> None:
    """Recreate the profile tables and give every user a profile with their settings and word lists.

    Args:
        conn: The connection the migration runs on.
    """
    op.create_table(
        "user_profile",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("spellcheck", sa.Boolean(), nullable=True),
        sa.Column("dark_theme", sa.Boolean(), nullable=True),
        sa.Column("language", sa.VARCHAR(length=2), nullable=True),
        sa.PrimaryKeyConstraint("id", name="user_profile_pkey"),
    )
    # The profile takes the id of its user; a user without a setting of their own gets the default one.
    conn.execute(
        sa.text(
            """
            INSERT INTO user_profile (id, spellcheck, dark_theme, language)
            SELECT "user".id,
                   bool_or(COALESCE(own.value, settings.value) = 'true') FILTER (WHERE settings.key = 'SPELLCHECK'),
                   bool_or(COALESCE(own.value, settings.value) = 'true') FILTER (WHERE settings.key = 'DARK_THEME'),
                   max(left(COALESCE(own.value, settings.value), 2)) FILTER (WHERE settings.key = 'LANGUAGE')
            FROM "user"
            LEFT JOIN settings ON settings.key IN ('SPELLCHECK', 'DARK_THEME', 'LANGUAGE')
            LEFT JOIN settings_user own ON own.settings_id = settings.id AND own.user_id = "user".id
            GROUP BY "user".id
            """,
        ),
    )
    conn.execute(
        sa.text("SELECT setval(pg_get_serial_sequence('user_profile', 'id'), COALESCE(MAX(id), 0) + 1, false) FROM user_profile"),
    )

    op.add_column("user", sa.Column("profile_id", sa.Integer(), nullable=True))
    conn.execute(sa.text('UPDATE "user" SET profile_id = id'))
    op.create_foreign_key("user_profile_id_fkey", "user", "user_profile", ["profile_id"], ["id"], ondelete="SET NULL")

    op.create_table(
        "user_profile_word_list",
        sa.Column("user_profile_id", sa.Integer(), nullable=False),
        sa.Column("word_list_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_profile_id"],
            ["user_profile.id"],
            name="user_profile_word_list_user_profile_id_fkey",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["word_list_id"], ["word_list.id"], name="user_profile_word_list_word_list_id_fkey", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_profile_id", "word_list_id", name="user_profile_word_list_pkey"),
    )
    conn.execute(
        sa.text("INSERT INTO user_profile_word_list (user_profile_id, word_list_id) SELECT user_id, word_list_id FROM user_word_list"),
    )
