from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base


# =============================================================================
# 1. Customer Hub  (Profile + Usage Metrics)
# =============================================================================
class Customer(Base):
    __tablename__ = "customers"

    id                  = Column(Integer, primary_key=True, index=True)
    customer_id         = Column(String,  unique=True, index=True)

    # Dynamic Features (Any dataset features stored as JSON)
    features_json       = Column(String, nullable=True)

    # Common fields that might be useful for filtering/sorting even if dynamic
    tenure_months       = Column(Integer, nullable=True)
    monthly_charges     = Column(Float, nullable=True)

    # AI Results — populated by ML + XAI scripts
    churn_risk_score    = Column(Float,  nullable=True)   # e.g. 0.9845
    uplift_segment      = Column(String, nullable=True)   # "Persuadable" | "Sure Thing" | "Lost Cause"
    shap_reason         = Column(String, nullable=True)   # e.g. "40% due to dropped calls"

    # Relationship to support tickets
    tickets = relationship("SupportTicket", back_populates="customer")


# =============================================================================
# 2. Support Logs  (NLP Goldmine)
# =============================================================================
class SupportTicket(Base):
    __tablename__ = "support_tickets"

    id            = Column(Integer, primary_key=True, index=True)
    ticket_id     = Column(String,  unique=True, index=True)

    # Foreign key → Customer
    customer_id   = Column(Integer, ForeignKey("customers.id"))

    # Raw text
    complaint_text = Column(String)

    # NLP Results — populated by HuggingFace pipeline
    nlp_sentiment   = Column(String, nullable=True)   # "Positive" | "Negative" | "Neutral"
    nlp_category    = Column(String, nullable=True)   # "Billing" | "Network" | etc.
    sentiment       = Column(String, nullable=True)   # "POSITIVE" | "NEGATIVE"  (HF raw label)
    confidence_score = Column(Float, nullable=True)   # e.g. 0.97

    customer = relationship("Customer", back_populates="tickets")


# =============================================================================
# 3. Prediction Jobs  (Audit log for every /start_batch request)
# =============================================================================
class PredictionJob(Base):
    __tablename__ = "prediction_jobs"

    task_id       = Column(String,  primary_key=True, index=True)
    dataset_name  = Column(String,  index=True)
    model_job_id  = Column(String)
    status        = Column(String)             # "Processing" | "Completed" | "Failed"
    rows_scored   = Column(Integer, nullable=True)
    error_message = Column(String,  nullable=True)
    created_at    = Column(DateTime(timezone=True), server_default=func.now())


# =============================================================================
# 4. Model Registry  (Mirrors the model_registry table for SQLAlchemy queries)
# =============================================================================
# models.py

class ModelRegistry(Base):
    __tablename__ = "model_registry"

    model_id     = Column(String,  primary_key=True, index=True)
    tenant_id    = Column(String,  index=True)
    dataset_name = Column(String)
    description  = Column(String) 
    version      = Column(Integer)
    f1           = Column(Float)
    recall       = Column(Float)
    is_active    = Column(Integer, default=0)
    is_deleted   = Column(Integer, default=0)
    
    #  COMMENT OUT OR DELETE THESE TWO LINES 
    # job_id       = Column(String) 
    # created_at   = Column(DateTime(timezone=True), server_default=func.now())