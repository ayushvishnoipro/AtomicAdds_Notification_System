"""Alert service for managing alerts and audience resolution."""

import json
from datetime import datetime
from typing import List, Optional
from sqlalchemy.orm import Session

from .. import crud, models
from ..utils import (
    parse_audience_json, 
    is_alert_active, 
    deduplicate_user_list,
    log_alert_action
)


class AlertService:
    """Service for managing alerts and audience resolution."""
    
    @staticmethod
    def resolve_audience_users(db: Session, alert: models.Alert) -> List[models.User]:
        """
        Resolve the target users for an alert based on its audience configuration.
        
        This implements the Observer-like audience resolution pattern where
        different audience targeting strategies are resolved to actual users.
        
        Args:
            db: Database session
            alert: Alert with audience configuration
        
        Returns:
            List of unique users that should receive the alert
        """
        audience = parse_audience_json(alert.audience_json)
        target_users = []
        
        # If target_org is True, get all users
        if audience.get("target_org", False):
            target_users.extend(crud.get_users(db))
            log_alert_action(
                action="audience_resolved_org_wide",
                alert_id=alert.id,
                user_count=len(target_users)
            )
        else:
            # Get users by team IDs
            team_ids = audience.get("team_ids", [])
            if team_ids:
                team_users = crud.get_users_by_team_ids(db, team_ids)
                target_users.extend(team_users)
                log_alert_action(
                    action="audience_resolved_teams",
                    alert_id=alert.id,
                    team_ids=team_ids,
                    user_count=len(team_users)
                )
            
            # Get specific users by user IDs
            user_ids = audience.get("user_ids", [])
            for user_id in user_ids:
                user = crud.get_user(db, user_id)
                if user:
                    target_users.append(user)
            
            if user_ids:
                log_alert_action(
                    action="audience_resolved_users",
                    alert_id=alert.id,
                    user_ids=user_ids
                )
        
        # Deduplicate users (in case a user is in both team and user lists)
        unique_users = deduplicate_user_list(target_users)
        
        log_alert_action(
            action="audience_final_resolution",
            alert_id=alert.id,
            total_users=len(target_users),
            unique_users=len(unique_users)
        )
        
        return unique_users
    
    @staticmethod
    def get_active_alerts(db: Session) -> List[models.Alert]:
        """
        Get all currently active alerts.
        
        An alert is active if:
        - start_at <= now
        - (expire_at is null OR expire_at >= now)
        - archived == False
        
        Args:
            db: Database session
        
        Returns:
            List of active alerts
        """
        return crud.get_alerts(db, active_only=True)
    
    @staticmethod
    def get_active_alerts_with_reminders(db: Session) -> List[models.Alert]:
        """
        Get all active alerts that have reminders enabled.
        
        Args:
            db: Database session
        
        Returns:
            List of active alerts with reminders enabled
        """
        active_alerts = AlertService.get_active_alerts(db)
        return [alert for alert in active_alerts if alert.reminders_enabled]
    
    @staticmethod
    def is_user_eligible_for_reminder(
        db: Session, 
        user_id: int, 
        alert_id: int
    ) -> bool:
        """
        Check if a user is eligible to receive a reminder for an alert.
        
        A user is NOT eligible if they have snoozed the alert for today.
        
        Args:
            db: Database session
            user_id: User ID to check
            alert_id: Alert ID to check
        
        Returns:
            True if user should receive reminder, False if snoozed for today
        """
        preference = crud.get_user_alert_preference(db, user_id, alert_id)
        
        if not preference:
            return True  # No preference means they haven't snoozed
        
        return not preference.is_snoozed_today()
    
    @staticmethod
    def get_user_alerts(
        db: Session, 
        user_id: int, 
        active_only: bool = True
    ) -> List[dict]:
        """
        Get alerts for a specific user with their preference states.
        
        Args:
            db: Database session
            user_id: User ID
            active_only: If True, only return active alerts
        
        Returns:
            List of alert dictionaries with user state information
        """
        if active_only:
            alerts = AlertService.get_active_alerts(db)
        else:
            alerts = crud.get_alerts(db)
        
        user_alerts = []
        
        for alert in alerts:
            # Check if user should see this alert based on audience
            target_users = AlertService.resolve_audience_users(db, alert)
            user_ids = [u.id for u in target_users]
            
            if user_id not in user_ids:
                continue  # User is not in the audience for this alert
            
            # Get user preference for this alert
            preference = crud.get_user_alert_preference(db, user_id, alert.id)
            
            if not preference:
                # Create default preference if it doesn't exist
                preference = crud.get_or_create_user_alert_preference(
                    db, user_id, alert.id
                )
            
            user_alert = {
                "id": alert.id,
                "title": alert.title,
                "message": alert.message,
                "severity": alert.severity,
                "start_at": alert.start_at,
                "expire_at": alert.expire_at,
                "state": preference.state,
                "snoozed": preference.is_snoozed_today(),
                "last_read_at": preference.last_read_at
            }
            
            user_alerts.append(user_alert)
        
        return user_alerts
