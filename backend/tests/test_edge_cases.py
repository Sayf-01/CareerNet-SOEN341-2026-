# LA-13 tests: edge cases and error paths in my files (applications, analytics, notifications)
# that the coverage report does not show, because the lines already run in other tests.

from App.crud import notifications as notification_service
from App.database.connection import get_db
from App.main import app
from tests.conftest import API

JOB = {
    "title": "Frontend Developer",
    "company": "Acme",
    "location": "Montreal",
    "category": "Software Development",
    "description": "Build the job board UI in React.",
}


# ---------- helpers ----------

def login_as(client, email, role):
    # registers and logs in; returns the headers and the user's id
    user_id = client.post(
        f"{API}/auth/register",
        json={"full_name": "Test User", "email": email, "password": "Password123!", "role": role},
    ).json()["user"]["id"]
    token = client.post(
        f"{API}/auth/login", json={"email": email, "password": "Password123!"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, user_id


def upload_resume(client, seeker):
    return client.post(
        f"{API}/resumes",
        files={"file": ("cv.pdf", b"%PDF-1.4 test", "application/pdf")},
        headers=seeker,
    ).json()["id"]


def apply(client, seeker, job_id):
    return client.post(
        f"{API}/applications",
        json={"job_id": job_id, "resume_id": upload_resume(client, seeker)},
        headers=seeker,
    )


def notifications_count(user_id):
    db = next(app.dependency_overrides[get_db]())
    count = len(notification_service.list_notifications(db, user_id))
    db.close()
    return count


# ---------- notifications (LA-7) ----------

def test_read_all_with_no_notifications_updates_nothing(client):
    seeker, _ = login_as(client, "seeker@example.com", "JOB_SEEKER")

    response = client.post(f"{API}/notifications/read-all", headers=seeker)

    assert response.status_code == 200
    assert response.json() == {"updated": 0}


def test_read_all_twice_updates_nothing_the_second_time(client):
    seeker, seeker_id = login_as(client, "seeker@example.com", "JOB_SEEKER")
    db = next(app.dependency_overrides[get_db]())
    notification_service.create_notification(db, seeker_id, "status_changed", "Hello")
    db.commit()
    db.close()

    first = client.post(f"{API}/notifications/read-all", headers=seeker)
    second = client.post(f"{API}/notifications/read-all", headers=seeker)

    assert first.json() == {"updated": 1}
    assert second.json() == {"updated": 0}


def test_marking_the_same_notification_twice_keeps_it_read(client):
    seeker, seeker_id = login_as(client, "seeker@example.com", "JOB_SEEKER")
    db = next(app.dependency_overrides[get_db]())
    notification_id = notification_service.create_notification(db, seeker_id, "status_changed", "Hi").id
    db.commit()
    db.close()

    client.post(f"{API}/notifications/{notification_id}/read", headers=seeker)
    again = client.post(f"{API}/notifications/{notification_id}/read", headers=seeker)

    assert again.status_code == 200
    assert again.json()["is_read"] is True
    assert client.get(f"{API}/notifications", headers=seeker).json()["unread_count"] == 0


# ---------- analytics (LA-4, LA-5) ----------

def test_recruiter_with_no_jobs_gets_an_empty_summary(client):
    recruiter, _ = login_as(client, "recruiter@example.com", "RECRUITER")

    response = client.get(f"{API}/applications/me/summary", headers=recruiter)

    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert set(response.json()["by_status"].values()) == {0}


def test_recruiter_with_no_jobs_gets_empty_activity(client):
    recruiter, _ = login_as(client, "recruiter@example.com", "RECRUITER")

    response = client.get(f"{API}/applications/me/activity", headers=recruiter)

    assert response.status_code == 200
    assert len(response.json()["points"]) == 30
    assert sum(point["count"] for point in response.json()["points"]) == 0


# ---------- applying (LA-3, LA-8) ----------

def test_applying_to_an_archived_job_is_422_and_notifies_nobody(client):
    recruiter, recruiter_id = login_as(client, "recruiter@example.com", "RECRUITER")
    seeker, _ = login_as(client, "seeker@example.com", "JOB_SEEKER")
    job_id = client.post(f"{API}/recruiter/jobs", json=JOB, headers=recruiter).json()["id"]
    client.post(f"{API}/recruiter/jobs/{job_id}/archive", headers=recruiter)

    response = apply(client, seeker, job_id)

    assert response.status_code == 422
    assert response.json() == {"detail": "This job is closed."}
    assert notifications_count(recruiter_id) == 0  # no notification for an application that failed
    assert client.get(f"{API}/applications/me/summary", headers=seeker).json()["total"] == 0


# ---------- analytics branches found with branch coverage (application_stats.py) ----------

def test_summary_ignores_a_status_that_is_not_one_of_the_five(client):
    # An old or unknown status left in the database is not counted and adds no sixth bar.
    from App.models.application import Application

    recruiter, _ = login_as(client, "recruiter@example.com", "RECRUITER")
    seeker, _ = login_as(client, "seeker@example.com", "JOB_SEEKER")
    job_id = client.post(f"{API}/recruiter/jobs", json=JOB, headers=recruiter).json()["id"]
    application_id = apply(client, seeker, job_id).json()["id"]
    db = next(app.dependency_overrides[get_db]())
    db.get(Application, application_id).status = "Withdrawn"
    db.commit()
    db.close()

    body = client.get(f"{API}/applications/me/summary", headers=seeker).json()

    assert body["total"] == 0
    assert "Withdrawn" not in body["by_status"]
    assert len(body["by_status"]) == 5


def test_activity_handles_dates_that_already_have_a_time_zone(client):
    # PostgreSQL (Neon) returns dates with a time zone; SQLite in the tests does not.
    # A fake session returns one such date: 22:00 in Montreal (UTC-5) is 03:00 the next day in UTC.
    from datetime import datetime, time, timedelta, timezone
    from types import SimpleNamespace

    from App.core.dependencies import get_current_user

    today_utc = datetime.now(timezone.utc).date()
    montreal = timezone(timedelta(hours=-5))
    applied_at = datetime.combine(today_utc, time(3, 0), tzinfo=timezone.utc).astimezone(montreal)
    assert applied_at.date() == today_utc - timedelta(days=1)  # the day before, in Montreal time

    class FakeQuery:
        def filter(self, *conditions):
            return self

        def all(self):
            return [(applied_at,)]

    class FakeSession:
        def query(self, *columns):
            return FakeQuery()

    def fake_db():
        yield FakeSession()

    previous_db = app.dependency_overrides[get_db]
    app.dependency_overrides[get_db] = fake_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
    try:
        points = client.get(f"{API}/applications/me/activity?days=7").json()["points"]
    finally:
        app.dependency_overrides[get_db] = previous_db
        del app.dependency_overrides[get_current_user]

    counts = {point["date"]: point["count"] for point in points}
    assert counts[today_utc.isoformat()] == 1  # counted on its UTC day, not the Montreal day
    assert sum(counts.values()) == 1