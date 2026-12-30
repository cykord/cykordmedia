DO $$
BEGIN
    IF (SELECT version_num FROM alembic_version) IS DISTINCT FROM '0001_identity'
       OR (SELECT count(*) FROM identity.users) <> 2
       OR (SELECT count(*) FROM identity.sessions) <> 0
       OR (SELECT count(*) FROM system.audit_logs) <> 1 THEN
        RAISE EXCEPTION 'Revision or row counts differ';
    END IF;
    IF (SELECT array_agg(u.subject)
        FROM identity.users u
        JOIN identity.user_roles ur ON ur.user_id=u.id
        JOIN identity.role_permissions rp ON rp.role_id=ur.role_id
        JOIN identity.permissions p ON p.id=rp.permission_id
        WHERE u.active AND p.code='users.read_self')
        IS DISTINCT FROM ARRAY['allowed'] THEN
        RAISE EXCEPTION 'Expected only the authorized user to have access';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM system.audit_logs a
                   JOIN identity.users u ON u.id=a.actor_id
                   WHERE u.subject='allowed' AND a.action='drill.grant' AND a.target_id=u.id) THEN
        RAISE EXCEPTION 'Audit attribution lost';
    END IF;
    BEGIN
        UPDATE system.audit_logs SET action='changed';
        RAISE EXCEPTION 'Audit update unexpectedly succeeded';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM <> 'Audit history is append-only' THEN RAISE; END IF;
    END;
    BEGIN
        INSERT INTO identity.user_roles(user_id,role_id) VALUES (gen_random_uuid(),gen_random_uuid());
        RAISE EXCEPTION 'Orphaned assignment unexpectedly succeeded';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
END;
$$;
