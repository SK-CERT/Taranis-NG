"""This is the Alembic environment file for the migrations."""

from __future__ import annotations

import logging
from logging.config import fileConfig
from typing import TYPE_CHECKING

from alembic import context, script
from alembic.runtime.migration import MigrationContext
from flask import current_app
from migrations.regenerate_params import regenerate_all
from sqlalchemy import engine_from_config, pool

if TYPE_CHECKING:
    from collections.abc import Iterable

    from alembic.operations.ops import MigrationScript

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
fileConfig(config.config_file_name)
logger = logging.getLogger("alembic.env")

# The models' MetaData, for 'autogenerate' support.
config.set_main_option("sqlalchemy.url", current_app.config.get("SQLALCHEMY_DATABASE_URI").replace("%", "%%"))
target_metadata = current_app.extensions["migrate"].db.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.
    This callback is used to prevent an auto-migration from being generated when there are no changes to the schema
    Reference: http://alembic.zzzcomputing.com/en/latest/cookbook.html
    """

    def process_revision_directives(
        _context: MigrationContext,
        _revision: str | Iterable[str | None],
        directives: list[MigrationScript],
    ) -> None:
        if getattr(config.cmd_opts, "autogenerate", False):
            script = directives[0]
            if script.upgrade_ops.is_empty():
                directives[:] = []
                logger.info("No changes in schema detected.")

    connectable = engine_from_config(
        config.get_section(config.config_ini_section),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            process_revision_directives=process_revision_directives,
            **current_app.extensions["migrate"].configure_args,
        )

        with context.begin_transaction():
            mc = MigrationContext.configure(connection)
            current_rev = mc.get_current_revision()
            script_dir = script.ScriptDirectory.from_config(config)
            head_rev = script_dir.get_current_head()
            dirty = current_rev != head_rev

            context.run_migrations()

            current_rev = mc.get_current_revision()
            # run only in Upgrade mode and at Latest version
            if (current_rev == head_rev) and dirty:
                regenerate_all(connection)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
