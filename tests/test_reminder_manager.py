"""Tests for ReminderManager functionality."""

import pytest
from datetime import datetime, date
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app import models, crud, schemas
from app.services.reminder_manager import ReminderManager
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
    
    return {
        "teams": {"engineering": engineering, "marketing": marketing},
        "users": {"alice": alice, "bob": bob, "carol": carol}
    }


def test_reminder_manager_run_once_basic(db, sample_data):
    """Test basic reminder manager functionality."""
    users_data = sample_data["users"]
    
    # Create active alert with reminders enabled
    alert = crud.create_alert(db, schemas.AlertCreate(
        title="Test reminder alert",
        message="This should trigger reminders",
        start_at=datetime.utcnow(),
        expire_at=None,
        reminders_enabled=True,
        target_org=True
    ))
    
    # Run reminder sweep
    reminder_manager = ReminderManager()
    result = reminder_manager.run_once(db)
    
    # Should process 1 alert and deliver to all 3 users
    assert result["alerts_processed"] == 1
    assert result["delivered_count"] == 3
    
    # Verify deliveries were created
    deliveries = crud.get_notification_deliveries(db, alert_id=alert.id)
    assert len(deliveries) == 3
    
    # Verify all users have deliveries
    user_ids_with_deliveries = [d.user_id for d in deliveries]
    assert users_data["alice"].id in user_ids_with_deliveries
    assert users_data["bob"].id in user_ids_with_deliveries
    assert users_data["carol"].id in user_ids_with_deliveries


def test_reminder_manager_skips_snoozed_users(db, sample_data):
    """Test that reminder manager skips users who snoozed alerts."""
    users_data = sample_data["users"]
    alice = users_data["alice"]
    
    # Create active alert with reminders enabled
    alert = crud.create_alert(db, schemas.AlertCreate(
        title="Test reminder alert",
        message="This should trigger reminders",
        start_at=datetime.utcnow(),
        expire_at=None,
        reminders_enabled=True,
        target_org=True
    ))
    
    # Alice snoozes the alert
    preference = crud.get_or_create_user_alert_preference(db, alice.id, alert.id)
    preference.snooze()
    db.commit()
    
    # Run reminder sweep
    reminder_manager = ReminderManager()
    result = reminder_manager.run_once(db)
    
    # Should process 1 alert but only deliver to 2 users (Bob and Carol)
    assert result["alerts_processed"] == 1
    assert result["delivered_count"] == 2
    
    # Verify deliveries were created for non-snoozed users only
    deliveries = crud.get_notification_deliveries(db, alert_id=alert.id)
    assert len(deliveries) == 2
    
    user_ids_with_deliveries = [d.user_id for d in deliveries]
    assert alice.id not in user_ids_with_deliveries
    assert users_data["bob"].id in user_ids_with_deliveries
    assert users_data["carol"].id in user_ids_with_deliveries


def test_reminder_manager_skips_disabled_reminders(db, sample_data):
    """Test that reminder manager skips alerts with reminders disabled."""
    # Create alert with reminders disabled
    alert = crud.create_alert(db, schemas.AlertCreate(
        title="No reminders alert",
        message="This should not trigger reminders",
        start_at=datetime.utcnow(),
        expire_at=None,
        reminders_enabled=False,
        target_org=True
    ))
    
    # Run reminder sweep
    reminder_manager = ReminderManager()
    result = reminder_manager.run_once(db)
    
    # Should not process any alerts
    assert result["alerts_processed"] == 0
    assert result["delivered_count"] == 0
    
    # Verify no deliveries were created
    deliveries = crud.get_notification_deliveries(db, alert_id=alert.id)
    assert len(deliveries) == 0


def test_reminder_manager_skips_inactive_alerts(db, sample_data):
    """Test that reminder manager skips inactive alerts."""
    # Create future alert (not yet active)
    future_alert = crud.create_alert(db, schemas.AlertCreate(
        title="Future alert",
        message="Not yet active",
        start_at=datetime(2030, 1, 1),
        expire_at=None,
        reminders_enabled=True,
        target_org=True
    ))
    
    # Create expired alert
    expired_alert = crud.create_alert(db, schemas.AlertCreate(
        title="Expired alert",
        message="Already expired",
        start_at=datetime(2020, 1, 1),
        expire_at=datetime(2020, 1, 2),
        reminders_enabled=True,
        target_org=True
    ))
    
    # Create archived alert
    archived_alert = crud.create_alert(db, schemas.AlertCreate(
        title="Archived alert",
        message="This is archived",
        start_at=datetime.utcnow(),
        expire_at=None,
        reminders_enabled=True,
        target_org=True
    ))
    crud.update_alert(db, archived_alert.id, schemas.AlertUpdate(archived=True))
    
    # Run reminder sweep
    reminder_manager = ReminderManager()
    result = reminder_manager.run_once(db)
    
    # Should not process any alerts
    assert result["alerts_processed"] == 0
    assert result["delivered_count"] == 0


