"""Utility functions for the alerting platform."""

import json
import logging
from datetime import datetime, date
from typing import Dict, Any, List

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def parse_audience_json(audience_json: str) -> Dict[str, Any]:
    """Parse audience JSON string into a dictionary."""
    try:
        return json.loads(audience_json)
    except (json.JSONDecodeError, TypeError) as e:
        logger.error(f"Failed to parse audience JSON: {audience_json}, error: {e}")
        return {"target_org": False, "team_ids": [], "user_ids": []}


def format_audience_for_response(audience_json: str) -> Dict[str, Any]:
    """Format audience JSON for API response."""
    return parse_audience_json(audience_json)


def is_alert_active(start_at: datetime, expire_at: datetime = None, archived: bool = False) -> bool:
    """Check if an alert is currently active."""
    if archived:
        return False
    
    now = datetime.utcnow()
    
    # Check if alert has started
    if start_at > now:
        return False
    
    # Check if alert has expired
    if expire_at is not None and expire_at < now:
        return False
    
    return True


def is_date_today(check_date: date) -> bool:
    """Check if a date is today."""
    return check_date == date.today()


def log_alert_action(action: str, alert_id: int = None, user_id: int = None, **kwargs):
    """Log alert-related actions."""
    log_msg = f"Alert action: {action}"
    if alert_id:
        log_msg += f", alert_id: {alert_id}"
    if user_id:
        log_msg += f", user_id: {user_id}"
    
    for key, value in kwargs.items():
        log_msg += f", {key}: {value}"
    
    logger.info(log_msg)


def log_delivery_action(action: str, delivery_id: int = None, **kwargs):
    """Log delivery-related actions."""
    log_msg = f"Delivery action: {action}"
    if delivery_id:
        log_msg += f", delivery_id: {delivery_id}"
    
    for key, value in kwargs.items():
        log_msg += f", {key}: {value}"
    
    logger.info(log_msg)


def deduplicate_user_list(users: List[Any]) -> List[Any]:
    """Remove duplicate users from a list based on user ID."""
    seen_ids = set()
    unique_users = []
    
    for user in users:
        if user.id not in seen_ids:
            seen_ids.add(user.id)
            unique_users.append(user)
    
    return unique_users


def validate_audience_targeting(target_org: bool, team_ids: List[int], user_ids: List[int]) -> bool:
    """Validate audience targeting configuration."""
    if target_org:
        return True  # Org-wide targeting is always valid
    
    if not team_ids and not user_ids:
        return False  # Must target at least one team or user
    
    return True


def format_datetime_for_api(dt: datetime) -> str:
    """Format datetime for API responses."""
    if dt is None:
        return None
    return dt.isoformat() + "Z"


def format_date_for_api(d: date) -> str:
    """Format date for API responses."""
    if d is None:
        return None
    return d.isoformat()
