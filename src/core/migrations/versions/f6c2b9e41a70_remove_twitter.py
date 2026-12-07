"""Remove Twitter integrations and preserve the source names of collected news items.

Revision ID: f6c2b9e41a70
Revises: a3f8c6e1d5b9
"""

from alembic import op

revision = "f6c2b9e41a70"
down_revision = "a3f8c6e1d5b9"
branch_labels = None
depends_on = None

COLLECTORS = "SELECT id FROM collector WHERE type = 'TWITTER_COLLECTOR'"
PUBLISHERS = "SELECT id FROM publisher WHERE type = 'TWITTER_PUBLISHER'"
SOURCES = f"SELECT id FROM osint_source WHERE collector_id IN ({COLLECTORS})"  # noqa: S608
CHANNELS = f"SELECT id FROM publishing_channel WHERE publisher_id IN ({PUBLISHERS})"  # noqa: S608


def upgrade() -> None:
    """Keep news history and remove the retired integration's configuration."""
    # Keep the source name and identify the retired collector in the displayed label.
    op.execute(
        f"""
        UPDATE news_item_data AS item
        SET source_label = source.name || ' (Twitter - deprecated)', osint_source_id = NULL
        FROM osint_source AS source
        WHERE item.osint_source_id = source.id AND source.collector_id IN ({COLLECTORS})
        """,  # noqa: S608
    )

    acl_entries = f"""
        SELECT id FROM acl_entry
        WHERE (item_type = 'OSINT_SOURCE' AND item_id IN ({SOURCES}))
           OR (item_type = 'COLLECTOR' AND item_id IN ({COLLECTORS}))
    """  # noqa: S608
    op.execute(f"DELETE FROM acl_entry_role WHERE acl_entry_id IN ({acl_entries})")  # noqa: S608
    op.execute(f"DELETE FROM acl_entry_user WHERE acl_entry_id IN ({acl_entries})")  # noqa: S608
    op.execute(f"DELETE FROM acl_entry WHERE id IN ({acl_entries})")  # noqa: S608

    op.execute(f"DELETE FROM product_preset_delivery WHERE publishing_channel_id IN ({CHANNELS})")  # noqa: S608

    # Delete credentials with their sources and channels. Keep any value linked to another owner.
    op.execute(
        f"""
        DELETE FROM parameter_value
        WHERE id IN (
            SELECT parameter_value_id FROM osint_source_parameter_value WHERE osint_source_id IN ({SOURCES})
            UNION ALL
            SELECT parameter_value_id FROM publishing_channel_parameter_value WHERE publishing_channel_id IN ({CHANNELS})
        ) AND id NOT IN (
            SELECT parameter_value_id FROM osint_source_parameter_value WHERE osint_source_id NOT IN ({SOURCES})
            UNION ALL
            SELECT parameter_value_id FROM publishing_channel_parameter_value WHERE publishing_channel_id NOT IN ({CHANNELS})
            UNION ALL
            SELECT parameter_value_id FROM bot_preset_parameter_value
            UNION ALL
            SELECT parameter_value_id FROM product_format_parameter_value
        )
        """,  # noqa: S608
    )

    op.execute(
        f"""
        DELETE FROM parameter
        WHERE id IN (
            SELECT parameter_id FROM collector_parameter WHERE collector_id IN ({COLLECTORS})
            UNION ALL
            SELECT parameter_id FROM publisher_parameter WHERE publisher_id IN ({PUBLISHERS})
        ) AND id NOT IN (
            SELECT parameter_id FROM collector_parameter WHERE collector_id NOT IN ({COLLECTORS})
            UNION ALL
            SELECT parameter_id FROM publisher_parameter WHERE publisher_id NOT IN ({PUBLISHERS})
            UNION ALL
            SELECT parameter_id FROM bot_parameter
            UNION ALL
            SELECT parameter_id FROM presenter_parameter
        ) AND NOT EXISTS (SELECT 1 FROM parameter_value WHERE parameter_value.parameter_id = parameter.id)
        """,  # noqa: S608
    )

    op.execute(f"DELETE FROM publishing_channel_parameter_value WHERE publishing_channel_id IN ({CHANNELS})")  # noqa: S608
    op.execute(f"DELETE FROM publishing_channel WHERE id IN ({CHANNELS})")  # noqa: S608
    op.execute(f"DELETE FROM osint_source WHERE id IN ({SOURCES})")  # noqa: S608
    op.execute("DELETE FROM publisher WHERE type = 'TWITTER_PUBLISHER'")
    op.execute("DELETE FROM collector WHERE type = 'TWITTER_COLLECTOR'")


def downgrade() -> None:
    """Restore deleted configuration from a pre-upgrade database backup if needed."""
    # Keep the source labels. The removed sources, channels and credentials cannot be inferred.
