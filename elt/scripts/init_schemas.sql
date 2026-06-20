-- Creates the three medallion schemas on first postgres startup.
-- Mounted to /docker-entrypoint-initdb.d/ in the postgres container.
CREATE SCHEMA IF NOT EXISTS bronze;
CREATE SCHEMA IF NOT EXISTS silver;
CREATE SCHEMA IF NOT EXISTS gold;

-- Read-only role used by the FastAPI text-to-SQL agent. The agent connects
-- as this role so that any destructive statement that slips past sql_guard
-- is still rejected by the database.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'api_reader') THEN
        CREATE ROLE api_reader LOGIN PASSWORD 'api_reader';
    END IF;
END $$;

GRANT USAGE ON SCHEMA gold TO api_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA gold TO api_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA gold GRANT SELECT ON TABLES TO api_reader;

GRANT USAGE ON SCHEMA information_schema TO api_reader;
