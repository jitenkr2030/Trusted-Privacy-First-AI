"""Alembic Environment Configuration

This module configures the Alembic migration environment for TrustAI.
It ensures all SQLAlchemy models are imported before running migrations.
"""

import os
import sys
from logging.config import fileConfig
from sqlalchemy import engine_from_config
from sqlalchemy import pool
from alembic import context

# Add the app directory to Python path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

# Import all models to ensure they're registered
try:
    from app.main import Base, Tenant, ModelArtifact
    print("Successfully imported models")
except ImportError as e:
    print(f"Warning: Could not import models: {e}")

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Set the target metadata
target_metadata = Base.metadata if 'Base' in globals() else None

# Override the sqlalchemy.url in alembic.ini
config.set_main_option('sqlalchemy.url', os.getenv('DATABASE_URL', 'sqlite:///./trustai.db'))


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection, 
            target_metadata=target_metadata,
            # Render SQL in Python for better debugging
            render_as_batch=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
