from alembic import context

from repomind import ai_store, models, search_store, syntax_store  # noqa: F401
from repomind.config import DatabaseSettings
from repomind.database import Base, open_engine

engine = open_engine(DatabaseSettings())
try:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()
