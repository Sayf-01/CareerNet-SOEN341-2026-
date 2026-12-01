from contextlib import contextmanager

import pytest

from App.crud.job_alerts import create_job_alerts, job_matches
from App.database.connection import get_db
from App.job_statuses import ARCHIVED, OPEN
from App.main import app
from App.models.job import Job
from App.models.notification import Notification
from App.models.saved_search import SavedSearch
from App.routers import recruiter as recruiter_router
from tests.conftest import API
from tests.test_notification_hooks import JOB, login_as


@pytest.mark.parametrize(
    ("filters", "matches"),
    [
        ({"keyword": "Frontend"}, True),
        ({"keyword": "Acme"}, True),
        ({"keyword": "React"}, True),
        ({"location": "Montreal"}, True),
        ({"category": "Software Development"}, True),
        ({"keyword": " REACT ", "location": " mONTREAL ", "category": "software DEVELOPMENT"}, True),
        ({"keyword": "", "location": " ", "category": "\t"}, True),
        ({"keyword": None, "location": None, "category": None}, True),
        ({"keyword": "Python", "location": "Montreal", "category": "Software Development"}, False),
        ({"keyword": "React", "location": "Mont", "category": "Software Development"}, False),
        ({"keyword": "React", "location": "Montreal", "category": "Software"}, False),
    ],
    ids=[
        "title", "company", "description", "location", "category", "all-case-insensitive",
        "blank", "null", "wrong-keyword", "wrong-location", "wrong-category",
    ],
)
def test_job_matches_all_filled_filters(filters, matches):
    assert job_matches(Job(**JOB), SavedSearch(**filters)) is matches


def test_job_matches_handles_nullable_fields():
    job = Job(title=None, company=None, description=None, location=None, category=None)
    assert job_matches(job, SavedSearch())
    assert not job_matches(job, SavedSearch(keyword="React"))
    assert not job_matches(job, SavedSearch(location="Montreal"))
    assert not job_matches(job, SavedSearch(category="Software Development"))


def open_test_db():
    return contextmanager(app.dependency_overrides[get_db])()


def save_search(user_id, **filters):
    with open_test_db() as db:
        db.add(SavedSearch(user_id=user_id, **filters))
        db.commit()


def test_creates_alert_in_callers_transaction_and_deduplicates_retries(client):
    _, seeker_id = login_as(client, "seeker@example.com", "JOB_SEEKER")
    save_search(seeker_id, keyword="React")
    with open_test_db() as db:
        job = Job(**JOB, status=OPEN)
        db.add(job)
        db.flush()

        assert create_job_alerts(db, job) == 1
        assert create_job_alerts(db, job) == 0
        alert = db.query(Notification).one()
        assert alert.user_id == seeker_id
        assert alert.type == "job_alert"
        assert alert.message == "New job matching your search: Frontend Developer at Acme"
        assert alert.job_id == job.id
        assert alert.event_key == f"job_alert:{job.id}"

        db.rollback()

    with open_test_db() as db:
        assert db.query(Job).count() == 0
        assert db.query(Notification).count() == 0


def test_creates_one_alert_per_eligible_user(client):
    _, recruiter_id = login_as(client, "owner@example.com", "RECRUITER")
    _, other_recruiter_id = login_as(client, "other-owner@example.com", "RECRUITER")
    _, first_id = login_as(client, "first@example.com", "JOB_SEEKER")
    _, second_id = login_as(client, "second@example.com", "JOB_SEEKER")
    _, unmatched_id = login_as(client, "unmatched@example.com", "JOB_SEEKER")
    login_as(client, "no-search@example.com", "JOB_SEEKER")
    save_search(recruiter_id, keyword="React")
    save_search(other_recruiter_id, keyword="React")
    save_search(first_id, keyword="React")
    save_search(first_id, location="Montreal")
    save_search(second_id, category="Software Development")
    save_search(unmatched_id, keyword="React", location="Toronto")

    with open_test_db() as db:
        job = Job(**JOB, recruiter_id=recruiter_id, status=OPEN)
        db.add(job)
        db.flush()

        assert create_job_alerts(db, job) == 2
        alerts = db.query(Notification).order_by(Notification.user_id).all()
        assert [alert.user_id for alert in alerts] == sorted([first_id, second_id])


