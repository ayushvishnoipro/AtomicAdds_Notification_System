"""Delivery strategies for notifications using Strategy Pattern."""

from abc import ABC, abstractmethod
from typing import List
from sqlalchemy.orm import Session

from .. import crud, models
from ..utils import log_delivery_action


class DeliveryStrategy(ABC):
    """Abstract base class for notification delivery strategies."""
    
    @abstractmethod
    def deliver(
        self, 
        db: Session, 
        alert: models.Alert, 
        users: List[models.User]
    ) -> int:
        """
        Deliver notifications to users.
        
        Args:
            db: Database session
            alert: Alert to deliver
            users: List of users to deliver to
        
        Returns:
            Number of deliveries created
        """
        pass
    
    @abstractmethod
    def get_channel_name(self) -> str:
        """Get the name of this delivery channel."""
        pass


class InAppStrategy(DeliveryStrategy):
    """In-app notification delivery strategy."""
    
    def deliver(
        self, 
        db: Session, 
        alert: models.Alert, 
        users: List[models.User]
    ) -> int:
        """
        Deliver in-app notifications to users.
        
        Creates NotificationDelivery records and ensures UserAlertPreference
        records exist for tracking user state.
        
        Args:
            db: Database session
            alert: Alert to deliver
            users: List of users to deliver to
        
        Returns:
            Number of deliveries created
        """
        delivered_count = 0
        
        for user in users:
            try:
                # Create delivery record
                delivery = crud.create_notification_delivery(
                    db=db,
                    alert_id=alert.id,
                    user_id=user.id,
                    channel=self.get_channel_name()
                )
                
                # Ensure user alert preference exists
                crud.get_or_create_user_alert_preference(
                    db=db,
                    user_id=user.id,
                    alert_id=alert.id
                )
                
                delivered_count += 1
                log_delivery_action(
                    action="delivered",
                    delivery_id=delivery.id,
                    alert_id=alert.id,
                    user_id=user.id,
                    channel=self.get_channel_name()
                )
                
            except Exception as e:
                log_delivery_action(
                    action="delivery_failed",
                    alert_id=alert.id,
                    user_id=user.id,
                    channel=self.get_channel_name(),
                    error=str(e)
                )
        
        return delivered_count
    
    def get_channel_name(self) -> str:
        """Get the name of this delivery channel."""
        return "inapp"


class EmailStrategy(DeliveryStrategy):
    """
    Email notification delivery strategy.
    
    TODO: Implement email delivery functionality.
    This is a placeholder for future email integration.
    """
    
    def deliver(
        self, 
        db: Session, 
        alert: models.Alert, 
        users: List[models.User]
    ) -> int:
        """
        Deliver email notifications to users.
        
        TODO: Implement actual email sending logic.
        For now, this creates delivery records but doesn't send actual emails.
        
        Args:
            db: Database session
            alert: Alert to deliver
            users: List of users to deliver to
        
        Returns:
            Number of deliveries created
        """
        delivered_count = 0
        
        for user in users:
            # TODO: Send actual email here
            # For now, just create delivery record
            delivery = crud.create_notification_delivery(
                db=db,
                alert_id=alert.id,
                user_id=user.id,
                channel=self.get_channel_name()
            )
            
            delivered_count += 1
            log_delivery_action(
                action="email_delivery_stub",
                delivery_id=delivery.id,
                alert_id=alert.id,
                user_id=user.id,
                channel=self.get_channel_name()
            )
        
        return delivered_count
    
    def get_channel_name(self) -> str:
        """Get the name of this delivery channel."""
        return "email"


class SMSStrategy(DeliveryStrategy):
    """
    SMS notification delivery strategy.
    
    TODO: Implement SMS delivery functionality.
    This is a placeholder for future SMS integration.
    """
    
    def deliver(
        self, 
        db: Session, 
        alert: models.Alert, 
        users: List[models.User]
    ) -> int:
        """
        Deliver SMS notifications to users.
        
        TODO: Implement actual SMS sending logic.
        For now, this creates delivery records but doesn't send actual SMS.
        
        Args:
            db: Database session
            alert: Alert to deliver
            users: List of users to deliver to
        
        Returns:
            Number of deliveries created
        """
        delivered_count = 0
        
        for user in users:
            # TODO: Send actual SMS here
            # For now, just create delivery record
            delivery = crud.create_notification_delivery(
                db=db,
                alert_id=alert.id,
                user_id=user.id,
                channel=self.get_channel_name()
            )
            
            delivered_count += 1
            log_delivery_action(
                action="sms_delivery_stub",
                delivery_id=delivery.id,
                alert_id=alert.id,
                user_id=user.id,
                channel=self.get_channel_name()
            )
        
        return delivered_count
    
    def get_channel_name(self) -> str:
        """Get the name of this delivery channel."""
        return "sms"


def get_delivery_strategy(channel: str) -> DeliveryStrategy:
    """
    Factory function to get delivery strategy by channel name.
    
    Args:
        channel: Channel name (e.g., 'inapp', 'email', 'sms')
    
    Returns:
        Appropriate delivery strategy instance
    
    Raises:
        ValueError: If channel is not supported
    """
    strategies = {
        "inapp": InAppStrategy,
        "email": EmailStrategy,
        "sms": SMSStrategy
    }
    
    if channel not in strategies:
        raise ValueError(f"Unsupported delivery channel: {channel}")
    
    return strategies[channel]()
