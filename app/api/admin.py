"""Admin API endpoints for managing alerts."""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .. import crud, models, schemas
from ..db import get_db
from ..services.reminder_manager import ReminderManager
from ..utils import format_audience_for_response, log_alert_action

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/alerts", response_model=schemas.Alert)
def create_alert(
    alert: schemas.AlertCreate,
    db: Session = Depends(get_db)
):
    """
    Create a new alert.
    
    Creates an alert with the specified audience targeting configuration.
    The audience configuration supports:
    - Organization-wide targeting (target_org=True)
    - Team-based targeting (team_ids list)
    - Individual user targeting (user_ids list)
    """
    try:
        db_alert = crud.create_alert(db=db, alert=alert)
        
        # Create response with parsed audience
        response_data = {
            "id": db_alert.id,
            "title": db_alert.title,
            "message": db_alert.message,
            "severity": db_alert.severity,
            "delivery_channels": db_alert.delivery_channels,
            "start_at": db_alert.start_at,
            "expire_at": db_alert.expire_at,
            "reminders_enabled": db_alert.reminders_enabled,
            "archived": db_alert.archived,
            "reminder_freq_minutes": db_alert.reminder_freq_minutes,
            "audience": format_audience_for_response(db_alert.audience_json),
            "created_at": db_alert.created_at,
            "updated_at": db_alert.updated_at
        }
        
        log_alert_action(
            action="alert_created",
            alert_id=db_alert.id,
            title=db_alert.title,
            severity=db_alert.severity.value
        )
        
        return response_data
        
    except Exception as e:
        log_alert_action(
            action="alert_creation_failed",
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Failed to create alert")


@router.put("/alerts/{alert_id}", response_model=schemas.Alert)
def update_alert(
    alert_id: int,
    alert_update: schemas.AlertUpdate,
    db: Session = Depends(get_db)
):
    """
    Update an existing alert.
    
    Supports partial updates of alert fields including:
    - Basic fields (title, message, severity, expiry, etc.)
    - Audience targeting configuration
    - Reminder settings
    """
    db_alert = crud.update_alert(db=db, alert_id=alert_id, alert_update=alert_update)
    
    if db_alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    # Create response with parsed audience
    response_data = {
        "id": db_alert.id,
        "title": db_alert.title,
        "message": db_alert.message,
        "severity": db_alert.severity,
        "delivery_channels": db_alert.delivery_channels,
        "start_at": db_alert.start_at,
        "expire_at": db_alert.expire_at,
        "reminders_enabled": db_alert.reminders_enabled,
        "archived": db_alert.archived,
        "reminder_freq_minutes": db_alert.reminder_freq_minutes,
        "audience": format_audience_for_response(db_alert.audience_json),
        "created_at": db_alert.created_at,
        "updated_at": db_alert.updated_at
    }
    
    log_alert_action(
        action="alert_updated",
        alert_id=alert_id
    )
    
    return response_data


@router.get("/alerts", response_model=List[schemas.Alert])
def list_alerts(
    severity: Optional[models.SeverityEnum] = Query(None),
    active_only: bool = Query(False),
    skip: int = Query(0),
    limit: int = Query(100),
    db: Session = Depends(get_db)
):
    """
    List alerts with optional filtering.
    
    Supports filtering by:
    - severity: Filter by alert severity level
    - active_only: Only return currently active alerts
    
    Returns alerts with decoded audience configuration.
    """
    alerts = crud.get_alerts(
        db=db, 
        severity=severity, 
        active_only=active_only,
        skip=skip,
        limit=limit
    )
    
    # Format response with parsed audience for each alert
    response = []
    for alert in alerts:
        alert_data = {
            "id": alert.id,
            "title": alert.title,
            "message": alert.message,
            "severity": alert.severity,
            "delivery_channels": alert.delivery_channels,
            "start_at": alert.start_at,
            "expire_at": alert.expire_at,
            "reminders_enabled": alert.reminders_enabled,
            "archived": alert.archived,
            "reminder_freq_minutes": alert.reminder_freq_minutes,
            "audience": format_audience_for_response(alert.audience_json),
            "created_at": alert.created_at,
            "updated_at": alert.updated_at
        }
        response.append(alert_data)
    
    return response


@router.get("/alerts/{alert_id}", response_model=schemas.Alert)
def get_alert(
    alert_id: int,
    db: Session = Depends(get_db)
):
    """Get a specific alert by ID."""
    db_alert = crud.get_alert(db=db, alert_id=alert_id)
    
    if db_alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    # Create response with parsed audience
    response_data = {
        "id": db_alert.id,
        "title": db_alert.title,
        "message": db_alert.message,
        "severity": db_alert.severity,
        "delivery_channels": db_alert.delivery_channels,
        "start_at": db_alert.start_at,
        "expire_at": db_alert.expire_at,
        "reminders_enabled": db_alert.reminders_enabled,
        "archived": db_alert.archived,
        "reminder_freq_minutes": db_alert.reminder_freq_minutes,
        "audience": format_audience_for_response(db_alert.audience_json),
        "created_at": db_alert.created_at,
        "updated_at": db_alert.updated_at
    }
    
    return response_data


@router.post("/trigger_reminders", response_model=schemas.ReminderTriggerResponse)
def trigger_reminders(db: Session = Depends(get_db)):
    """
    Manually trigger reminder delivery sweep.
    
    This endpoint runs the reminder manager's sweep operation,
    which processes all active alerts with reminders enabled,
    resolves their audiences, filters out snoozed users, and
    delivers reminders to eligible users.
    
    Returns statistics about the operation including the number
    of reminders delivered and alerts processed.
    """
    try:
        reminder_manager = ReminderManager()
        result = reminder_manager.run_once(db)
        
        return schemas.ReminderTriggerResponse(
            delivered_count=result["delivered_count"],
            alerts_processed=result["alerts_processed"]
        )
        
    except Exception as e:
        log_alert_action(
            action="manual_reminder_trigger_failed",
            error=str(e)
        )
        raise HTTPException(
            status_code=500, 
            detail="Failed to trigger reminders"
        )


@router.get("/alerts/{alert_id}/stats", response_model=schemas.AlertStats)
def get_alert_stats(
    alert_id: int,
    db: Session = Depends(get_db)
):
    """
    Get delivery and engagement statistics for a specific alert.
    
    Returns:
    - delivered_count: Total number of deliveries for this alert
    - read_count: Number of users who have marked the alert as read
    - snoozed_count: Number of users who have snoozed the alert
    """
    # Verify alert exists
    db_alert = crud.get_alert(db=db, alert_id=alert_id)
    if db_alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    stats = crud.get_alert_stats(db=db, alert_id=alert_id)
    
    return schemas.AlertStats(**stats)
