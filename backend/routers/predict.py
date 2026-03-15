import os
import joblib
import pandas as pd
import numpy as np
import shap
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import SessionLocal
from db_models import Customer

# 1. Dynamically locate the backend root directory
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_PATH = os.path.join(BASE_DIR,"models", "churn_model.pkl")

# 2. Load the model safely on startup
try:
    model = joblib.load(MODEL_PATH)
except FileNotFoundError:
    print(f"CRITICAL ERROR: Model not found at {MODEL_PATH}")
    model = None

# 3. Initialize the router
router = APIRouter(
    prefix="/api/predict",
    tags=["ML Prediction"]
)

# Dependency to get the DB session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# 4. The Batch Prediction Endpoint
@router.post("/batch")
def run_batch_predictions(db: Session = Depends(get_db)):
    if model is None:
        raise HTTPException(status_code=500, detail="Model file not found. Run train_model.py first.")
    
    # Fetch customers waiting for analysis
    customers = db.query(Customer).filter_by(shap_reason="Awaiting XAI analysis").all()
    
    if not customers:
        return {"message": "No new customers to analyze."}

    # 1. Extract raw data
    data = [{
        "age": c.age, 
        "tenure_months": c.tenure_months, 
        "monthly_charges": c.monthly_charges,
        "data_usage_gb": c.data_usage_gb,
        "dropped_calls": c.dropped_calls,
        "network_outages_hrs": c.network_outages_hrs,
        "plan_type_prepaid": 1 if c.plan_type == "prepaid" else 0,
        "plan_type_postpaid": 1 if c.plan_type == "postpaid" else 0 
    } for c in customers]
    
    df = pd.DataFrame(data)

    # 2. Align features dynamically
    expected_features = model.feature_names_in_
    for col in expected_features:
        if col not in df.columns:
            df[col] = 0
    df = df[expected_features]

    # Generate Probabilities
    probabilities = model.predict_proba(df)[:, 1]

    # 3. Extract SHAP Values (The Math)
    explainer = shap.TreeExplainer(model)
    shap_vals = explainer.shap_values(df)
    
    # THE FIX: Bulletproof SHAP array reshaping
    if isinstance(shap_vals, list):
        shap_values_churn = shap_vals[1] # Older SHAP: grabs the positive class list
    elif len(np.array(shap_vals).shape) == 3:
        shap_values_churn = shap_vals[:, :, 1] # Newer SHAP: slices the 3D array for the positive class
    else:
        shap_values_churn = shap_vals

    # Map the Math back to the Database
    feature_names = df.columns
    for i, customer in enumerate(customers):
        customer.churn_risk_score = float(probabilities[i])
        
        # Determine Segment
        if customer.churn_risk_score > 0.7:
            customer.uplift_segment = "High Risk / Persuadable"
        else:
            customer.uplift_segment = "Sure Thing"

        # 4. Extract the exact #1 reason safely
        customer_shap = shap_values_churn[i] # Now strictly a 1D array of exactly len(features)
        top_feature_idx = np.argmax(np.abs(customer_shap))
        top_feature = feature_names[top_feature_idx]
        top_value = float(customer_shap[top_feature_idx])
        
        direction = "drives risk up" if top_value > 0 else "keeps risk down"
        customer.shap_reason = f"{top_feature} {direction} (Impact: {abs(top_value):.2f})"

    # Save to database
    db.commit()
    return {"message": f"Successfully mathematically analyzed {len(customers)} customers."}