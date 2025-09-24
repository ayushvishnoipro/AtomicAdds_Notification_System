"""Main FastAPI application for the Alerting & Notification Platform."""

import logging
from datetime import datetime
from fastapi import FastAPI, Depends
from sqlalchemy.orm import Session

from . import models, crud, schemas
from .db import engine, get_db, create_all_tables
from .api import admin, user

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

# Create database tables
create_all_tables()

# Initialize FastAPI app
app = FastAPI(
    title="Alerting & Notification Platform",
    description="A production-ready alerting platform with audience targeting, in-app delivery, and reminder management.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Include API routers
app.include_router(admin.router)
app.include_router(user.router)


@app.get("/")
def read_root():
    """Root endpoint with basic platform information."""
    return {
        "message": "Alerting & Notification Platform MVP",
        "version": "1.0.0",
        "docs": "/docs",
        "admin_endpoints": "/admin",
        "user_endpoints": "/user",
        "analytics": "/analytics"
    }


@app.get("/health")
def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/analytics/summary", response_model=schemas.AnalyticsSummary)
def get_analytics_summary(db: Session = Depends(get_db)):
    """
    Get analytics summary with platform-wide statistics.
    
    Returns:
    - total_alerts: Total number of alerts in the system
    - delivered: Total number of notification deliveries
    - read: Total number of alerts marked as read
    - snoozed_today_counts: Number of alerts snoozed today per user
    - severity_breakdown: Count of alerts by severity level
    """
    try:
        summary_data = crud.get_analytics_summary(db)
        return schemas.AnalyticsSummary(**summary_data)
    except Exception as e:
        logger.error(f"Failed to get analytics summary: {e}")
        raise


def seed_database():
    """Seed the database with initial test data."""
    from .db import SessionLocal
    
    db = SessionLocal()
    
    try:
        # Check if data already exists
        existing_teams = crud.get_teams(db)
        if existing_teams:
            logger.info("Database already seeded, skipping seed operation")
            return
        
        logger.info("Seeding database with initial data...")
        
        # Create teams
        engineering_team = crud.create_team(db, schemas.TeamCreate(name="Engineering"))
        marketing_team = crud.create_team(db, schemas.TeamCreate(name="Marketing"))
        
        # Create users
        alice = crud.create_user(db, schemas.UserCreate(name="Alice", team_id=engineering_team.id))
        bob = crud.create_user(db, schemas.UserCreate(name="Bob", team_id=engineering_team.id))
        carol = crud.create_user(db, schemas.UserCreate(name="Carol", team_id=marketing_team.id))
        
        logger.info(f"Created teams: {engineering_team.name} (id={engineering_team.id}), {marketing_team.name} (id={marketing_team.id})")
        logger.info(f"Created users: {alice.name} (id={alice.id}), {bob.name} (id={bob.id}), {carol.name} (id={carol.id})")
        
        # Create a sample alert for demonstration
        sample_alert = crud.create_alert(db, schemas.AlertCreate(
            title="Welcome to Alerting Platform",
            message="This is a sample alert to demonstrate the platform functionality. You can manage your alerts through the user endpoints.",
            severity=models.SeverityEnum.info,
            start_at=datetime.utcnow(),
            expire_at=None,  # Never expires
            reminders_enabled=True,
            reminder_freq_minutes=120,
            target_org=True,  # Target all users
            team_ids=[],
            user_ids=[]
        ))
        
        logger.info(f"Created sample alert: {sample_alert.title} (id={sample_alert.id})")
        logger.info("Database seeding completed successfully")
        
    except Exception as e:
        logger.error(f"Failed to seed database: {e}")
        db.rollback()
    finally:
        db.close()


# Seed database on startup
@app.on_event("startup")
async def startup_event():
    """Application startup event handler."""
    logger.info("Starting Alerting & Notification Platform...")
    seed_database()
    logger.info("Platform started successfully")


@app.on_event("shutdown")
async def shutdown_event():
    """Application shutdown event handler."""
    logger.info("Shutting down Alerting & Notification Platform...")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
