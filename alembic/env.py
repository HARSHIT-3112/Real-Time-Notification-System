"""
alembic/env.py
==============
The script Alembic RUNS every time you execute a migration command
(`alembic revision`, `alembic upgrade`, ...). It is never called by us directly.

Its job: connect to our database, load our models' metadata, and drive the
upgrade()/downgrade() functions in the migration files.

We changed two things from the generated default:
  1. Put the project root on sys.path and import OUR Base + DATABASE_URL,
     so autogenerate can compare our models to the real database.
  2. Use DATABASE_URL directly (from app/database.py) instead of the fake
     placeholder in alembic.ini, so we never hardcode a password in config.
"""

import os
import sys
from logging.config import fileConfig

from sqlalchemy import create_engine, pool

from alembic import context

# ---------------------------------------------------------------------------
# (1) Make the "app" package importable.
# env.py lives in <project>/alembic/, so its parent directory is the project
# root, where the "app" package sits. We add that root to sys.path so that
# `from app.database import ...` works when Alembic runs this file.
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from app.database import Base, DATABASE_URL  # noqa: E402  (import after sys.path tweak)
import app.models  # noqa: E402,F401  -- importing REGISTERS Notification on Base.metadata

# The Alembic Config object — gives access to values in alembic.ini (mainly
# logging config; we deliberately do NOT use its sqlalchemy.url).
config = context.config

# Set up Python logging from the .ini file (controls how migration logs look).
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# ---------------------------------------------------------------------------
# (2) THE key line for autogenerate. Base.metadata is the catalog of every
# table our models define. Alembic compares THIS (the desired schema) against
# the ACTUAL database, and the difference becomes the migration.
# ---------------------------------------------------------------------------
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """
    'Offline' mode: generate SQL text without connecting to a live DB.
    Useful for handing a .sql file to a DBA. We rarely use it, but keep it working.
    """
    context.configure(
        url=DATABASE_URL,                       # our real URL, not the .ini placeholder
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """
    'Online' mode (the normal one): open a real connection to Postgres and run
    the migrations against it.
    """
    # Build a throwaway engine straight from DATABASE_URL. NullPool = don't keep
    # a connection pool; a migration is a short one-off task, so pooling is
    # pointless overhead here.
    connectable = create_engine(DATABASE_URL, poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


# Alembic decides which mode to run based on how it was invoked.
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
