"""SQLAlchemy models for the alerting platform."""

import enum
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Boolean, 
    ForeignKey, Enum, Date
)
from sqlalchemy.orm import relationship
from .db import Base


class SeverityEnum(enum.Enum):
    """Alert severity levels."""
    info = "info"
    warning = "warning"
    critical = "critical"


class UserAlertStateEnum(enum.Enum):
    """User alert preference states."""
    unread = "unread"
    read = "read"
    snoozed = "snoozed"


class Team(Base):
    """Team model for organizing users."""
    __tablename__ = "teams"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    
    # Relationships
    users = relationship("User", back_populates="team")


class User(Base):
    """User model."""
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    team_id = Column(Integer, ForeignKey("teams.id"), nullable=True)
    
    # Relationships
    team = relationship("Team", back_populates="users")
    deliveries = relationship("NotificationDelivery", back_populates="user")
    alert_preferences = relationship("UserAlertPreference", back_populates="user")


class Alert(Base):
    """Alert model."""
    __tablename__ = "alerts"
    
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    severity = Column(Enum(SeverityEnum), nullable=False, default=SeverityEnum.info)
    delivery_channels = Column(String(200), nullable=False, default="inapp")
    start_at = Column(DateTime, nullable=False)
    expire_at = Column(DateTime, nullable=True)
    reminders_enabled = Column(Boolean, default=True, nullable=False)
    archived = Column(Boolean, default=False, nullable=False)
    reminder_freq_minutes = Column(Integer, default=120, nullable=False)
    audience_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    deliveries = relationship("NotificationDelivery", back_populates="alert")
    user_preferences = relationship("UserAlertPreference", back_populates="alert")


class NotificationDelivery(Base):
    """Notification delivery tracking."""
    __tablename__ = "notification_deliveries"
    
    id = Column(Integer, primary_key=True, index=True)
    alert_id = Column(Integer, ForeignKey("alerts.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    delivered_at = Column(DateTime, default=datetime.utcnow)
    channel = Column(String(50), nullable=False)
    delivered = Column(Boolean, default=True, nullable=False)
    read = Column(Boolean, default=False, nullable=False)
    
    # Relationships
    alert = relationship("Alert", back_populates="deliveries")
    user = relationship("User", back_populates="deliveries")


class UserAlertPreference(Base):
    """User preferences and state for specific alerts."""
    __tablename__ = "user_alert_preferences"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    alert_id = Column(Integer, ForeignKey("alerts.id"), nullable=False)
    state = Column(Enum(UserAlertStateEnum), default=UserAlertStateEnum.unread, nullable=False)
    last_read_at = Column(DateTime, nullable=True)
    snoozed_date = Column(Date, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="alert_preferences")
    alert = relationship("Alert", back_populates="user_preferences")
    
    def snooze(self) -> None:
        """Snooze this alert for today."""
        from datetime import date
        self.state = UserAlertStateEnum.snoozed
        self.snoozed_date = date.today()
        self.updated_at = datetime.utcnow()
    
    def mark_read(self) -> None:
        """Mark this alert as read."""
        self.state = UserAlertStateEnum.read
        self.last_read_at = datetime.utcnow()
        self.updated_at = datetime.utcnow()
    
    def mark_unread(self) -> None:
        """Mark this alert as unread."""
        self.state = UserAlertStateEnum.unread
        self.updated_at = datetime.utcnow()
    
    def is_snoozed_today(self) -> bool:
        """Check if this alert is snoozed for today."""
        from datetime import date
        return (
            self.snoozed_date is not None and 
            self.snoozed_date == date.today()
        )
