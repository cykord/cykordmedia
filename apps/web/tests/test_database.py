import os
from uuid import uuid4

import pytest
from app.config import database_url
from sqlalchemy import create_engine, text


@pytest.mark.skipif(os.getenv("CHECK_LOCAL_DB") != "1", reason="Requires local Compose pair")
def test_isolation():
    dev = create_engine(database_url(dict(os.environ, APP_ENV="development")))
    test = create_engine(database_url(dict(os.environ, APP_ENV="test")))
    probe = "probe_" + uuid4().hex
    with dev.connect() as source, test.begin() as target:
        assert source.scalar(text("select current_database()")) == "cykord_dev"
        assert target.scalar(text("select current_database()")) == "cykord_test"
        assert source.scalar(text("select system_identifier from pg_control_system()")) != (
            target.scalar(text("select system_identifier from pg_control_system()"))
        )
        target.execute(text(f"create temporary table {probe} (id int)"))
        target.execute(text(f"insert into {probe} values (1)"))
        assert target.scalar(text(f"select count(*) from {probe}")) == 1
        assert source.scalar(text("select to_regclass(:name)"), {"name": probe}) is None


@pytest.mark.skipif(os.getenv("CHECK_LOCAL_DB") != "1", reason="Requires migrated test database")
def test_identity_constraints():
    from sqlalchemy.exc import DBAPIError, IntegrityError

    engine = create_engine(database_url(dict(os.environ, APP_ENV="test")))
    with engine.connect() as conn:
        user = text("""
            INSERT INTO identity.users(issuer, subject, display_name)
            VALUES ('test', :subject, 'Synthetic') RETURNING id
        """)
        subject = {"subject": uuid4().hex}
        uid = conn.scalar(user, subject)
        with pytest.raises(IntegrityError), conn.begin_nested():
            conn.execute(user, subject)
        with pytest.raises(IntegrityError), conn.begin_nested():
            conn.execute(
                text(
                    "INSERT INTO identity.user_roles(user_id, role_id) "
                    "VALUES (:uid, gen_random_uuid())"
                ),
                {"uid": uid},
            )
        conn.execute(
            text(
                "INSERT INTO system.audit_logs(action,target_type,request_id) "
                "VALUES ('probe','user',gen_random_uuid())"
            )
        )
        with pytest.raises(DBAPIError, match="append-only"), conn.begin_nested():
            conn.execute(text("UPDATE system.audit_logs SET action='changed' WHERE false"))
