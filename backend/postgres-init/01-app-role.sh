
#!/bin/sh
set -eu

psql -v ON_ERROR_STOP=1 \
  -v app_password="$PPIRP_APP_PASSWORD" \
  -v migrator_password="$PPIRP_MIGRATOR_PASSWORD" \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" <<'SQL'

-- Create migration role FIRST
CREATE ROLE ppirp_migrator
    LOGIN
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    NOREPLICATION
    NOBYPASSRLS
    PASSWORD :'migrator_password';

-- Create application role
CREATE ROLE ppirp_app
    LOGIN
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    NOREPLICATION
    NOBYPASSRLS
    PASSWORD :'app_password';

-- Database access
GRANT CONNECT, TEMPORARY
ON DATABASE ppirp_db TO ppirp_migrator;

GRANT CONNECT
ON DATABASE ppirp_db TO ppirp_app;

-- Assign schema ownership
ALTER SCHEMA public OWNER TO ppirp_migrator;

-- Application schema access
GRANT USAGE ON SCHEMA public TO ppirp_app;

-- Existing tables
GRANT SELECT, INSERT, UPDATE, DELETE
ON ALL TABLES IN SCHEMA public TO ppirp_app;

-- Existing sequences
GRANT USAGE, SELECT
ON ALL SEQUENCES IN SCHEMA public TO ppirp_app;

-- Future tables created by migrator
ALTER DEFAULT PRIVILEGES
FOR ROLE ppirp_migrator
IN SCHEMA public
GRANT SELECT, INSERT, UPDATE, DELETE
ON TABLES TO ppirp_app;

-- Future sequences created by migrator
ALTER DEFAULT PRIVILEGES
FOR ROLE ppirp_migrator
IN SCHEMA public
GRANT USAGE, SELECT
ON SEQUENCES TO ppirp_app;

SQL
