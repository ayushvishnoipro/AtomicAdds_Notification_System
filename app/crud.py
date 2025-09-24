"""CRUD operations for database models."""

import json
from datetime import datetime, date
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from . import models, schemas


# Team CRUD
def get_team(db: Session, team_id: int) -> Optional[models.Team]:
    """Get team by ID."""
    return db.query(models.Team).filter(models.Team.id == team_id).first()


def get_team_by_name(db: Session, name: str) -> Optional[models.Team]:
    """Get team by name."""
    return db.query(models.Team).filter(models.Team.name == name).first()


def get_teams(db: Session, skip: int = 0, limit: int = 100) -> List[models.Team]:
    """Get all teams."""
    return db.query(models.Team).offset(skip).limit(limit).all()


def create_team(db: Session, team: schemas.TeamCreate) -> models.Team:
    """Create a new team."""
    db_team = models.Team(name=team.name)
    db.add(db_team)
    db.commit()
    db.refresh(db_team)
    return db_team


# User CRUD
def get_user(db: Session, user_id: int) -> Optional[models.User]:
    """Get user by ID."""
    return db.query(models.User).filter(models.User.id == user_id).first()


def get_users(db: Session, skip: int = 0, limit: int = 100) -> List[models.User]:
    """Get all users."""
    return db.query(models.User).offset(skip).limit(limit).all()


def get_users_by_team_ids(db: Session, team_ids: List[int]) -> List[models.User]:
    """Get users by team IDs."""
    return db.query(models.User).filter(models.User.team_id.in_(team_ids)).all()


def create_user(db: Session, user: schemas.UserCreate) -> models.User:
    """Create a new user."""
    db_user = models.User(name=user.name, team_id=user.team_id)
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


# Alert CRUD
def get_alert(db: Session, alert_id: int) -> Optional[models.Alert]:
    """Get alert by ID."""
    return db.query(models.Alert).filter(models.Alert.id == alert_id).first()


def get_alerts(
    db: Session, 
    severity: Optional[models.SeverityEnum] = None,
    active_only: bool = False,
    skip: int = 0,
    limit: int = 100
) -> List[models.Alert]:
    """Get alerts with optional filtering."""
    query = db.query(models.Alert)
    
    if severity:
        query = query.filter(models.Alert.severity == severity)
    
    if active_only:
        now = datetime.utcnow()
        query = query.filter(
            and_(
                models.Alert.start_at <= now,
                or_(
                    models.Alert.expire_at.is_(None),
                    models.Alert.expire_at >= now
                ),
                models.Alert.archived == False
            )
        )
    
    return query.offset(skip).limit(limit).all()


def create_alert(db: Session, alert: schemas.AlertCreate) -> models.Alert:
    """Create a new alert."""
    audience_json = json.dumps({
        "target_org": alert.target_org,
        "team_ids": alert.team_ids,
        "user_ids": alert.user_ids
    })
    
    db_alert = models.Alert(
        title=alert.title,
        message=alert.message,
        severity=alert.severity,
        start_at=alert.start_at,
        expire_at=alert.expire_at,
        reminders_enabled=alert.reminders_enabled,
        reminder_freq_minutes=alert.reminder_freq_minutes,
        audience_json=audience_json
    )
    db.add(db_alert)
    db.commit()
    db.refresh(db_alert)
    return db_alert


def update_alert(
    db: Session, 
    alert_id: int, 
    alert_update: schemas.AlertUpdate
) -> Optional[models.Alert]:
    """Update an existing alert."""
    db_alert = get_alert(db, alert_id)
    if not db_alert:
        return None
    
    update_data = alert_update.model_dump(exclude_unset=True)
    
    # Handle audience updates
    if any(key in update_data for key in ['target_org', 'team_ids', 'user_ids']):
        current_audience = json.loads(db_alert.audience_json)
        
        if 'target_org' in update_data:
            current_audience['target_org'] = update_data.pop('target_org')
        if 'team_ids' in update_data:
            current_audience['team_ids'] = update_data.pop('team_ids')
        if 'user_ids' in update_data:
            current_audience['user_ids'] = update_data.pop('user_ids')
        
        db_alert.audience_json = json.dumps(current_audience)
    
    # Update other fields
    for field, value in update_data.items():
        setattr(db_alert, field, value)
    
    db_alert.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(db_alert)
    return db_alert


