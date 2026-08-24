"""
Unit tests for the Mergington High School API.

Uses mongomock to avoid requiring a real MongoDB instance.
"""

import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Helpers / fixtures
# ---------------------------------------------------------------------------

def _make_activities_collection():
    """Return a fresh mongomock collection pre-populated with test data."""
    import mongomock
    client = mongomock.MongoClient()
    col = client["test"]["activities"]
    col.insert_many([
        {
            "_id": "Chess Club",
            "description": "Learn strategies and compete in chess tournaments",
            "schedule": "Mondays and Fridays, 3:15 PM - 4:45 PM",
            "schedule_details": {
                "days": ["Monday", "Friday"],
                "start_time": "15:15",
                "end_time": "16:45",
            },
            "max_participants": 12,
            "participants": ["michael@mergington.edu", "daniel@mergington.edu"],
        },
        {
            "_id": "Programming Class",
            "description": "Learn programming fundamentals and build software projects",
            "schedule": "Tuesdays and Thursdays, 7:00 AM - 8:00 AM",
            "schedule_details": {
                "days": ["Tuesday", "Thursday"],
                "start_time": "07:00",
                "end_time": "08:00",
            },
            "max_participants": 20,
            "participants": ["emma@mergington.edu"],
        },
    ])
    return col


def _make_teachers_collection(password_hash: str = "hashed_pass"):
    """Return a fresh mongomock collection with a test teacher."""
    import mongomock
    client = mongomock.MongoClient()
    col = client["test"]["teachers"]
    col.insert_one({
        "_id": "mrodriguez",
        "username": "mrodriguez",
        "display_name": "Ms. Rodriguez",
        "password": password_hash,
        "role": "teacher",
    })
    return col


@pytest.fixture
def client():
    """
    Build a TestClient with mocked MongoDB collections.

    Both the activities router and auth router import their collections at
    module level, so we patch them in place before importing the FastAPI app.
    """
    import hashlib
    plain_password = "art123"
    hashed = hashlib.sha256(plain_password.encode()).hexdigest()

    activities_col = _make_activities_collection()
    teachers_col = _make_teachers_collection(password_hash=hashed)

    with patch("src.backend.routers.activities.activities_collection", activities_col), \
         patch("src.backend.routers.activities.teachers_collection", teachers_col), \
         patch("src.backend.routers.auth.teachers_collection", teachers_col), \
         patch("src.backend.database.init_database", return_value=None):
        from src.app import app
        with TestClient(app) as test_client:
            yield test_client


# ---------------------------------------------------------------------------
# Tests – GET /activities
# ---------------------------------------------------------------------------

class TestGetActivities:
    def test_returns_all_activities(self, client):
        response = client.get("/activities")
        assert response.status_code == 200
        data = response.json()
        assert "Chess Club" in data
        assert "Programming Class" in data

    def test_filter_by_day(self, client):
        response = client.get("/activities?day=Monday")
        assert response.status_code == 200
        data = response.json()
        assert "Chess Club" in data
        assert "Programming Class" not in data

    def test_filter_by_start_time(self, client):
        response = client.get("/activities?start_time=10:00")
        assert response.status_code == 200
        data = response.json()
        # Chess Club starts at 15:15 (after 10:00) – should be included
        assert "Chess Club" in data
        # Programming Class starts at 07:00 (before 10:00) – should NOT be included
        assert "Programming Class" not in data

    def test_filter_by_end_time(self, client):
        response = client.get("/activities?end_time=09:00")
        assert response.status_code == 200
        data = response.json()
        # Programming Class ends at 08:00 – should be included
        assert "Programming Class" in data
        # Chess Club ends at 16:45 – should NOT be included
        assert "Chess Club" not in data

    def test_activity_has_expected_fields(self, client):
        response = client.get("/activities")
        data = response.json()
        chess = data["Chess Club"]
        assert "description" in chess
        assert "schedule" in chess
        assert "max_participants" in chess
        assert "participants" in chess


# ---------------------------------------------------------------------------
# Tests – GET /activities/days
# ---------------------------------------------------------------------------

