"""Pydantic schemas for request/response validation."""

from datetime import datetime, date
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from .models import SeverityEnum, UserAlertStateEnum


# Base schemas
class TeamBase(BaseModel):
    name: str


class TeamCreate(TeamBase):
    pass


class Team(TeamBase):
    id: int
    
    class Config:
        from_attributes = True


class UserBase(BaseModel):
    name: str
    team_id: Optional[int] = None


class UserCreate(UserBase):
    pass


class User(UserBase):
    id: int
    team: Optional[Team] = None
    
    class Config:
        from_attributes = True


# Alert schemas
class AlertAudience(BaseModel):
    """Audience targeting configuration."""
    target_org: bool = False
    team_ids: List[int] = Field(default_factory=list)
    user_ids: List[int] = Field(default_factory=list)


class AlertCreate(BaseModel):
    """Schema for creating alerts."""
    title: str = Field(..., max_length=200)
    message: str
    severity: SeverityEnum = SeverityEnum.info
    start_at: datetime
    expire_at: Optional[datetime] = None
    reminders_enabled: bool = True
    reminder_freq_minutes: int = 120
    target_org: bool = False
    team_ids: List[int] = Field(default_factory=list)
    user_ids: List[int] = Field(default_factory=list)


class AlertUpdate(BaseModel):
    """Schema for updating alerts."""
    title: Optional[str] = Field(None, max_length=200)
    message: Optional[str] = None
    severity: Optional[SeverityEnum] = None
    expire_at: Optional[datetime] = None
    reminders_enabled: Optional[bool] = None
    archived: Optional[bool] = None
    target_org: Optional[bool] = None
    team_ids: Optional[List[int]] = None
    user_ids: Optional[List[int]] = None


class Alert(BaseModel):
    """Alert response schema."""
    id: int
    title: str
    message: str
    severity: SeverityEnum
    delivery_channels: str
    start_at: datetime
    expire_at: Optional[datetime]
    reminders_enabled: bool
    archived: bool
    reminder_freq_minutes: int
    audience: Optional[AlertAudience] = None
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


# User alert schemas
class UserAlert(BaseModel):
    """Alert as seen by a user."""
    id: int
    title: str
    message: str
    severity: SeverityEnum
    start_at: datetime
    expire_at: Optional[datetime]
    state: UserAlertStateEnum
    snoozed: bool
    last_read_at: Optional[datetime]
    
    class Config:
        from_attributes = True


# Response schemas
class AlertStats(BaseModel):
    """Statistics for a specific alert."""
    alert_id: int
    delivered_count: int
    read_count: int
    snoozed_count: int


class ReminderTriggerResponse(BaseModel):
    """Response from manual reminder trigger."""
    delivered_count: int
    alerts_processed: int


class SnoozeResponse(BaseModel):
    """Response from snooze action."""
    status: str = "snoozed"
    date: str


class ActionResponse(BaseModel):
    """Generic action response."""
    status: str
    message: str


class AnalyticsSummary(BaseModel):
    """Analytics summary response."""
    total_alerts: int
    delivered: int
    read: int
    snoozed_today_counts: Dict[str, int]
    severity_breakdown: Dict[str, int]


# Notification delivery schemas
class NotificationDelivery(BaseModel):
    """Notification delivery record."""
    id: int
    alert_id: int
    user_id: int
    delivered_at: datetime
    channel: str
    delivered: bool
    read: bool
    
    class Config:
        from_attributes = True