# NotificationDelivery CRUD
def create_notification_delivery(
    db: Session,
    alert_id: int,
    user_id: int,
    channel: str = "inapp"
) -> models.NotificationDelivery:
    """Create a notification delivery record."""
    db_delivery = models.NotificationDelivery(
        alert_id=alert_id,
        user_id=user_id,
        channel=channel,
        delivered=True
    )
    db.add(db_delivery)
    db.commit()
    db.refresh(db_delivery)
    return db_delivery


def get_notification_deliveries(
    db: Session,
    alert_id: Optional[int] = None,
    user_id: Optional[int] = None
) -> List[models.NotificationDelivery]:
    """Get notification deliveries with optional filtering."""
    query = db.query(models.NotificationDelivery)
    
    if alert_id:
        query = query.filter(models.NotificationDelivery.alert_id == alert_id)
    if user_id:
        query = query.filter(models.NotificationDelivery.user_id == user_id)
    
    return query.all()


# UserAlertPreference CRUD
def get_user_alert_preference(
    db: Session,
    user_id: int,
    alert_id: int
) -> Optional[models.UserAlertPreference]:
    """Get user alert preference."""
    return db.query(models.UserAlertPreference).filter(
        and_(
            models.UserAlertPreference.user_id == user_id,
            models.UserAlertPreference.alert_id == alert_id
        )
    ).first()


def get_or_create_user_alert_preference(
    db: Session,
    user_id: int,
    alert_id: int
) -> models.UserAlertPreference:
    """Get or create user alert preference."""
    preference = get_user_alert_preference(db, user_id, alert_id)
    if not preference:
        preference = models.UserAlertPreference(
            user_id=user_id,
            alert_id=alert_id,
            state=models.UserAlertStateEnum.unread
        )
        db.add(preference)
        db.commit()
        db.refresh(preference)
    return preference


def get_user_preferences_for_alert(
    db: Session,
    alert_id: int
) -> List[models.UserAlertPreference]:
    """Get all user preferences for an alert."""
    return db.query(models.UserAlertPreference).filter(
        models.UserAlertPreference.alert_id == alert_id
    ).all()


# Analytics queries
def get_analytics_summary(db: Session) -> Dict[str, Any]:
    """Get analytics summary data."""
    # Total alerts
    total_alerts = db.query(models.Alert).count()
    
    # Total deliveries
    total_delivered = db.query(models.NotificationDelivery).count()
    
    # Total read (based on user preferences)
    total_read = db.query(models.UserAlertPreference).filter(
        models.UserAlertPreference.state == models.UserAlertStateEnum.read
    ).count()
    
    # Snoozed today counts by user
    today = date.today()
    snoozed_today = db.query(models.UserAlertPreference).filter(
        and_(
            models.UserAlertPreference.state == models.UserAlertStateEnum.snoozed,
            models.UserAlertPreference.snoozed_date == today
        )
    ).all()
    
    snoozed_counts = {}
    for pref in snoozed_today:
        user_key = str(pref.user_id)
        snoozed_counts[user_key] = snoozed_counts.get(user_key, 0) + 1
    
    # Severity breakdown
    severity_counts = {}
    alerts = db.query(models.Alert).all()
    for alert in alerts:
        severity = alert.severity.value
        severity_counts[severity] = severity_counts.get(severity, 0) + 1
    
    return {
        "total_alerts": total_alerts,
        "delivered": total_delivered,
        "read": total_read,
        "snoozed_today_counts": snoozed_counts,
        "severity_breakdown": severity_counts
    }


def get_alert_stats(db: Session, alert_id: int) -> Dict[str, int]:
    """Get statistics for a specific alert."""
    delivered_count = db.query(models.NotificationDelivery).filter(
        models.NotificationDelivery.alert_id == alert_id
    ).count()
    
    read_count = db.query(models.UserAlertPreference).filter(
        and_(
            models.UserAlertPreference.alert_id == alert_id,
            models.UserAlertPreference.state == models.UserAlertStateEnum.read
        )
    ).count()
    
    snoozed_count = db.query(models.UserAlertPreference).filter(
        and_(
            models.UserAlertPreference.alert_id == alert_id,
            models.UserAlertPreference.state == models.UserAlertStateEnum.snoozed
        )
    ).count()
    
    return {
        "alert_id": alert_id,
        "delivered_count": delivered_count,
        "read_count": read_count,
        "snoozed_count": snoozed_count
    }
