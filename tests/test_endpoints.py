"""Integration tests for API endpoints."""

import pytest
from datetime import datetime, date
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.db import get_db, Base
from app import crud, schemas, models


# Test database setup
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    """Override database dependency for testing."""
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_database():
    """Set up test database before each test."""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def sample_data():
    """Create sample data for testing."""
    db = TestingSessionLocal()
    
    try:
        # Create teams
        engineering = crud.create_team(db, schemas.TeamCreate(name="Engineering"))
        marketing = crud.create_team(db, schemas.TeamCreate(name="Marketing"))
        
        # Create users
        alice = crud.create_user(db, schemas.UserCreate(name="Alice", team_id=engineering.id))
        bob = crud.create_user(db, schemas.UserCreate(name="Bob", team_id=engineering.id))
        carol = crud.create_user(db, schemas.UserCreate(name="Carol", team_id=marketing.id))
        
        # Return just the IDs to avoid session issues
        return {
            "teams": {"engineering": engineering.id, "marketing": marketing.id},
            "users": {"alice": alice.id, "bob": bob.id, "carol": carol.id}
        }
    finally:
        db.close()


def test_create_alert_org_wide(sample_data):
    """Test creating an org-wide alert and triggering reminders."""
    # Create org-wide alert
    alert_data = {
        "title": "System maintenance",
        "message": "Scheduled maintenance tonight",
        "severity": "warning",
        "start_at": datetime.utcnow().isoformat() + "Z",
        "expire_at": None,
        "reminders_enabled": True,
        "target_org": True,
        "team_ids": [],
        "user_ids": []
    }
    
    # Create alert
    response = client.post("/admin/alerts", json=alert_data)
    assert response.status_code == 200
    
    alert_response = response.json()
    assert alert_response["title"] == "System maintenance"
    assert alert_response["audience"]["target_org"] is True
    
    alert_id = alert_response["id"]
    
    # Trigger reminders
    response = client.post("/admin/trigger_reminders")
    assert response.status_code == 200
    
    reminder_response = response.json()
    assert reminder_response["alerts_processed"] == 1
    assert reminder_response["delivered_count"] == 3  # All 3 users
    
    # Check alert stats
    response = client.get(f"/admin/alerts/{alert_id}/stats")
    assert response.status_code == 200
    
    stats = response.json()
    assert stats["delivered_count"] == 3


def test_user_snooze_and_reminder_skip(sample_data):
    """Test user snoozing an alert and being skipped in subsequent reminders."""
    alice_id = sample_data["users"]["alice"]
    
    # Create alert
    alert_data = {
        "title": "Daily reminder",
        "message": "Don't forget to update your status",
        "severity": "info",
        "start_at": datetime.utcnow().isoformat() + "Z",
        "reminders_enabled": True,
        "target_org": True,
        "team_ids": [],
        "user_ids": []
    }
    
    response = client.post("/admin/alerts", json=alert_data)
    assert response.status_code == 200
    alert_id = response.json()["id"]
    
    # First reminder sweep - all users get notified
    response = client.post("/admin/trigger_reminders")
    assert response.status_code == 200
    assert response.json()["delivered_count"] == 3
    
    # Alice snoozes the alert
    response = client.post(f"/user/{alice_id}/alerts/{alert_id}/snooze")
    assert response.status_code == 200
    
    snooze_response = response.json()
    assert snooze_response["status"] == "snoozed"
    assert snooze_response["date"] == date.today().isoformat()
    
    # Second reminder sweep - Alice should be skipped
    response = client.post("/admin/trigger_reminders")
    assert response.status_code == 200
    assert response.json()["delivered_count"] == 2  # Only Bob and Carol
    
    # Check Alice's alerts - should show as snoozed
    response = client.get(f"/user/{alice_id}/alerts")
    assert response.status_code == 200
    
    user_alerts = response.json()
    assert len(user_alerts) == 1
    assert user_alerts[0]["id"] == alert_id
    assert user_alerts[0]["snoozed"] is True
    assert user_alerts[0]["state"] == "snoozed"


def test_team_based_targeting(sample_data):
    """Test team-based alert targeting."""
    engineering_id = sample_data["teams"]["engineering"]
    alice_id = sample_data["users"]["alice"]
    carol_id = sample_data["users"]["carol"]
    
    # Create engineering-only alert
    alert_data = {
        "title": "Engineering standup",
        "message": "Daily standup at 9 AM",
        "severity": "info",
        "start_at": datetime.utcnow().isoformat() + "Z",
        "reminders_enabled": True,
        "target_org": False,
        "team_ids": [engineering_id],
        "user_ids": []
    }
    
    response = client.post("/admin/alerts", json=alert_data)
    assert response.status_code == 200
    alert_id = response.json()["id"]
    
    # Trigger reminders
    response = client.post("/admin/trigger_reminders")
    assert response.status_code == 200
    assert response.json()["delivered_count"] == 2  # Only Alice and Bob
    
    # Check Alice's alerts (engineering team member)
    response = client.get(f"/user/{alice_id}/alerts")
    assert response.status_code == 200
    assert len(response.json()) == 1
    
    # Check Carol's alerts (marketing team member)
    response = client.get(f"/user/{carol_id}/alerts")
    assert response.status_code == 200
    assert len(response.json()) == 0  # Should not see engineering alert


