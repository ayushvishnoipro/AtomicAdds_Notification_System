"""Reminder manager for handling reminder sweep logic."""

from typing import Dict, List
from sqlalchemy.orm import Session

from .. import models
from .alert_service import AlertService
from .notification_service import NotificationService
from ..utils import log_alert_action


class ReminderManager:
    """
    Manager for handling reminder sweep operations.
    
    This class encapsulates the logic for running reminder sweeps,
    which involves finding active alerts with reminders enabled,
    resolving their audiences, filtering out snoozed users, and
    delivering reminders.
    """
    
    def __init__(self):
        """Initialize the reminder manager."""
        pass
    
    def run_once(self, db: Session) -> Dict[str, int]:
        """
        Run a single reminder sweep operation.
        
        This method:
        1. Finds all active alerts with reminders enabled
        2. For each alert, resolves the target audience
        3. Filters out users who have snoozed the alert for today
        4. Delivers reminders to eligible users
        5. Returns statistics about the operation
        
        Args:
            db: Database session
        
        Returns:
            Dictionary containing:
            - delivered_count: Total number of reminders delivered
            - alerts_processed: Number of alerts that were processed
        """
        log_alert_action(action="reminder_sweep_started")
        
        # Get all active alerts with reminders enabled
        alerts_with_reminders = AlertService.get_active_alerts_with_reminders(db)
        
        total_delivered = 0
        alerts_processed = 0
        
        for alert in alerts_with_reminders:
            try:
                delivered_for_alert = self._process_alert_reminders(db, alert)
                total_delivered += delivered_for_alert
                alerts_processed += 1
                
                log_alert_action(
                    action="alert_reminders_processed",
                    alert_id=alert.id,
                    delivered_count=delivered_for_alert
                )
                
            except Exception as e:
                log_alert_action(
                    action="alert_reminder_processing_error",
                    alert_id=alert.id,
                    error=str(e)
                )
        
        result = {
            "delivered_count": total_delivered,
            "alerts_processed": alerts_processed
        }
        
        log_alert_action(
            action="reminder_sweep_completed",
            **result
        )
        
        return result
    
    def _process_alert_reminders(self, db: Session, alert: models.Alert) -> int:
        """
        Process reminders for a single alert.
        
        Args:
            db: Database session
            alert: Alert to process reminders for
        
        Returns:
            Number of reminders delivered for this alert
        """
        # Resolve all users in the alert's audience
        target_users = AlertService.resolve_audience_users(db, alert)
        
        if not target_users:
            log_alert_action(
                action="no_target_users_for_alert",
                alert_id=alert.id
            )
            return 0
        
        # Filter out users who have snoozed this alert for today
        eligible_users = []
        
        for user in target_users:
            if AlertService.is_user_eligible_for_reminder(db, user.id, alert.id):
                eligible_users.append(user)
        
        log_alert_action(
            action="users_filtered_for_reminders",
            alert_id=alert.id,
            target_users=len(target_users),
            eligible_users=len(eligible_users),
            snoozed_users=len(target_users) - len(eligible_users)
        )
        
        # Deliver reminders to eligible users
        if eligible_users:
            delivered_count = NotificationService.deliver_reminder(
                db=db,
                alert=alert,
                eligible_users=eligible_users
            )
            return delivered_count
        
        return 0
    
    def get_reminder_eligible_users(
        self, 
        db: Session, 
        alert: models.Alert
    ) -> List[models.User]:
        """
        Get the list of users eligible for reminders for a specific alert.
        
        This method is useful for testing and debugging reminder logic.
        
        Args:
            db: Database session
            alert: Alert to check eligibility for
        
        Returns:
            List of users eligible for reminders
        """
        target_users = AlertService.resolve_audience_users(db, alert)
        eligible_users = []
        
        for user in target_users:
            if AlertService.is_user_eligible_for_reminder(db, user.id, alert.id):
                eligible_users.append(user)
        
        return eligible_users
    
    def get_snoozed_users_for_alert(
        self, 
        db: Session, 
        alert: models.Alert
    ) -> List[models.User]:
        """
        Get the list of users who have snoozed a specific alert for today.
        
        This method is useful for analytics and debugging.
        
        Args:
            db: Database session
            alert: Alert to check snooze status for
        
        Returns:
            List of users who have snoozed the alert for today
        """
        target_users = AlertService.resolve_audience_users(db, alert)
        snoozed_users = []
        
        for user in target_users:
            if not AlertService.is_user_eligible_for_reminder(db, user.id, alert.id):
                snoozed_users.append(user)
        
        return snoozed_users
