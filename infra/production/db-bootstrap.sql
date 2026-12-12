\set ON_ERROR_STOP on
\getenv migrate_password DB_MIGRATION_PASSWORD
\getenv app_password DB_APP_PASSWORD
\getenv identity_password DB_IDENTITY_PASSWORD

SELECT format('CREATE ROLE %I LOGIN', name)
FROM (VALUES ('vibedebate_migrator'), ('vibedebate_app'), ('vibedebate_identity')) AS roles(name)
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = name)
\gexec

ALTER ROLE vibedebate_migrator NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'migrate_password';
ALTER ROLE vibedebate_app NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'app_password';
ALTER ROLE vibedebate_identity NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'identity_password';

SELECT 'CREATE DATABASE vibedebate OWNER vibedebate_migrator'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'vibedebate')
\gexec
SELECT 'CREATE DATABASE vibedebate_identity OWNER vibedebate_identity'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'vibedebate_identity')
\gexec

REVOKE ALL ON DATABASE postgres, template1, vibedebate, vibedebate_identity FROM PUBLIC;
GRANT CONNECT ON DATABASE vibedebate TO vibedebate_app;
\connect vibedebate
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO vibedebate_app;
\connect vibedebate_identity
REVOKE ALL ON SCHEMA public FROM PUBLIC;