def test_non_open_job_does_not_create_alerts(client):
    _, seeker_id = login_as(client, "seeker@example.com", "JOB_SEEKER")
    save_search(seeker_id, keyword="React")
    with open_test_db() as db:
        job = Job(**JOB, status=ARCHIVED)
        db.add(job)
        db.flush()

        assert create_job_alerts(db, job) == 0
        assert db.query(Notification).count() == 0


def test_alert_message_respects_database_length_limit(client):
    _, seeker_id = login_as(client, "seeker@example.com", "JOB_SEEKER")
    save_search(seeker_id, keyword="React")
    title, company = "T" * 180, "C" * 180
    with open_test_db() as db:
        job = Job(**{**JOB, "title": title, "company": company}, status=OPEN)
        db.add(job)
        db.flush()

        assert create_job_alerts(db, job) == 1
        message = db.query(Notification).one().message
        assert len(message) == 255
        assert message == f"New job matching your search: {title} at {company}"[:255]


def test_job_creation_surfaces_alert_only_to_the_matching_seeker(client):
    recruiter, _ = login_as(client, "owner@example.com", "RECRUITER")
    seeker, seeker_id = login_as(client, "seeker@example.com", "JOB_SEEKER")
    other, _ = login_as(client, "other@example.com", "JOB_SEEKER")
    save_search(seeker_id, keyword="React")

    created = client.post(f"{API}/recruiter/jobs", headers=recruiter, json=JOB)
    assert created.status_code == 201
    assert created.json()["title"] == JOB["title"]
    assert created.json()["status"] == OPEN

    response = client.get(f"{API}/notifications", headers=seeker)
    assert response.status_code == 200
    assert response.json()["unread_count"] == 1
    [alert] = response.json()["items"]
    assert alert["type"] == "job_alert"
    assert alert["message"] == "New job matching your search: Frontend Developer at Acme"
    assert alert["job_id"] == created.json()["id"]
    assert alert["application_id"] is None
    assert client.get(f"{API}/notifications", headers=other).json()["items"] == []
    assert client.get(f"{API}/notifications", headers=recruiter).json()["items"] == []


def test_job_creation_without_saved_searches_still_succeeds(client):
    recruiter, _ = login_as(client, "owner@example.com", "RECRUITER")
    response = client.post(f"{API}/recruiter/jobs", headers=recruiter, json=JOB)

    assert response.status_code == 201
    with open_test_db() as db:
        assert db.get(Job, response.json()["id"]).title == JOB["title"]
        assert db.query(Notification).count() == 0


def test_edit_archive_and_unarchive_do_not_trigger_alerts(client):
    recruiter, _ = login_as(client, "owner@example.com", "RECRUITER")
    seeker, seeker_id = login_as(client, "seeker@example.com", "JOB_SEEKER")
    created = client.post(f"{API}/recruiter/jobs", headers=recruiter, json=JOB)
    assert created.status_code == 201
    job_url = f"{API}/recruiter/jobs/{created.json()['id']}"
    save_search(seeker_id, keyword="React")

    assert client.patch(job_url, headers=recruiter, json={"title": "React Developer"}).status_code == 200
    assert client.post(f"{job_url}/archive", headers=recruiter).json()["status"] == ARCHIVED
    assert client.post(f"{job_url}/unarchive", headers=recruiter).json()["status"] == OPEN
    assert client.get(f"{API}/notifications", headers=seeker).json()["items"] == []


def test_failure_after_alert_flush_rolls_back_job_and_alert(client, monkeypatch):
    recruiter, _ = login_as(client, "owner@example.com", "RECRUITER")
    _, seeker_id = login_as(client, "seeker@example.com", "JOB_SEEKER")
    save_search(seeker_id, keyword="React")

    def fail_after_creating_alert(db, job):
        assert job.id is not None
        assert create_job_alerts(db, job) == 1
        assert db.query(Notification).one().job_id == job.id
        raise RuntimeError("Simulated alert failure")

    monkeypatch.setattr(recruiter_router, "create_job_alerts", fail_after_creating_alert)
    with pytest.raises(RuntimeError, match="Simulated alert failure"):
        client.post(f"{API}/recruiter/jobs", headers=recruiter, json=JOB)

    with open_test_db() as db:
        assert db.query(Job).count() == 0
        assert db.query(Notification).count() == 0
