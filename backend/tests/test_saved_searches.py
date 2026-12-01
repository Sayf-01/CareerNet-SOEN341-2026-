"""Tests for the saved search API (JA-2)."""

API = "/api/v1"
URL = f"{API}/saved-searches"


def login_as(client, email, role="JOB_SEEKER"):
    client.post(f"{API}/auth/register", json={
        "full_name": "Test User", "email": email, "password": "Password123!", "role": role,
    })
    token = client.post(f"{API}/auth/login", json={"email": email, "password": "Password123!"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_save_search_returns_201_with_trimmed_values(client):
    headers = login_as(client, "seeker@test.com")
    res = client.post(URL, json={"keyword": "  python  ", "location": "Montreal", "category": "   "}, headers=headers)
    assert res.status_code == 201
    body = res.json()
    assert body["keyword"] == "python"
    assert body["location"] == "Montreal"
    assert body["category"] is None
    assert "id" in body and "created_at" in body


def test_save_search_with_only_one_filter(client):
    headers = login_as(client, "seeker@test.com")
    res = client.post(URL, json={"category": "Engineering"}, headers=headers)
    assert res.status_code == 201
    assert res.json()["keyword"] is None


def test_all_blank_filters_returns_422(client):
    headers = login_as(client, "seeker@test.com")
    for body in ({}, {"keyword": "", "location": "  ", "category": None}):
        res = client.post(URL, json=body, headers=headers)
        assert res.status_code == 422
        assert res.json()["detail"] == "Choose at least one filter."


def test_sixth_search_returns_409(client):
    headers = login_as(client, "seeker@test.com")
    for i in range(5):
        assert client.post(URL, json={"keyword": f"job {i}"}, headers=headers).status_code == 201
    res = client.post(URL, json={"keyword": "job 6"}, headers=headers)
    assert res.status_code == 409
    assert res.json()["detail"] == "You can save up to 5 searches."


def test_duplicate_search_ignores_case_and_spaces(client):
    headers = login_as(client, "seeker@test.com")
    client.post(URL, json={"keyword": "Python", "location": "Montreal"}, headers=headers)
    res = client.post(URL, json={"keyword": " python ", "location": "MONTREAL", "category": ""}, headers=headers)
    assert res.status_code == 409
    assert res.json()["detail"] == "You already saved this search."


def test_same_keyword_different_location_is_not_duplicate(client):
    headers = login_as(client, "seeker@test.com")
    client.post(URL, json={"keyword": "python", "location": "Montreal"}, headers=headers)
    res = client.post(URL, json={"keyword": "python", "location": "Toronto"}, headers=headers)
    assert res.status_code == 201


def test_list_returns_newest_first(client):
    headers = login_as(client, "seeker@test.com")
    first = client.post(URL, json={"keyword": "first"}, headers=headers).json()["id"]
    second = client.post(URL, json={"keyword": "second"}, headers=headers).json()["id"]
    res = client.get(URL, headers=headers)
    assert res.status_code == 200
    assert [item["id"] for item in res.json()["items"]] == [second, first]


def test_list_only_shows_my_searches(client):
    mine = login_as(client, "me@test.com")
    other = login_as(client, "other@test.com")
    client.post(URL, json={"keyword": "theirs"}, headers=other)
    assert client.get(URL, headers=mine).json() == {"items": []}


def test_delete_my_search_returns_204(client):
    headers = login_as(client, "seeker@test.com")
    search_id = client.post(URL, json={"keyword": "python"}, headers=headers).json()["id"]
    res = client.delete(f"{URL}/{search_id}", headers=headers)
    assert res.status_code == 204
    assert client.get(URL, headers=headers).json() == {"items": []}


def test_delete_frees_a_slot(client):
    headers = login_as(client, "seeker@test.com")
    ids = [client.post(URL, json={"keyword": f"job {i}"}, headers=headers).json()["id"] for i in range(5)]
    client.delete(f"{URL}/{ids[0]}", headers=headers)
    assert client.post(URL, json={"keyword": "new"}, headers=headers).status_code == 201


def test_delete_someone_elses_search_returns_404(client):
    owner = login_as(client, "owner@test.com")
    other = login_as(client, "other@test.com")
    search_id = client.post(URL, json={"keyword": "python"}, headers=owner).json()["id"]
    res = client.delete(f"{URL}/{search_id}", headers=other)
    assert res.status_code == 404
    assert res.json()["detail"] == "Saved search not found."
    assert len(client.get(URL, headers=owner).json()["items"]) == 1


def test_delete_missing_search_returns_404(client):
    headers = login_as(client, "seeker@test.com")
    res = client.delete(f"{URL}/9999", headers=headers)
    assert res.status_code == 404
    assert res.json()["detail"] == "Saved search not found."


def test_recruiter_gets_403(client):
    headers = login_as(client, "recruiter@test.com", role="RECRUITER")
    for res in (
        client.post(URL, json={"keyword": "python"}, headers=headers),
        client.get(URL, headers=headers),
        client.delete(f"{URL}/1", headers=headers),
    ):
        assert res.status_code == 403
        assert res.json()["detail"] == "Only job seekers can save searches."


def test_not_logged_in_returns_401(client):
    assert client.post(URL, json={"keyword": "python"}).status_code == 401
    assert client.get(URL).status_code == 401
    assert client.delete(f"{URL}/1").status_code == 401


def test_too_long_filter_is_rejected(client):
    headers = login_as(client, "seeker@test.com")
    res = client.post(URL, json={"keyword": "a" * 101}, headers=headers)
    assert res.status_code == 400