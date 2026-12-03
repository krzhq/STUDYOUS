"""Deny direct Data API access; the existing FastAPI owns authorization."""

from alembic import op

revision = "f124c6d73b05"
down_revision = "e013b5c62af4"
branch_labels = None
depends_on = None

# Fixed application identifiers, never user input. Include migration metadata.
TABLES = (
    "achievements",
    "ai_document_budgets",
    "alembic_version",
    "answers",
    "credentials",
    "feedback",
    "friendships",
    "game_results",
    "games",
    "invitations",
    "messages",
    "players",
    "presentations",
    "rate_buckets",
    "rooms",
    "study_segments",
    "study_sessions",
    "subjects",
    "users",
)


def upgrade():
    for table in TABLES:
        op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(
            f'CREATE POLICY studyous_api_deny_all ON public."{table}" '
            "AS RESTRICTIVE FOR ALL TO PUBLIC USING (false) WITH CHECK (false)"
        )
        op.execute(f'REVOKE ALL ON TABLE public."{table}" FROM PUBLIC')
    # Supabase roles are absent from local PostgreSQL. Never create them here.
    op.execute("""
        DO $security$
        DECLARE api_role text; table_name text;
        BEGIN
          FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
            IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
              FOR table_name IN
                SELECT tablename FROM pg_catalog.pg_tables
                WHERE schemaname = 'public' AND tablename IN (
                  'achievements', 'ai_document_budgets', 'alembic_version', 'answers',
                  'credentials', 'feedback', 'friendships', 'game_results', 'games',
                  'invitations', 'messages', 'players', 'presentations', 'rate_buckets',
                  'rooms', 'study_segments', 'study_sessions', 'subjects', 'users'
                )
              LOOP
                EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', table_name, api_role);
              END LOOP;
            END IF;
          END LOOP;
        END
        $security$;
    """)


def downgrade():
    for table in TABLES:
        op.execute(f'DROP POLICY studyous_api_deny_all ON public."{table}"')
        op.execute(f'ALTER TABLE public."{table}" DISABLE ROW LEVEL SECURITY')
    # Do not restore broad API grants as a side effect of a downgrade.
