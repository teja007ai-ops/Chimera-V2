from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from database import SessionLocal
import db_models
import schemas

# 1. Initialize the Router
router = APIRouter(
    prefix="/api/customers",
    tags=["Customers"]
)

# 2. Database Dependency
# This safely opens a connection to the SQLite database and closes it when the request is done.
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# 3. The specific endpoint the frontend will call
@router.get("/risk", response_model=list[schemas.CustomerResponse])
def get_at_risk_customers(db: Session = Depends(get_db)):
    # For now, let's just fetch all customers from the database.
    # Later, we can add a filter here like: .filter(churn_risk_score > 0.70)
    customers = db.query(db_models.Customer).all()
    return customers