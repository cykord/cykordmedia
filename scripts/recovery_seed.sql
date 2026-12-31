BEGIN;
INSERT INTO alembic_version(version_num) VALUES ('0001_identity');
INSERT INTO identity.users (issuer, subject, display_name, active)
VALUES ('https://drill.invalid', 'allowed', 'Demo A', true),
       ('https://drill.invalid', 'unassigned', 'Demo B', true);
INSERT INTO identity.roles (code) VALUES ('reader');
INSERT INTO identity.permissions (code) VALUES ('users.read_self');
INSERT INTO identity.role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM identity.roles r CROSS JOIN identity.permissions p;
INSERT INTO identity.user_roles (user_id, role_id)
SELECT u.id, r.id FROM identity.users u CROSS JOIN identity.roles r WHERE u.subject='allowed';
INSERT INTO system.audit_logs (actor_id, action, target_type, target_id, request_id)
SELECT id, 'drill.grant', 'user', id, gen_random_uuid()
FROM identity.users WHERE subject='allowed';
COMMIT;
