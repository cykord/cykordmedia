"""Exercise mapping policy in a disposable PostgreSQL database with the reviewed schema."""

import os
from uuid import uuid4

import psycopg
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

from scripts.staging_identity import REVISION, Stop, reviewed_revision
from scripts.staging_profile import grant


@pytest.fixture
def trial():
    if not os.getenv("MAPPING_TRIAL_PORT"):
        pytest.skip("Requires a fresh isolated PostgreSQL trial")
    url = URL.create(
        "postgresql+psycopg",
        username="trial",
        password=os.environ["MAPPING_TRIAL_PASSWORD"],
        host="127.0.0.1",
        port=int(os.environ["MAPPING_TRIAL_PORT"]),
        database="cykord_test",
    )
    engine = create_engine(url)
    with engine.connect() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            reviewed_revision().get_revision(REVISION).module.upgrade()
        yield connection.connection.driver_connection
        connection.rollback()
    engine.dispose()


def test_repeat_grant(trial):
    subject = str(uuid4())
    uid = grant(trial, subject)
    assert grant(trial, subject) == uid
    assert trial.execute("SELECT action,target_id FROM system.audit_logs").fetchall() == [
        ("staging_demo.grant", uid)
    ]
    assert trial.execute("SELECT code FROM identity.permissions").fetchall() == [
        ("users.read_self",)
    ]


@pytest.mark.parametrize("case", ["disabled", "conflict", "extra", "shared"])
def test_preserve_conflicts(trial, case):
    subject = str(uuid4())
    grant(trial, subject)
    if case == "disabled":
        trial.execute("UPDATE identity.users SET active=false")
    elif case == "extra":
        trial.execute("INSERT INTO identity.permissions(code) VALUES('extra')")
        trial.execute("""INSERT INTO identity.role_permissions(role_id,permission_id)
          SELECT r.id,p.id FROM identity.roles r,identity.permissions p WHERE p.code='extra'""")
    elif case == "shared":
        trial.execute(
            "INSERT INTO identity.users(issuer,subject,display_name) VALUES('x','other','Other')"
        )
        trial.execute("""INSERT INTO identity.user_roles(user_id,role_id)
          SELECT u.id,r.id FROM identity.users u,identity.roles r WHERE u.subject='other'""")
    else:
        subject = str(uuid4())
    with pytest.raises(Stop):
        grant(trial, subject)
    assert trial.execute("SELECT count(*) FROM system.audit_logs").fetchone() == (1,)


def test_rollback(trial):
    with pytest.raises(psycopg.errors.CheckViolation), trial.transaction():
        trial.execute("ALTER TABLE system.audit_logs ADD CHECK (false)")
        grant(trial, str(uuid4()))
    assert trial.execute("SELECT count(*) FROM identity.users").fetchone() == (0,)
