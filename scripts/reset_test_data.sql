-- Run only once during the authorized transition, with the application stopped.
-- Removes application data in the current schema; preserves migration state.
BEGIN;
DO $$
DECLARE tables_to_clear text;
BEGIN
    SELECT string_agg(format('%I.%I', schemaname, tablename), ', ')
    INTO tables_to_clear FROM pg_tables
    WHERE schemaname = current_schema() AND tablename <> 'alembic_version';
    IF tables_to_clear IS NOT NULL THEN
        EXECUTE 'TRUNCATE TABLE ' || tables_to_clear || ' RESTART IDENTITY CASCADE';
    END IF;
END $$;
INSERT INTO roles (name) VALUES ('user'), ('admin'), ('event-admin');
INSERT INTO permissions (code) VALUES ('users:read'), ('groups:read'), ('groups:manage');
INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM roles r CROSS JOIN permissions p WHERE r.name = 'admin';
COMMIT;
