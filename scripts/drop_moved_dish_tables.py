"""Drops the dish tables from this backend's database once the menu engine has
its own copy (menu-engine db-move-from-backend).

The menu engine now owns dishes in its own database. A database from before the
split still holds them here; they are not dropped by a migration, because only
someone who has checked the move should remove them. This script compares the
row counts of each table here with the engine's database first, and drops
nothing unless every count matches.

    DATABASE_URL=<backend db> python scripts/drop_moved_dish_tables.py --engine-db <engine db> [--yes]

Without --yes it only reports.
"""
import argparse
import os
import sys

from sqlalchemy import create_engine, inspect, text

# children before parents
TABLES = [
    "menu_pending_lines", "menu_dishes", "menus", "change_log", "layout_overrides",
    "dish_aliases", "ignored_dish_names", "menu_item_embeddings", "item_relationships", "menu_items",
    "engine_alembic_version",
]


def counts(engine) -> dict[str, int | None]:
    present = set(inspect(engine).get_table_names())
    with engine.connect() as c:
        return {t: (c.execute(text(f'SELECT count(*) FROM "{t}"')).scalar() if t in present else None) for t in TABLES}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--engine-db", required=True, help="the menu engine's DATABASE_URL")
    p.add_argument("--yes", action="store_true", help="drop the tables (otherwise only report)")
    args = p.parse_args()
    here = create_engine(os.environ["DATABASE_URL"])
    there = create_engine(args.engine_db)
    mine, theirs = counts(here), counts(there)
    problems = []
    for t in TABLES:
        if mine[t] is None or t == "engine_alembic_version":
            continue
        print(f"{t:24} here {mine[t]:>8}   engine {theirs[t] if theirs[t] is not None else 'missing':>8}")
        if theirs[t] is None or theirs[t] < mine[t]:
            problems.append(t)
    if problems:
        print(f"Not dropping: the engine's database is missing rows for {', '.join(problems)}.")
        return 1
    present = [t for t in TABLES if mine[t] is not None]
    if not present:
        print("Nothing to drop.")
        return 0
    if not args.yes:
        print("Counts match. Run again with --yes to drop: " + ", ".join(present))
        return 0
    with here.begin() as c:
        for t in present:
            c.execute(text(f'DROP TABLE IF EXISTS "{t}" CASCADE'))
    print("Dropped: " + ", ".join(present))
    return 0


if __name__ == "__main__":
    sys.exit(main())