class TestGetAvailableDays:
    def test_returns_list_of_days(self, client):
        response = client.get("/activities/days")
        assert response.status_code == 200
        days = response.json()
        assert isinstance(days, list)
        assert "Monday" in days
        assert "Friday" in days
        assert "Tuesday" in days
        assert "Thursday" in days


# ---------------------------------------------------------------------------
# Tests – POST /activities/{name}/signup
# ---------------------------------------------------------------------------

class TestSignup:
    def test_signup_requires_teacher(self, client):
        response = client.post(
            "/activities/Chess Club/signup",
            params={"email": "new@mergington.edu"},
        )
        assert response.status_code == 401

    def test_signup_with_invalid_teacher(self, client):
        response = client.post(
            "/activities/Chess Club/signup",
            params={"email": "new@mergington.edu", "teacher_username": "ghost"},
        )
        assert response.status_code == 401

    def test_signup_activity_not_found(self, client):
        response = client.post(
            "/activities/Unknown Activity/signup",
            params={"email": "new@mergington.edu", "teacher_username": "mrodriguez"},
        )
        assert response.status_code == 404

    def test_signup_already_registered(self, client):
        response = client.post(
            "/activities/Chess Club/signup",
            params={
                "email": "michael@mergington.edu",
                "teacher_username": "mrodriguez",
            },
        )
        assert response.status_code == 400

    def test_signup_success(self, client):
        response = client.post(
            "/activities/Chess Club/signup",
            params={
                "email": "newstudent@mergington.edu",
                "teacher_username": "mrodriguez",
            },
        )
        assert response.status_code == 200
        assert "newstudent@mergington.edu" in response.json()["message"]


# ---------------------------------------------------------------------------
# Tests – POST /activities/{name}/unregister
# ---------------------------------------------------------------------------

class TestUnregister:
    def test_unregister_requires_teacher(self, client):
        response = client.post(
            "/activities/Chess Club/unregister",
            params={"email": "michael@mergington.edu"},
        )
        assert response.status_code == 401

    def test_unregister_activity_not_found(self, client):
        response = client.post(
            "/activities/Nonexistent/unregister",
            params={
                "email": "michael@mergington.edu",
                "teacher_username": "mrodriguez",
            },
        )
        assert response.status_code == 404

    def test_unregister_not_registered(self, client):
        response = client.post(
            "/activities/Chess Club/unregister",
            params={
                "email": "nobody@mergington.edu",
                "teacher_username": "mrodriguez",
            },
        )
        assert response.status_code == 400

    def test_unregister_success(self, client):
        response = client.post(
            "/activities/Chess Club/unregister",
            params={
                "email": "michael@mergington.edu",
                "teacher_username": "mrodriguez",
            },
        )
        assert response.status_code == 200
        assert "michael@mergington.edu" in response.json()["message"]


# ---------------------------------------------------------------------------
# Tests – POST /auth/login
# ---------------------------------------------------------------------------

class TestLogin:
    def test_login_success(self, client):
        response = client.post(
            "/auth/login",
            params={"username": "mrodriguez", "password": "art123"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "mrodriguez"
        assert data["display_name"] == "Ms. Rodriguez"
        assert data["role"] == "teacher"
        assert "password" not in data

    def test_login_wrong_password(self, client):
        response = client.post(
            "/auth/login",
            params={"username": "mrodriguez", "password": "wrong"},
        )
        assert response.status_code == 401

    def test_login_unknown_user(self, client):
        response = client.post(
            "/auth/login",
            params={"username": "ghost", "password": "art123"},
        )
        assert response.status_code == 401


# ---------------------------------------------------------------------------
# Tests – GET /auth/check-session
# ---------------------------------------------------------------------------

class TestCheckSession:
    def test_check_session_valid(self, client):
        response = client.get(
            "/auth/check-session",
            params={"username": "mrodriguez"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "mrodriguez"

    def test_check_session_invalid(self, client):
        response = client.get(
            "/auth/check-session",
            params={"username": "nobody"},
        )
        assert response.status_code == 404