def test_user_read_unread_flow(sample_data):
    """Test user marking alerts as read/unread."""
    alice_id = sample_data["users"]["alice"]
    
    # Create alert
    alert_data = {
        "title": "Important update",
        "message": "Please read this important update",
        "severity": "critical",
        "start_at": datetime.utcnow().isoformat() + "Z",
        "target_org": True,
        "team_ids": [],
        "user_ids": []
    }
    
    response = client.post("/admin/alerts", json=alert_data)
    assert response.status_code == 200
    alert_id = response.json()["id"]
    
    # Trigger initial delivery
    response = client.post("/admin/trigger_reminders")
    assert response.status_code == 200
    
    # Check Alice's alerts - should be unread initially
    response = client.get(f"/user/{alice_id}/alerts")
    assert response.status_code == 200
    user_alerts = response.json()
    assert len(user_alerts) == 1
    assert user_alerts[0]["state"] == "unread"
    
    # Alice marks as read
    response = client.post(f"/user/{alice_id}/alerts/{alert_id}/mark_read")
    assert response.status_code == 200
    assert response.json()["status"] == "success"
    
    # Check alert is now read
    response = client.get(f"/user/{alice_id}/alerts")
    assert response.status_code == 200
    user_alerts = response.json()
    assert user_alerts[0]["state"] == "read"
    assert user_alerts[0]["last_read_at"] is not None
    
    # Alice marks as unread again
    response = client.post(f"/user/{alice_id}/alerts/{alert_id}/mark_unread")
    assert response.status_code == 200
    
    # Check alert is unread again
    response = client.get(f"/user/{alice_id}/alerts")
    assert response.status_code == 200
    user_alerts = response.json()
    assert user_alerts[0]["state"] == "unread"


def test_alert_update(sample_data):
    """Test updating alert properties."""
    # Create alert
    alert_data = {
        "title": "Original title",
        "message": "Original message",
        "severity": "info",
        "start_at": datetime.utcnow().isoformat() + "Z",
        "target_org": True,
        "team_ids": [],
        "user_ids": []
    }
    
    response = client.post("/admin/alerts", json=alert_data)
    assert response.status_code == 200
    alert_id = response.json()["id"]
    
    # Update alert
    update_data = {
        "title": "Updated title",
        "severity": "critical",
        "archived": True
    }
    
    response = client.put(f"/admin/alerts/{alert_id}", json=update_data)
    assert response.status_code == 200
    
    updated_alert = response.json()
    assert updated_alert["title"] == "Updated title"
    assert updated_alert["severity"] == "critical"
    assert updated_alert["archived"] is True
    assert updated_alert["message"] == "Original message"  # Unchanged


def test_analytics_summary(sample_data):
    """Test analytics summary endpoint."""
    alice_id = sample_data["users"]["alice"]
    bob_id = sample_data["users"]["bob"]
    
    # Create some alerts and interactions
    alert_data = {
        "title": "Test alert",
        "message": "For analytics testing",
        "severity": "warning",
        "start_at": datetime.utcnow().isoformat() + "Z",
        "target_org": True,
        "team_ids": [],
        "user_ids": []
    }
    
    response = client.post("/admin/alerts", json=alert_data)
    assert response.status_code == 200
    alert_id = response.json()["id"]
    
    # Trigger deliveries
    response = client.post("/admin/trigger_reminders")
    assert response.status_code == 200
    
    # Have one user mark as read
    response = client.post(f"/user/{alice_id}/alerts/{alert_id}/mark_read")
    assert response.status_code == 200
    
    # Have another user snooze
    response = client.post(f"/user/{bob_id}/alerts/{alert_id}/snooze")
    assert response.status_code == 200
    
    # Check analytics
    response = client.get("/analytics/summary")
    assert response.status_code == 200
    
    analytics = response.json()
    assert analytics["total_alerts"] == 1
    assert analytics["delivered"] == 3
    assert analytics["read"] == 1
    assert analytics["snoozed_today_counts"][str(bob_id)] == 1
    assert analytics["severity_breakdown"]["warning"] == 1


def test_error_handling():
    """Test error handling for invalid requests."""
    # Try to get non-existent alert
    response = client.get("/admin/alerts/999")
    assert response.status_code == 404
    
    # Try to update non-existent alert
    response = client.put("/admin/alerts/999", json={"title": "Updated"})
    assert response.status_code == 404
    
    # Try to get alerts for non-existent user
    response = client.get("/user/999/alerts")
    assert response.status_code == 404
    
    # Try to snooze alert for non-existent user
    response = client.post("/user/999/alerts/1/snooze")
    assert response.status_code == 404


def test_list_alerts_filtering(sample_data):
    """Test alert listing with filtering options."""
    # Create alerts with different severities
    critical_alert = {
        "title": "Critical alert",
        "message": "Critical issue",
        "severity": "critical",
        "start_at": datetime.utcnow().isoformat() + "Z",
        "target_org": True,
        "team_ids": [],
        "user_ids": []
    }
    
    info_alert = {
        "title": "Info alert",
        "message": "Just FYI",
        "severity": "info",
        "start_at": datetime(2030, 1, 1).isoformat() + "Z",  # Future alert
        "target_org": True,
        "team_ids": [],
        "user_ids": []
    }
    
    # Create alerts
    response = client.post("/admin/alerts", json=critical_alert)
    assert response.status_code == 200
    
    response = client.post("/admin/alerts", json=info_alert)
    assert response.status_code == 200
    
    # List all alerts
    response = client.get("/admin/alerts")
    assert response.status_code == 200
    assert len(response.json()) == 2
    
    # Filter by severity
    response = client.get("/admin/alerts?severity=critical")
    assert response.status_code == 200
    alerts = response.json()
    assert len(alerts) == 1
    assert alerts[0]["severity"] == "critical"
    
    # Filter active only
    response = client.get("/admin/alerts?active_only=true")
    assert response.status_code == 200
    alerts = response.json()
    assert len(alerts) == 1  # Only the current critical alert
