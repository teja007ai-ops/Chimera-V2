from fastapi import APIRouter, UploadFile, File, Depends, HTTPException
from sqlalchemy.orm import Session
import pandas as pd
import io
from database import SessionLocal
import models as db_models
import json

# 1. Initialize the Router
router = APIRouter(
    prefix="/api/ingest",
    tags=["Data Ingestion"]
)

# 2. Database Connection
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# 3. Dynamic Column Contract
# We no longer hardcode columns. We look for a unique identifier and store everything else.
ID_COLUMNS = ["customerid", "customer_id", "id", "entity_id"]

# 4. File size guard (10 MB ceiling)
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024


# 5. The Upload Endpoint
@router.post("/upload")
async def upload_csv(file: UploadFile = File(...), db: Session = Depends(get_db)):

    # --- Guardrail: filetype ---
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="Only CSV files are allowed.")

    # --- Guardrail: filesize ---
    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum allowed size is {MAX_FILE_SIZE_BYTES // (1024*1024)} MB."
        )

    # --- Parse CSV ---
    try:
        df = pd.read_csv(io.BytesIO(contents))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not parse CSV: {str(e)}")

    # Normalise column names: lowercase + strip whitespace
    # Handles "CustomerID", "customer_id", " Tenure " etc. from messy exports
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]

    # --- Guardrail: identifier check ---
    id_col = next((col for col in ID_COLUMNS if col in df.columns), None)
    if not id_col:
        raise HTTPException(
            status_code=400,
            detail=f"Could not find a unique identifier column. Please include one of: {ID_COLUMNS}"
        )

    # --- Ingest ---
    try:
        # Fetch all customerids already in the DB in one query (not N queries)
        existing_ids = {
            row[0] for row in db.query(db_models.Customer.customer_id).all()
        }

        new_records = []
        for _, row in df.iterrows():
            cid = str(row[id_col]).strip()
            if cid in existing_ids:
                continue 

            # Extract features (everything except the ID)
            features = row.drop(labels=[id_col]).to_dict()
            
            # Map common fields for easier querying if they exist
            tenure = features.get("tenure") or features.get("tenure_months") or 0
            monthly = features.get("monthlycharges") or features.get("monthly_charges") or 0.0

            new_records.append({
                "customer_id":      cid,
                "features_json":    json.dumps(features),
                "tenure_months":    int(tenure) if str(tenure).isdigit() else 0,
                "monthly_charges":  float(monthly) if isinstance(monthly, (int, float)) else 0.0,
                "churn_risk_score": None, # Awaiting analysis
            })

        # FIX: Single bulk insert instead of N individual db.add() calls
        if new_records:
            db.bulk_insert_mappings(db_models.Customer, new_records)
            db.commit()

        return {
            "status": "success",
            "records_added": len(new_records),
            "records_skipped": len(df) - len(new_records),
            "message": f"Ingestion complete. {len(new_records)} new customers added to Chimera V2."
        }

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Database error during ingestion: {str(e)}")