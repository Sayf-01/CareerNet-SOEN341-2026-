"""LA-12 tests for GET /api/v1/jobs/recommendations.

Coverage targets (from the sprint guide):
  200 fake mode        – job seeker with a profile gets up to 5 results
  403 recruiter        – recruiter is rejected
  401 no token         – missing auth header is rejected
  409 empty profile    – no headline and no skills -> 409
  429 rate limit       – 6th request within the hour -> 429
  fallback on AI error – MatchingUnavailableError -> mode="fallback"
  applied jobs excluded – jobs the user applied to never appear
  max 5 items          – at most 5 recommendations
  scores 0-100         – every score is in range
  route reached        – FastAPI does NOT confuse "recommendations" with a job id
"""

import json
from unittest.mock import patch

import pytest

from App.core.rate_limit import recommendations_limiter
from App.main import app
from App.database.connection import get_db
from App.models.application import Application
from App.models.job import Job
from App.models.profile import Profile
from App.models.user import User, UserRole
from tests.conftest import API
from tests.test_ai_matching import fake_gemini


# ---------- autouse reset so tests don't bleed into each other ----------

@pytest.fixture(autouse=True)
def reset_recommendations_limit():
    recommendations_limiter.reset()
    yield


# ---------- helpers ----------

def _new_session():
    return next(app.dependency_overrides[get_db]())


