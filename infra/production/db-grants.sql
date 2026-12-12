\set ON_ERROR_STOP on
BEGIN;
SELECT format('GRANT SELECT, INSERT, UPDATE, DELETE ON %I.%I TO vibedebate_app', schemaname, tablename)
FROM pg_tables
WHERE schemaname = 'public' AND tableowner = current_user AND tablename <> 'alembic_version'
\gexec
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO vibedebate_app;
REVOKE ALL ON TABLE public.alembic_version FROM vibedebate_app;
COMMIT;
