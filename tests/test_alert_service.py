"""Tests for AlertService functionality."""

import pytest
from datetime import datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app import models, crud, schemas
from app.services.alert_service import AlertService


# Test database setup
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture
def db():
    """Create a test database session."""
    Base.metadata.create_all(bind=engine)
    db_session = TestingSessionLocal()
    try:
        yield db_session
    finally:
        db_session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def sample_data(db):
    """Create sample teams, users, and alerts for testing."""
    # Create teams
    engineering = crud.create_team(db, schemas.TeamCreate(name="Engineering"))
    marketing = crud.create_team(db, schemas.TeamCreate(name="Marketing"))
    
    # Create users
    alice = crud.create_user(db, schemas.UserCreate(name="Alice", team_id=engineering.id))
    bob = crud.create_user(db, schemas.UserCreate(name="Bob", team_id=engineering.id))
    carol = crud.create_user(db, schemas.UserCreate(name="Carol", team_id=marketing.id))
    david = crud.create_user(db, schemas.UserCreate(name="David"))  # No team
    
    return {
        "teams": {"engineering": engineering, "marketing": marketing},
        "users": {"alice": alice, "bob": bob, "carol": carol, "david": david}
    }


def test_resolve_audience_users_org_wide(db, sample_data):
    """Test audience resolution for org-wide alerts."""
    # Create org-wide alert
    alert = crud.create_alert(db, schemas.AlertCreate(
        title="Org-wide alert",
        message="This targets everyone",
        start_at=datetime.utcnow(),
        target_org=True,
        team_ids=[],
        user_ids=[]
    ))
    
    # Resolve audience
    users = AlertService.resolve_audience_users(db, alert)
    
    # Should include all users
    assert len(users) == 4
    user_names = [u.name for u in users]
    assert "Alice" in user_names
    assert "Bob" in user_names
    assert "Carol" in user_names
    assert "David" in user_names


def test_resolve_audience_users_team_targeting(db, sample_data):
    """Test audience resolution for team-based alerts."""
    teams = sample_data["teams"]
    
    # Create team-specific alert
    alert = crud.create_alert(db, schemas.AlertCreate(
        title="Engineering alert",
        message="This targets engineering team",
        start_at=datetime.utcnow(),
        target_org=False,
        team_ids=[teams["engineering"].id],
        user_ids=[]
    ))
    
    # Resolve audience
    users = AlertService.resolve_audience_users(db, alert)
    
    # Should include only engineering team members
    assert len(users) == 2
    user_names = [u.name for u in users]
    assert "Alice" in user_names
    assert "Bob" in user_names
    assert "Carol" not in user_names
    assert "David" not in user_names


def test_resolve_audience_users_user_targeting(db, sample_data):
    """Test audience resolution for individual user alerts."""
    users_data = sample_data["users"]
    
    # Create user-specific alert
    alert = crud.create_alert(db, schemas.AlertCreate(
        title="Alice and David alert",
        message="This targets specific users",
        start_at=datetime.utcnow(),
        target_org=False,
        team_ids=[],
        user_ids=[users_data["alice"].id, users_data["david"].id]
    ))
    
    # Resolve audience
    users = AlertService.resolve_audience_users(db, alert)
    
    # Should include only specified users
    assert len(users) == 2
    user_names = [u.name for u in users]
    assert "Alice" in user_names
    assert "David" in user_names
    assert "Bob" not in user_names
    assert "Carol" not in user_names


def test_resolve_audience_users_mixed_targeting(db, sample_data):
    """Test audience resolution with both team and user targeting."""
    teams = sample_data["teams"]
    users_data = sample_data["users"]
    
    # Create mixed targeting alert (marketing team + alice from engineering)
    alert = crud.create_alert(db, schemas.AlertCreate(
        title="Mixed targeting alert",
        message="Marketing team + Alice",
        start_at=datetime.utcnow(),
        target_org=False,
        team_ids=[teams["marketing"].id],
        user_ids=[users_data["alice"].id]
    ))
    
    # Resolve audience
    users = AlertService.resolve_audience_users(db, alert)
    
    # Should include marketing team + alice (deduplicated)
    assert len(users) == 2
    user_names = [u.name for u in users]
    assert "Alice" in user_names
    assert "Carol" in user_names
    assert "Bob" not in user_names
    assert "David" not in user_names


