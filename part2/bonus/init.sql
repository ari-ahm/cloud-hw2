\getenv queue_password QUEUE_DB_PASSWORD
\getenv exporter_password EXPORTER_DB_PASSWORD

BEGIN;
CREATE ROLE queue_app LOGIN PASSWORD :'queue_password';
CREATE ROLE queue_exporter LOGIN PASSWORD :'exporter_password';
GRANT pg_monitor TO queue_exporter;

CREATE TABLE queue_entries (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name bytea NOT NULL
);
GRANT SELECT, INSERT, DELETE ON queue_entries TO queue_app;
GRANT USAGE ON SEQUENCE queue_entries_id_seq TO queue_app;
COMMIT;
