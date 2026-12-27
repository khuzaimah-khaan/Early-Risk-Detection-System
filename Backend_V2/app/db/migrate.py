"""Create missing tables and add missing columns.  Additive only: nothing is dropped or rewritten,
so a database created by the earlier backend keeps its rows.  Run: ``python -m app.db.migrate``.
"""
from sqlalchemy import inspect, text

import app.models  # noqa: F401  (registers every table)
from app.db.database import Base, engine


def migrate(bind=engine) -> list[str]:
    changes: list[str] = []
    before = set(inspect(bind).get_table_names())
    Base.metadata.create_all(bind)
    changes += [f"created table {t}" for t in Base.metadata.tables if t not in before]
    inspector = inspect(bind)
    with bind.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in before:
                continue
            existing = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name not in existing:
                    kind = column.type.compile(dialect=bind.dialect)
                    conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN "{column.name}" {kind}'))
                    changes.append(f"added column {table.name}.{column.name}")
    return changes


if __name__ == "__main__":
    for line in migrate() or ["database already up to date"]:
        print(line)
