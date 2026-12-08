#!/bin/sh
set -eu

if [ "$POSTGRES_USER" = "$POSTGRES_APP_USER" ]; then
    echo "Choose separate PostgreSQL administrator and application roles." >&2
    exit 1
fi

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv app_user POSTGRES_APP_USER
\getenv app_password POSTGRES_APP_PASSWORD
\getenv app_database POSTGRES_DB
CREATE ROLE :"app_user" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'app_password';
ALTER DATABASE :"app_database" OWNER TO :"app_user";
REVOKE CONNECT, TEMP ON DATABASE :"app_database" FROM PUBLIC;
GRANT CONNECT, TEMP ON DATABASE :"app_database" TO :"app_user";
SQL
