"""Notification service for handling notification delivery."""

from typing import List, Dict
from sqlalchemy.orm import Session

from .. import models
from .strategies import get_delivery_strategy
from .alert_service import AlertService
from ..utils import log_delivery_action


class NotificationService:
    """Service for managing notification delivery."""
    
    @staticmethod
    def deliver_alert(
        db: Session, 
        alert: models.Alert, 
        users: List[models.User] = None
    ) -> Dict[str, int]:
        """
        Deliver an alert to users using configured delivery strategies.
        
        Args:
            db: Database session
            alert: Alert to deliver
            users: Optional list of users. If None, resolves from alert audience.
        
        Returns:
            Dictionary with delivery statistics per channel
        """
        if users is None:
            users = AlertService.resolve_audience_users(db, alert)
        
        # Parse delivery channels from alert configuration
        channels = [channel.strip() for channel in alert.delivery_channels.split(',')]
        
        delivery_stats = {}
        total_delivered = 0
        
        for channel in channels:
            try:
                strategy = get_delivery_strategy(channel)
                delivered_count = strategy.deliver(db, alert, users)
                delivery_stats[channel] = delivered_count
                total_delivered += delivered_count
                
                log_delivery_action(
                    action="channel_delivery_complete",
                    alert_id=alert.id,
                    channel=channel,
                    delivered_count=delivered_count,
                    user_count=len(users)
                )
                
            except ValueError as e:
                log_delivery_action(
                    action="unsupported_channel",
                    alert_id=alert.id,
                    channel=channel,
                    error=str(e)
                )
                delivery_stats[channel] = 0
            except Exception as e:
                log_delivery_action(
                    action="delivery_error",
                    alert_id=alert.id,
                    channel=channel,
                    error=str(e)
                )
                delivery_stats[channel] = 0
        
        log_delivery_action(
            action="alert_delivery_complete",
            alert_id=alert.id,
            total_delivered=total_delivered,
            channels=channels,
            stats=delivery_stats
        )
        
        return delivery_stats
    
    @staticmethod
    def deliver_reminder(
        db: Session,
        alert: models.Alert,
        eligible_users: List[models.User]
    ) -> int:
        """
        Deliver reminder notifications for an alert.
        
        This method is specifically for reminder deliveries and
        ensures only eligible users (not snoozed) receive the reminder.
        
        Args:
            db: Database session
            alert: Alert to send reminders for
            eligible_users: List of users eligible for reminders
        
        Returns:
            Total number of reminders delivered
        """
        if not eligible_users:
            log_delivery_action(
                action="no_eligible_users_for_reminder",
                alert_id=alert.id
            )
            return 0
        
        delivery_stats = NotificationService.deliver_alert(
            db=db,
            alert=alert,
            users=eligible_users
        )
        
        total_delivered = sum(delivery_stats.values())
        
        log_delivery_action(
            action="reminder_delivery_complete",
            alert_id=alert.id,
            eligible_users=len(eligible_users),
            total_delivered=total_delivered
        )
        
        return total_delivered
