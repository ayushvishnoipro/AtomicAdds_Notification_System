"""User API endpoints for managing user alert interactions."""

from typing import List
from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import crud, models, schemas
from ..db import get_db
from ..services.alert_service import AlertService
from ..utils import log_alert_action

router = APIRouter(prefix="/user", tags=["user"])


@router.get("/{user_id}/alerts", response_model=List[schemas.UserAlert])
def get_user_alerts(
    user_id: int,
    db: Session = Depends(get_db)
):
    """
    Get all active alerts for a specific user.
    
    Returns alerts that are targeted to the user based on:
    - Organization-wide alerts (if target_org is True)
    - Team-based alerts (if user is in targeted teams)
    - Individual user alerts (if user is specifically targeted)
    
    Each alert includes the user's current state (read/unread/snoozed)
    and snooze status for today.
    """
    # Verify user exists
    user = crud.get_user(db=db, user_id=user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    try:
        user_alerts = AlertService.get_user_alerts(db=db, user_id=user_id, active_only=True)
        
        # Convert to Pydantic models
        response = []
        for alert_dict in user_alerts:
            user_alert = schemas.UserAlert(**alert_dict)
            response.append(user_alert)
        
        return response
        
    except Exception as e:
        log_alert_action(
            action="get_user_alerts_failed",
            user_id=user_id,
            error=str(e)
        )
        raise HTTPException(
            status_code=500, 
            detail="Failed to retrieve user alerts"
        )


@router.post("/{user_id}/alerts/{alert_id}/snooze", response_model=schemas.SnoozeResponse)
def snooze_alert(
    user_id: int,
    alert_id: int,
    db: Session = Depends(get_db)
):
    """
    Snooze an alert for the current day.
    
    When a user snoozes an alert:
    - The alert state is set to 'snoozed'
    - The snooze date is set to today
    - The user will not receive reminders for this alert today
    - The snooze will automatically expire tomorrow
    """
    # Verify user exists
    user = crud.get_user(db=db, user_id=user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Verify alert exists
    alert = crud.get_alert(db=db, alert_id=alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    # Verify user is in alert audience
    target_users = AlertService.resolve_audience_users(db, alert)
    if user_id not in [u.id for u in target_users]:
        raise HTTPException(
            status_code=403, 
            detail="User is not in the audience for this alert"
        )
    
    try:
        # Get or create user preference
        preference = crud.get_or_create_user_alert_preference(
            db=db, 
            user_id=user_id, 
            alert_id=alert_id
        )
        
        # Snooze the alert
        preference.snooze()
        db.commit()
        
        today_str = date.today().isoformat()
        
        log_alert_action(
            action="alert_snoozed",
            alert_id=alert_id,
            user_id=user_id,
            date=today_str
        )
        
        return schemas.SnoozeResponse(
            status="snoozed",
            date=today_str
        )
        
    except Exception as e:
        db.rollback()
        log_alert_action(
            action="alert_snooze_failed",
            alert_id=alert_id,
            user_id=user_id,
            error=str(e)
        )
        raise HTTPException(
            status_code=500, 
            detail="Failed to snooze alert"
        )


@router.post("/{user_id}/alerts/{alert_id}/mark_read", response_model=schemas.ActionResponse)
def mark_alert_read(
    user_id: int,
    alert_id: int,
    db: Session = Depends(get_db)
):
    """
    Mark an alert as read for a user.
    
    Sets the alert state to 'read' and records the timestamp
    when the alert was read.
    """
    # Verify user exists
    user = crud.get_user(db=db, user_id=user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Verify alert exists
    alert = crud.get_alert(db=db, alert_id=alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    # Verify user is in alert audience
    target_users = AlertService.resolve_audience_users(db, alert)
    if user_id not in [u.id for u in target_users]:
        raise HTTPException(
            status_code=403, 
            detail="User is not in the audience for this alert"
        )
    
    try:
        # Get or create user preference
        preference = crud.get_or_create_user_alert_preference(
            db=db, 
            user_id=user_id, 
            alert_id=alert_id
        )
        
        # Mark as read
        preference.mark_read()
        db.commit()
        
        log_alert_action(
            action="alert_marked_read",
            alert_id=alert_id,
            user_id=user_id
        )
        
        return schemas.ActionResponse(
            status="success",
            message="Alert marked as read"
        )
        
    except Exception as e:
        db.rollback()
        log_alert_action(
            action="mark_read_failed",
            alert_id=alert_id,
            user_id=user_id,
            error=str(e)
        )
        raise HTTPException(
            status_code=500, 
            detail="Failed to mark alert as read"
        )


@router.post("/{user_id}/alerts/{alert_id}/mark_unread", response_model=schemas.ActionResponse)
def mark_alert_unread(
    user_id: int,
    alert_id: int,
    db: Session = Depends(get_db)
):
    """
    Mark an alert as unread for a user.
    
    Sets the alert state back to 'unread'.
    """
    # Verify user exists
    user = crud.get_user(db=db, user_id=user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Verify alert exists
    alert = crud.get_alert(db=db, alert_id=alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    # Verify user is in alert audience
    target_users = AlertService.resolve_audience_users(db, alert)
    if user_id not in [u.id for u in target_users]:
        raise HTTPException(
            status_code=403, 
            detail="User is not in the audience for this alert"
        )
    
    try:
        # Get or create user preference
        preference = crud.get_or_create_user_alert_preference(
            db=db, 
            user_id=user_id, 
            alert_id=alert_id
        )
        
        # Mark as unread
        preference.mark_unread()
        db.commit()
        
        log_alert_action(
            action="alert_marked_unread",
            alert_id=alert_id,
            user_id=user_id
        )
        
        return schemas.ActionResponse(
            status="success",
            message="Alert marked as unread"
        )
        
    except Exception as e:
        db.rollback()
        log_alert_action(
            action="mark_unread_failed",
            alert_id=alert_id,
            user_id=user_id,
            error=str(e)
        )
        raise HTTPException(
            status_code=500, 
            detail="Failed to mark alert as unread"
        )