def test_reminder_manager_multiple_alerts(db, sample_data):
    """Test reminder manager with multiple active alerts."""
    teams = sample_data["teams"]
    
    # Create org-wide alert
    org_alert = crud.create_alert(db, schemas.AlertCreate(
        title="Org alert",
        message="For everyone",
        start_at=datetime.utcnow(),
        expire_at=None,
        reminders_enabled=True,
        target_org=True
    ))
    
    # Create team-specific alert
    team_alert = crud.create_alert(db, schemas.AlertCreate(
        title="Engineering alert",
        message="For engineering team",
        start_at=datetime.utcnow(),
        expire_at=None,
        reminders_enabled=True,
        target_org=False,
        team_ids=[teams["engineering"].id]
    ))
    
    # Run reminder sweep
    reminder_manager = ReminderManager()
    result = reminder_manager.run_once(db)
    
    # Should process 2 alerts
    assert result["alerts_processed"] == 2
    # Org alert: 3 deliveries, Team alert: 2 deliveries = 5 total
    assert result["delivered_count"] == 5
    
    # Verify deliveries for org alert (all users)
    org_deliveries = crud.get_notification_deliveries(db, alert_id=org_alert.id)
    assert len(org_deliveries) == 3
    
    # Verify deliveries for team alert (engineering users only)
    team_deliveries = crud.get_notification_deliveries(db, alert_id=team_alert.id)
    assert len(team_deliveries) == 2


def test_get_reminder_eligible_users(db, sample_data):
    """Test getting eligible users for reminders."""
    users_data = sample_data["users"]
    alice = users_data["alice"]
    bob = users_data["bob"]
    
    # Create alert
    alert = crud.create_alert(db, schemas.AlertCreate(
        title="Test alert",
        message="For testing eligibility",
        start_at=datetime.utcnow(),
        expire_at=None,
        reminders_enabled=True,
        target_org=True
    ))
    
    reminder_manager = ReminderManager()
    
    # Initially all users should be eligible
    eligible_users = reminder_manager.get_reminder_eligible_users(db, alert)
    assert len(eligible_users) == 3
    
    # Alice snoozes
    preference = crud.get_or_create_user_alert_preference(db, alice.id, alert.id)
    preference.snooze()
    db.commit()
    
    # Now only Bob and Carol should be eligible
    eligible_users = reminder_manager.get_reminder_eligible_users(db, alert)
    assert len(eligible_users) == 2
    
    eligible_names = [u.name for u in eligible_users]
    assert "Alice" not in eligible_names
    assert "Bob" in eligible_names
    assert "Carol" in eligible_names


def test_get_snoozed_users_for_alert(db, sample_data):
    """Test getting snoozed users for an alert."""
    users_data = sample_data["users"]
    alice = users_data["alice"]
    bob = users_data["bob"]
    
    # Create alert
    alert = crud.create_alert(db, schemas.AlertCreate(
        title="Test alert",
        message="For testing snooze status",
        start_at=datetime.utcnow(),
        expire_at=None,
        reminders_enabled=True,
        target_org=True
    ))
    
    reminder_manager = ReminderManager()
    
    # Initially no users should be snoozed
    snoozed_users = reminder_manager.get_snoozed_users_for_alert(db, alert)
    assert len(snoozed_users) == 0
    
    # Alice and Bob snooze
    alice_pref = crud.get_or_create_user_alert_preference(db, alice.id, alert.id)
    alice_pref.snooze()
    
    bob_pref = crud.get_or_create_user_alert_preference(db, bob.id, alert.id)
    bob_pref.snooze()
    
    db.commit()
    
    # Now Alice and Bob should be snoozed
    snoozed_users = reminder_manager.get_snoozed_users_for_alert(db, alert)
    assert len(snoozed_users) == 2
    
    snoozed_names = [u.name for u in snoozed_users]
    assert "Alice" in snoozed_names
    assert "Bob" in snoozed_names
    assert "Carol" not in snoozed_names


def test_reminder_manager_with_team_targeting(db, sample_data):
    """Test reminder manager with team-specific targeting."""
    teams = sample_data["teams"]
    users_data = sample_data["users"]
    
    # Create engineering-only alert
    alert = crud.create_alert(db, schemas.AlertCreate(
        title="Engineering alert",
        message="Only for engineering team",
        start_at=datetime.utcnow(),
        expire_at=None,
        reminders_enabled=True,
        target_org=False,
        team_ids=[teams["engineering"].id]
    ))
    
    # Run reminder sweep
    reminder_manager = ReminderManager()
    result = reminder_manager.run_once(db)
    
    # Should process 1 alert and deliver to 2 engineering users
    assert result["alerts_processed"] == 1
    assert result["delivered_count"] == 2
    
    # Verify deliveries were created for engineering users only
    deliveries = crud.get_notification_deliveries(db, alert_id=alert.id)
    assert len(deliveries) == 2
    
    user_ids_with_deliveries = [d.user_id for d in deliveries]
    assert users_data["alice"].id in user_ids_with_deliveries
    assert users_data["bob"].id in user_ids_with_deliveries
    assert users_data["carol"].id not in user_ids_with_deliveries