def test_resolve_audience_users_deduplication(db, sample_data):
    """Test that duplicate users are properly deduplicated."""
    teams = sample_data["teams"]
    users_data = sample_data["users"]
    
    # Create alert targeting engineering team + alice specifically
    # (Alice should appear only once in result)
    alert = crud.create_alert(db, schemas.AlertCreate(
        title="Deduplication test",
        message="Engineering team + Alice specifically",
        start_at=datetime.utcnow(),
        target_org=False,
        team_ids=[teams["engineering"].id],
        user_ids=[users_data["alice"].id]  # Alice is already in engineering
    ))
    
    # Resolve audience
    users = AlertService.resolve_audience_users(db, alert)
    
    # Should include engineering team members only once each
    assert len(users) == 2
    user_names = [u.name for u in users]
    assert "Alice" in user_names
    assert "Bob" in user_names
    
    # Verify Alice appears only once
    alice_count = sum(1 for u in users if u.name == "Alice")
    assert alice_count == 1


def test_get_active_alerts(db, sample_data):
    """Test getting active alerts."""
    now = datetime.utcnow()
    
    # Create various alerts
    active_alert = crud.create_alert(db, schemas.AlertCreate(
        title="Active alert",
        message="Currently active",
        start_at=now,
        expire_at=None,
        target_org=True
    ))
    
    future_alert = crud.create_alert(db, schemas.AlertCreate(
        title="Future alert",
        message="Not yet active",
        start_at=datetime(2030, 1, 1),
        target_org=True
    ))
    
    expired_alert = crud.create_alert(db, schemas.AlertCreate(
        title="Expired alert",
        message="Already expired",
        start_at=datetime(2020, 1, 1),
        expire_at=datetime(2020, 1, 2),
        target_org=True
    ))
    
    archived_alert = crud.create_alert(db, schemas.AlertCreate(
        title="Archived alert",
        message="This is archived",
        start_at=now,
        target_org=True
    ))
    # Archive the alert
    crud.update_alert(db, archived_alert.id, schemas.AlertUpdate(archived=True))
    
    # Get active alerts
    active_alerts = AlertService.get_active_alerts(db)
    
    # Should only include the active alert
    assert len(active_alerts) == 1
    assert active_alerts[0].title == "Active alert"


def test_is_user_eligible_for_reminder(db, sample_data):
    """Test user eligibility for reminders based on snooze status."""
    users_data = sample_data["users"]
    alice = users_data["alice"]
    
    # Create alert
    alert = crud.create_alert(db, schemas.AlertCreate(
        title="Test alert",
        message="For reminder testing",
        start_at=datetime.utcnow(),
        target_org=True
    ))
    
    # User should be eligible initially (no preference exists)
    assert AlertService.is_user_eligible_for_reminder(db, alice.id, alert.id)
    
    # Create preference and mark as unread
    preference = crud.get_or_create_user_alert_preference(db, alice.id, alert.id)
    preference.mark_unread()
    db.commit()
    
    # Should still be eligible
    assert AlertService.is_user_eligible_for_reminder(db, alice.id, alert.id)
    
    # Snooze for today
    preference.snooze()
    db.commit()
    
    # Should not be eligible
    assert not AlertService.is_user_eligible_for_reminder(db, alice.id, alert.id)


def test_get_user_alerts(db, sample_data):
    """Test getting alerts for a specific user."""
    users_data = sample_data["users"]
    teams = sample_data["teams"]
    alice = users_data["alice"]
    
    # Create alerts with different targeting
    org_alert = crud.create_alert(db, schemas.AlertCreate(
        title="Org alert",
        message="For everyone",
        start_at=datetime.utcnow(),
        target_org=True
    ))
    
    team_alert = crud.create_alert(db, schemas.AlertCreate(
        title="Team alert",
        message="For engineering",
        start_at=datetime.utcnow(),
        target_org=False,
        team_ids=[teams["engineering"].id]
    ))
    
    other_team_alert = crud.create_alert(db, schemas.AlertCreate(
        title="Marketing alert",
        message="For marketing only",
        start_at=datetime.utcnow(),
        target_org=False,
        team_ids=[teams["marketing"].id]
    ))
    
    # Get Alice's alerts
    user_alerts = AlertService.get_user_alerts(db, alice.id, active_only=True)
    
    # Alice should see org and engineering alerts, but not marketing
    assert len(user_alerts) == 2
    
    alert_titles = [alert["title"] for alert in user_alerts]
    assert "Org alert" in alert_titles
    assert "Team alert" in alert_titles
    assert "Marketing alert" not in alert_titles
    
    # Check alert structure
    for alert in user_alerts:
        assert "id" in alert
        assert "title" in alert
        assert "state" in alert
        assert "snoozed" in alert
        assert alert["state"] == models.UserAlertStateEnum.unread
        assert alert["snoozed"] is False
