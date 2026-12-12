\getenv app_password RM_APP_PASSWORD
\getenv migration_password RM_MIGRATION_PASSWORD
CREATE EXTENSION IF NOT EXISTS vector;
CREATE ROLE repomind_migrator LOGIN PASSWORD :'migration_password';
CREATE ROLE repomind_app LOGIN PASSWORD :'app_password';
REVOKE ALL ON DATABASE repomind FROM PUBLIC;
GRANT CONNECT ON DATABASE repomind TO repomind_migrator, repomind_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO repomind_migrator;
GRANT USAGE ON SCHEMA public TO repomind_app;
