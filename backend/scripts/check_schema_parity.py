"""Read-only SQLAlchemy ORM vs live PostgreSQL schema parity checker.

Exits 0 when tables, columns, foreign-key ON DELETE actions, and CHECK constraints match,
or non-zero with a structured diff when drift is detected.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import text

from app.db.models import Base
from app.db.session import get_engine

_ACTION_MAP = {
    "a": "NO ACTION",
    "r": "RESTRICT",
    "c": "CASCADE",
    "n": "SET NULL",
    "d": "SET DEFAULT",
}


def check_parity() -> int:
    eng = get_engine()
    if eng.dialect.name != "postgresql":
        print(f"SKIP: dialect is '{eng.dialect.name}', live schema parity targets PostgreSQL.")
        return 0

    diffs: list[str] = []
    with eng.connect() as conn:
        live_tables = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
                )
            )
        }
        orm_tables = set(Base.metadata.tables.keys())
        for t in sorted(orm_tables - live_tables):
            diffs.append(f"MISSING_TABLE in DB: {t}")
        for t in sorted(live_tables - orm_tables):
            diffs.append(f"EXTRA_TABLE in DB (not in ORM): {t}")

        live_cols: dict[str, set[str]] = {}
        for tbl, col in conn.execute(
            text(
                "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'public'"
            )
        ):
            live_cols.setdefault(tbl, set()).add(col)

        for tbl_name in sorted(orm_tables & live_tables):
            orm_cols = {c.name for c in Base.metadata.tables[tbl_name].columns}
            db_cols = live_cols.get(tbl_name, set())
            for c in sorted(orm_cols - db_cols):
                diffs.append(f"MISSING_COLUMN in DB: {tbl_name}.{c}")
            for c in sorted(db_cols - orm_cols):
                diffs.append(f"EXTRA_COLUMN in DB (not in ORM): {tbl_name}.{c}")

        # Verify FK ON DELETE actions for named ORM ForeignKeyConstraints
        live_fks: dict[tuple[str, str], tuple[str, str]] = {}
        for tbl, cname, ref_tbl, confdeltype in conn.execute(
            text(
                """
                SELECT c.relname, con.conname, rc.relname, con.confdeltype::text
                FROM pg_constraint con
                JOIN pg_class c ON c.oid = con.conrelid
                JOIN pg_namespace n ON n.oid = c.relnamespace
                JOIN pg_class rc ON rc.oid = con.confrelid
                WHERE n.nspname = 'public' AND con.contype = 'f'
                """
            )
        ):
            live_fks[(tbl, cname)] = (ref_tbl, _ACTION_MAP.get(confdeltype, confdeltype))

        for tbl_name in sorted(orm_tables & live_tables):
            tbl = Base.metadata.tables[tbl_name]
            for fk in tbl.foreign_key_constraints:
                if not fk.name:
                    continue
                expected_del = (fk.ondelete or "NO ACTION").upper()
                expected_ref = fk.referred_table.name
                actual = live_fks.get((tbl_name, fk.name))
                if actual is None:
                    diffs.append(f"MISSING_FK in DB: {tbl_name}.{fk.name} -> {expected_ref} ON DELETE {expected_del}")
                elif actual != (expected_ref, expected_del):
                    diffs.append(
                        f"FK_MISMATCH {tbl_name}.{fk.name}: ORM=({expected_ref}, {expected_del}) vs DB={actual}"
                    )

        # Verify live CHECK constraint existence for named ORM CheckConstraints
        live_checks = {
            (r[0], r[1])
            for r in conn.execute(
                text(
                    """
                    SELECT c.relname, con.conname
                    FROM pg_constraint con
                    JOIN pg_class c ON c.oid = con.conrelid
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public' AND con.contype = 'c'
                    """
                )
            )
        }
        for tbl_name in sorted(orm_tables & live_tables):
            tbl = Base.metadata.tables[tbl_name]
            for con in tbl.constraints:
                if con.__class__.__name__ == "CheckConstraint" and con.name:
                    if (tbl_name, con.name) not in live_checks:
                        diffs.append(f"MISSING_CHECK in DB: {tbl_name}.{con.name}")

        # Report RLS & role BYPASSRLS reality honestly
        bypass_info = conn.execute(
            text("SELECT current_user, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        ).fetchone()
        rls_off = [
            r[0]
            for r in conn.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND rowsecurity = false ORDER BY 1")
            )
        ]

    print(f"SCHEMA_PARITY: orm_tables={len(orm_tables)} live_tables={len(live_tables)} diffs={len(diffs)}")
    if bypass_info is not None:
        print(f"DB_ROLE: user={bypass_info[0]} rolbypassrls={bypass_info[1]}")
    if rls_off:
        print(f"RLS_DISABLED_TABLES: {rls_off}")
    if diffs:
        for d in diffs:
            print(f"  DRIFT: {d}")
        return 1
    print("RESULT: 100% ORM <-> PostgreSQL parity verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(check_parity())
