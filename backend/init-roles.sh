#!/bin/bash
set -e

# Run with superuser privileges ($POSTGRES_USER)
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    -- 1. Create the restricted application role if it does not already exist
    DO \$\$
    BEGIN
        IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '${DB_APP_USER:-app}') THEN
            CREATE ROLE ${DB_APP_USER:-app} WITH LOGIN PASSWORD '${DB_APP_PASSWORD}';
        ELSE
            ALTER ROLE ${DB_APP_USER:-app} WITH LOGIN PASSWORD '${DB_APP_PASSWORD}';
        END IF;
    END
    \$\$;

    -- 2. Grant connection and usage on schema
    GRANT CONNECT ON DATABASE "${POSTGRES_DB}" TO ${DB_APP_USER:-app};
    GRANT USAGE ON SCHEMA public TO ${DB_APP_USER:-app};

    -- 3. Explicitly revoke table and schema creation privileges
    REVOKE CREATE ON SCHEMA public FROM ${DB_APP_USER:-app};
    REVOKE ALL ON DATABASE "${POSTGRES_DB}" FROM ${DB_APP_USER:-app};
    GRANT CONNECT ON DATABASE "${POSTGRES_DB}" TO ${DB_APP_USER:-app};

    -- 4. Grant DML only (SELECT, INSERT, UPDATE, DELETE) on existing objects
    GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO ${DB_APP_USER:-app};
    GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO ${DB_APP_USER:-app};

    -- 5. Automatically grant DML on future tables/sequences created by root
    ALTER DEFAULT PRIVILEGES FOR ROLE ${POSTGRES_USER} IN SCHEMA public
        GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ${DB_APP_USER:-app};

    ALTER DEFAULT PRIVILEGES FOR ROLE ${POSTGRES_USER} IN SCHEMA public
        GRANT USAGE, SELECT ON SEQUENCES TO ${DB_APP_USER:-app};
EOSQL
