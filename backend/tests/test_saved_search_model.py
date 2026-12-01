# JA-1 tests for the saved_searches table and job_id on notifications.

from sqlalchemy import text

from App.crud import notifications as notification_service
from App.database.connection import get_db
from App.main import app
from App.models.job import Job
from App.models.notification import Notification
from App.models.saved_search import SavedSearch
from App.models.user import User, UserRole
from tests.conftest import API


def new_session():
    # a session on the test database (same way as test_notification_model.py)
    return next(app.dependency_overrides[get_db]())


def make_user(db, email="seeker@example.com"):
    # creates a job seeker directly in the database
    user = User(full_name="Test", email=email, hashed_password="x", role=UserRole.JOB_SEEKER)
    db.add(user)
    db.commit()
    return user


def make_job(db):
    # creates an open job directly in the database
    job = Job(title="Backend Intern", company="CareerNet", location="Montreal",
              category="Software", description="Build APIs.")
    db.add(job)
    db.commit()
    return job


def login_as(client, email, role):
    # registers and logs in; returns the headers and the user's id (same as test_notification_hooks.py)
    user_id = client.post(
        f"{API}/auth/register",
        json={"full_name": "Test User", "email": email, "password": "Password123!", "role": role},
    ).json()["user"]["id"]
    token = client.post(
        f"{API}/auth/login", json={"email": email, "password": "Password123!"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, user_id


def test_saved_search_can_be_saved_and_read_back(client):
    db = new_session()
    user = make_user(db)
    db.add(SavedSearch(user_id=user.id, keyword="python", location="Montreal", category=None))
    db.commit()

    saved = db.query(SavedSearch).one()
    assert saved.user_id == user.id
    assert saved.keyword == "python"
    assert saved.location == "Montreal"
    assert saved.category is None  # a blank filter is stored as None
    assert saved.created_at is not None  # set by the database
    db.close()


def test_deleting_user_deletes_their_saved_searches(client):
    db = new_session()
    # SQLite only follows ON DELETE rules when foreign keys are switched on
    db.execute(text("PRAGMA foreign_keys=ON"))
    try:
        user = make_user(db)
        db.add(SavedSearch(user_id=user.id, keyword="python"))
        db.commit()

        db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user.id})
        db.commit()
        assert db.query(SavedSearch).count() == 0
    finally:
        db.execute(text("PRAGMA foreign_keys=OFF"))  # leave the test database as we found it
        db.close()


def test_create_notification_stores_job_id(client):
    db = new_session()
    user = make_user(db)
    job = make_job(db)

    alert = notification_service.create_notification(
        db, user.id, notification_service.JOB_ALERT, "New job matching your search", job_id=job.id
    )
    normal = notification_service.create_notification(
        db, user.id, notification_service.STATUS_CHANGED, "Your application changed"
    )
    db.commit()

    assert alert.job_id == job.id
    assert alert.type == "job_alert"
    assert normal.job_id is None  # without job_id it stays empty
    db.close()


def test_deleting_job_empties_job_id_on_notification(client):
    db = new_session()
    db.execute(text("PRAGMA foreign_keys=ON"))
    try:
        user = make_user(db)
        job = make_job(db)
        notification_service.create_notification(db, user.id, notification_service.JOB_ALERT, "Alert", job_id=job.id)
        db.commit()

        db.execute(text("DELETE FROM jobs WHERE id = :id"), {"id": job.id})
        db.commit()
        db.expire_all()
        kept = db.query(Notification).one()  # the notification stays
        assert kept.job_id is None  # but the link to the job is emptied
    finally:
        db.execute(text("PRAGMA foreign_keys=OFF"))
        db.close()


def test_notification_list_includes_job_id(client):
    headers, user_id = login_as(client, "listseeker@example.com", "JOB_SEEKER")
    db = new_session()
    job = make_job(db)
    notification_service.create_notification(
        db, user_id, notification_service.JOB_ALERT, "New job matching your search", job_id=job.id
    )
    notification_service.create_notification(db, user_id, notification_service.STATUS_CHANGED, "Changed")
    db.commit()
    job_id = job.id
    db.close()

    items = client.get(f"{API}/notifications", headers=headers).json()["items"]
    by_type = {item["type"]: item for item in items}
    assert by_type["job_alert"]["job_id"] == job_id
    assert by_type["status_changed"]["job_id"] is None
