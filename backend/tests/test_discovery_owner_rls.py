"""
Step 1 (audit V2 P0 fix): owner-only RLS for the discovery tables.

Static tests for supabase/migrations/20261221_discovery_owner_rls.sql.
No live database, no network, no app imports: every test here reads the
migration SQL text only, so it runs with plain pytest anywhere.

What is proved:
  1. RLS is enabled on discovery_wishlist_items and discovery_search_history.
  2. Each table has exactly one owner policy, FOR ALL TO authenticated,
     with USING and WITH CHECK both `auth.uid() = user_id` -- no literal
     id, email, credential, or URL anywhere in the SQL statements.
  3. public.destinations is NOT modified by this migration: it already
     has RLS plus a public SELECT policy since 20260608 (verified
     2026-12-09), and public read is required by the mobile app.
  4. The policy columns really exist: both base tables carry
     `user_id UUID NOT NULL` in 20261206_ai_travel_discovery_and_planner.sql
     (skipped when that file is absent, e.g. in a push-only snapshot).

What is NOT proved here (see STEP1_NOTES.md): the migration has never
been run on a live Postgres/Supabase database, so cross-user access has
not been observed end to end. Run it on staging first and re-check with
two real users before calling this production-ready.
"""

import re
from pathlib import Path

import pytest

# Named constants (no literals scattered through the tests).
MIGRATION_FILENAME = "20261221_discovery_owner_rls.sql"
BASE_MIGRATION_FILENAME = "20261206_ai_travel_discovery_and_planner.sql"
OWNER_TABLES = ("discovery_wishlist_items", "discovery_search_history")
OWNER_COLUMN = "user_id"
POLICY_SUFFIX = "_owner_all"

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATION_PATH = REPO_ROOT / "supabase" / "migrations" / MIGRATION_FILENAME
BASE_MIGRATION_PATH = REPO_ROOT / "supabase" / "migrations" / BASE_MIGRATION_FILENAME

UUID_LITERAL = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)
EMAIL_LITERAL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
URL_LITERAL = re.compile(r"https?://\S+")


def _read_migration() -> str:
    assert MIGRATION_PATH.is_file(), f"missing migration: {MIGRATION_PATH}"
    return MIGRATION_PATH.read_text(encoding="utf-8")


def _sql_without_comments(text: str) -> str:
    """Strip `--` line comments so header notes cannot fake a pass."""
    return "\n".join(
        line.split("--", 1)[0] for line in text.splitlines()
    )


def _statements(sql: str) -> list[str]:
    return [s.strip() for s in sql.split(";") if s.strip()]


# ------------------------------------------------------------------ basics
def test_migration_file_exists_and_is_utf8():
    text = _read_migration()
    assert len(text) > 0
    assert "discovery_wishlist_items" in text
    assert "discovery_search_history" in text


def test_statements_are_well_formed():
    sql = _sql_without_comments(_read_migration())
    assert sql.count("(") == sql.count(")"), "unbalanced parentheses"
    for stmt in _statements(sql):
        assert stmt.split(None, 1)[0] in ("ALTER", "DROP", "CREATE"), stmt
    assert sql.rstrip().endswith(";"), "last statement must end with ;"


# ---------------------------------------------------------------------- RLS
def test_rls_enabled_for_both_owner_tables():
    sql = _sql_without_comments(_read_migration())
    for table in OWNER_TABLES:
        pattern = (
            r"ALTER\s+TABLE\s+public\." + table
            + r"\s+ENABLE\s+ROW\s+LEVEL\s+SECURITY"
        )
        assert re.search(pattern, sql, re.IGNORECASE), table


def test_owner_policies_are_auth_uid_against_user_id():
    sql = _sql_without_comments(_read_migration())
    for table in OWNER_TABLES:
        policy = table + POLICY_SUFFIX
        assert sql.count(f"CREATE POLICY {policy} ") == 1, policy
        assert sql.count(f"DROP POLICY IF EXISTS {policy} ") == 1, policy
        block = re.search(
            r"CREATE\s+POLICY\s+" + policy
            + r"\s+ON\s+public\." + table
            + r"\s+FOR\s+ALL\s+TO\s+authenticated\s+"
            + r"USING\s+\(auth\.uid\(\)\s*=\s*" + OWNER_COLUMN + r"\)\s+"
            + r"WITH\s+CHECK\s+\(auth\.uid\(\)\s*=\s*" + OWNER_COLUMN + r"\)",
            sql,
            re.IGNORECASE | re.DOTALL,
        )
        assert block is not None, f"owner policy shape wrong for {table}"


def test_no_other_policies_in_this_migration():
    sql = _sql_without_comments(_read_migration())
    created = re.findall(r"CREATE\s+POLICY\s+(\S+)\s+ON", sql, re.IGNORECASE)
    expected = [table + POLICY_SUFFIX for table in OWNER_TABLES]
    assert sorted(created) == sorted(expected), created


# ----------------------------------------------------------------- hardcode
def test_no_hardcoded_identity_credential_or_url():
    sql = _sql_without_comments(_read_migration())
    assert not UUID_LITERAL.search(sql), "UUID literal in migration SQL"
    assert not EMAIL_LITERAL.search(sql), "email literal in migration SQL"
    assert not URL_LITERAL.search(sql), "URL literal in migration SQL"
    lowered = sql.lower()
    for word in ("secret", "token", "password", "api_key", "apikey"):
        assert word not in lowered, f"credential word in migration SQL: {word}"
    # The only quoted literals allowed are the policy/table identifiers
    # above; a quoted literal inside USING/WITH CHECK would be a hardcoded
    # value pretending to be an ownership check.
    for clause in re.findall(
        r"(?:USING|WITH\s+CHECK)\s*\(([^)]*)\)", sql, re.IGNORECASE
    ):
        assert "'" not in clause, f"quoted literal in ownership check: {clause}"


# -------------------------------------------------------------- destinations
def test_destinations_is_not_modified():
    """destinations already has RLS + a public SELECT policy (20260608);
    this migration must not touch it, or public discovery could break."""
    sql = _sql_without_comments(_read_migration())
    assert "destinations" not in sql.lower(), "migration must not mention destinations in SQL"


# ------------------------------------------------------- base-table columns
def test_policy_column_exists_in_base_tables():
    """The `user_id` column each policy relies on must really exist."""
    if not BASE_MIGRATION_PATH.is_file():
        pytest.skip(
            "base migration absent in this snapshot; "
            "column check runs in a full repo checkout"
        )
    base = BASE_MIGRATION_PATH.read_text(encoding="utf-8")
    for table in OWNER_TABLES:
        block = re.search(
            r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+public\." + table
            + r"\s*\((.*?)\n\);",
            base,
            re.IGNORECASE | re.DOTALL,
        )
        assert block is not None, f"base table not found: {table}"
        assert re.search(
            r"\b" + OWNER_COLUMN + r"\s+UUID\s+NOT\s+NULL\b",
            block.group(1),
            re.IGNORECASE,
        ), f"{table} lacks user_id UUID NOT NULL"