def _register_and_login(client, email, role="JOB_SEEKER"):
    client.post(
        f"{API}/auth/register",
        json={
            "full_name": "Test User",
            "email": email,
            "password": "Password123!",
            "role": role,
        },
    )
    token = client.post(
        f"{API}/auth/login",
        json={"email": email, "password": "Password123!"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _make_job(db, title="Python Developer", description="Build APIs with Python.",
              location="Montreal", category="Software Development", status="open"):
    job = Job(
        title=title,
        company="Acme Corp",
        location=location,
        category=category,
        description=description,
        status=status,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def _add_profile(db, user_id, headline="Python Developer", skills=None, location="Montreal"):
    profile = Profile(
        user_id=user_id,
        headline=headline,
        skills=skills or ["Python", "FastAPI"],
        location=location,
    )
    db.add(profile)
    db.commit()
    return profile


def _get_user_id(db, email):
    return db.query(User).filter(User.email == email).first().id


def get_recs(client, headers):
    return client.get(f"{API}/jobs/recommendations", headers=headers)


# ---------- tests ----------

def test_route_is_reached_not_treated_as_job_id(client):
    """FastAPI must NOT read "recommendations" as an integer job id (would give 422)."""
    # Even without a profile the response must be 401 or 409 or 200, never 422.
    headers = _register_and_login(client, "reach@example.com")
    r = get_recs(client, headers)
    assert r.status_code != 422, "Route was matched as /{id} — move /recommendations above /{id}"


def test_no_token_gives_401(client):
    r = client.get(f"{API}/jobs/recommendations")
    assert r.status_code == 401


def test_recruiter_gives_403(client):
    headers = _register_and_login(client, "recruiter@example.com", role="RECRUITER")
    r = get_recs(client, headers)
    assert r.status_code == 403


def test_empty_profile_gives_409(client):
    """No headline and no skills → 409 with the prescribed detail message."""
    headers = _register_and_login(client, "noprofile@example.com")
    r = get_recs(client, headers)
    assert r.status_code == 409
    assert r.json()["detail"] == "Add skills or a headline to your profile first."


def test_profile_with_only_skills_no_headline_gives_200(client):
    """Skills alone (no headline) are enough to pass the 409 check."""
    headers = _register_and_login(client, "skillsonly@example.com")
    db = _new_session()
    uid = _get_user_id(db, "skillsonly@example.com")
    _add_profile(db, uid, headline="", skills=["Python"])

    r = get_recs(client, headers)
    assert r.status_code == 200


def test_job_seeker_with_profile_gets_200_in_fake_mode(client):
    """Happy path: job seeker with matching jobs gets a 200 RecommendationList."""
    headers = _register_and_login(client, "seeker@example.com")
    db = _new_session()
    uid = _get_user_id(db, "seeker@example.com")
    _add_profile(db, uid)
    _make_job(db)

    r = get_recs(client, headers)
    assert r.status_code == 200
    body = r.json()
    assert "items" in body
    assert "mode" in body
    assert "resume_used" in body
    assert body["mode"] == "fake"


def test_response_shape_matches_recommendation_list(client):
    """Every field in the contract is present."""
    headers = _register_and_login(client, "shape@example.com")
    db = _new_session()
    uid = _get_user_id(db, "shape@example.com")
    _add_profile(db, uid)
    _make_job(db)

    body = get_recs(client, headers).json()
    assert set(body.keys()) >= {"items", "mode", "resume_used", "message"}
    for item in body["items"]:
        assert set(item.keys()) >= {"job_id", "title", "company", "location", "category", "score", "reasons"}


def test_scores_are_between_0_and_100(client):
    """No score may be below 0 or above 100."""
    headers = _register_and_login(client, "scores@example.com")
    db = _new_session()
    uid = _get_user_id(db, "scores@example.com")
    _add_profile(db, uid)
    for i in range(8):
        _make_job(db, title=f"Python Developer {i}")

    body = get_recs(client, headers).json()
    for item in body["items"]:
        assert 0 <= item["score"] <= 100


def test_at_most_5_items(client):
    """Even with many matching jobs the response has at most 5 items."""
    headers = _register_and_login(client, "max5@example.com")
    db = _new_session()
    uid = _get_user_id(db, "max5@example.com")
    _add_profile(db, uid)
    for i in range(10):
        _make_job(db, title=f"Python Developer {i}", description="Python FastAPI backend")

    body = get_recs(client, headers).json()
    assert len(body["items"]) <= 5


def test_applied_jobs_never_appear(client):
    """Jobs the user has already applied to must not be recommended."""
    headers = _register_and_login(client, "applied@example.com")
    db = _new_session()
    uid = _get_user_id(db, "applied@example.com")
    _add_profile(db, uid)

    job = _make_job(db, title="Python Developer", description="Python FastAPI backend roles")

    # Apply to the only job
    application = Application(user_id=uid, job_id=job.id, status="pending")
    db.add(application)
    db.commit()

    body = get_recs(client, headers).json()
    returned_ids = [item["job_id"] for item in body["items"]]
    assert job.id not in returned_ids


def test_rate_limit_gives_429_on_sixth_request(client):
    """The 6th request within the hour must be rejected with 429."""
    headers = _register_and_login(client, "ratelimit@example.com")
    db = _new_session()
    uid = _get_user_id(db, "ratelimit@example.com")
    _add_profile(db, uid)
    _make_job(db)

    for _ in range(5):
        r = get_recs(client, headers)
        assert r.status_code == 200

    r = get_recs(client, headers)
    assert r.status_code == 429


def test_malformed_provider_answer_uses_keyword_fallback(client, monkeypatch):
    from tests.test_ai_matching import fake_gemini

    monkeypatch.setenv("AI_MATCHING_MODE", "real")
    monkeypatch.setenv("AI_API_KEY", "test-key-not-real")
    monkeypatch.setenv("AI_MODEL", "test-model")
    headers = _register_and_login(client, "fallback@example.com")
    db = _new_session()
    uid = _get_user_id(db, "fallback@example.com")
    _add_profile(db, uid)
    job = _make_job(db, title="Python Developer", description="Python FastAPI work")
    sent = fake_gemini(monkeypatch, "Private fictional provider message")
    r = get_recs(client, headers)

    assert sent
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "fallback"
    assert body["resume_used"] is False
    assert [item["job_id"] for item in body["items"]] == [job.id]
    assert "Private fictional provider message" not in r.text


def test_provider_answer_with_no_valid_matches_uses_keyword_fallback(client, monkeypatch):
    monkeypatch.setenv("AI_MATCHING_MODE", "real")
    monkeypatch.setenv("AI_API_KEY", "test-key-not-real")
    monkeypatch.setenv("AI_MODEL", "test-model")
    headers = _register_and_login(client, "no-valid-matches@example.com")
    db = _new_session()
    _add_profile(db, _get_user_id(db, "no-valid-matches@example.com"))
    job = _make_job(db)
    sent = fake_gemini(monkeypatch, json.dumps([
        {"job_id": job.id + 1, "score": 100, "reasons": ["Python"]},
        {"job_id": job.id, "score": 90, "reasons": ["Great fit"]},
    ]))

    r = get_recs(client, headers)
    assert sent
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "fallback"
    assert body["resume_used"] is False
    assert [item["job_id"] for item in body["items"]] == [job.id]


def test_other_users_data_not_included(client):
    """The response items must only contain jobs, never other users' personal data."""
    headers_a = _register_and_login(client, "usera@example.com")
    headers_b = _register_and_login(client, "userb@example.com")
    db = _new_session()
    uid_a = _get_user_id(db, "usera@example.com")
    uid_b = _get_user_id(db, "userb@example.com")
    _add_profile(db, uid_a)
    _add_profile(db, uid_b)
    _make_job(db)

    body_a = get_recs(client, headers_a).json()
    body_b = get_recs(client, headers_b).json()

    # Verify there are no user ids / emails in the items
    for item in body_a["items"] + body_b["items"]:
        assert "user_id" not in item
        assert "email" not in item
        assert "phone" not in item



def test_resume_text_is_used_when_the_user_has_a_resume(client, monkeypatch):
    """In "ai" mode, with a readable resume uploaded, the answer says the resume was used."""
    from tests.resume_samples import SAMPLE_RESUME_TEXT, make_pdf_bytes

    monkeypatch.setenv("AI_MATCHING_MODE", "real")
    monkeypatch.setenv("AI_API_KEY", "test-key-not-real")
    headers = _register_and_login(client, "withresume@example.com")
    db = _new_session()
    uid = _get_user_id(db, "withresume@example.com")
    _add_profile(db, uid)
    _make_job(db)
    client.post(
        f"{API}/resumes",
        files={"file": ("cv.pdf", make_pdf_bytes(SAMPLE_RESUME_TEXT), "application/pdf")},
        headers=headers,
    )

    with patch("App.routers.jobs.match_jobs", return_value=[]):
        r = get_recs(client, headers)

    assert r.status_code == 200
    assert r.json()["resume_used"] is True


def test_unreadable_resume_does_not_block_recommendations(client):
    """A resume whose text cannot be read is skipped, not an error."""
    headers = _register_and_login(client, "scan@example.com")
    db = _new_session()
    uid = _get_user_id(db, "scan@example.com")
    _add_profile(db, uid)
    _make_job(db)
    client.post(
        f"{API}/resumes",
        files={"file": ("cv.doc", b"old word file", "application/msword")},
        headers=headers,
    )

    r = get_recs(client, headers)

    assert r.status_code == 200
    assert r.json()["resume_used"] is False


def test_resume_is_not_reported_as_used_in_fake_mode(client):
    """Keyword scoring never reads the resume, so resume_used must be false."""
    from tests.resume_samples import SAMPLE_RESUME_TEXT, make_pdf_bytes

    headers = _register_and_login(client, "fakeresume@example.com")
    db = _new_session()
    uid = _get_user_id(db, "fakeresume@example.com")
    _add_profile(db, uid)
    _make_job(db)
    client.post(
        f"{API}/resumes",
        files={"file": ("cv.pdf", make_pdf_bytes(SAMPLE_RESUME_TEXT), "application/pdf")},
        headers=headers,
    )

    r = get_recs(client, headers)

    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "fake"
    assert body["resume_used"] is False


def test_mode_is_fake_when_real_mode_is_on_but_no_api_key(client, monkeypatch):
    """Real mode without an API key runs keyword scoring, so the response must say "fake"."""
    monkeypatch.setenv("AI_MATCHING_MODE", "real")
    monkeypatch.setenv("AI_API_KEY", "")
    headers = _register_and_login(client, "nokey@example.com")
    db = _new_session()
    uid = _get_user_id(db, "nokey@example.com")
    _add_profile(db, uid)
    _make_job(db)

    r = get_recs(client, headers)
    assert r.status_code == 200
    assert r.json()["mode"] == "fake"


def test_mode_is_ai_when_real_mode_and_api_key_are_set(client, monkeypatch):
    """A validated provider match is returned in ai mode."""
    monkeypatch.setenv("AI_MATCHING_MODE", "real")
    monkeypatch.setenv("AI_API_KEY", "test-key-not-real")
    monkeypatch.setenv("AI_MODEL", "test-model")
    headers = _register_and_login(client, "withkey@example.com")
    db = _new_session()
    uid = _get_user_id(db, "withkey@example.com")
    profile = _add_profile(db, uid)
    profile.summary = "Test User works with Python."
    db.commit()
    job = _make_job(db)

    sent = fake_gemini(monkeypatch, json.dumps([
        {"job_id": job.id, "score": 90, "reasons": ["Python matches your skills"]},
    ]))
    r = get_recs(client, headers)
    assert r.status_code == 200
    assert r.json()["mode"] == "ai"
    assert [item["job_id"] for item in r.json()["items"]] == [job.id]
    assert "Test User" not in sent["body"]["contents"][0]["parts"][0]["text"]


def test_jobs_that_match_nothing_are_not_recommended(client):
    """A job with score 0 (no skill, headline or location match) is left out, like in the fallback."""
    headers = _register_and_login(client, "nomatch@example.com")
    db = _new_session()
    uid = _get_user_id(db, "nomatch@example.com")
    _add_profile(db, uid, headline="Python Developer", skills=["Python"], location="Montreal")
    _make_job(db, title="Baker", description="Bake bread every morning.", location="Paris")

    r = get_recs(client, headers)

    assert r.status_code == 200
    body = r.json()
    assert body["items"] == []
    assert body["message"] == "No matching jobs found yet."
