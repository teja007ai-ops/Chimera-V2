from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from typing import Optional, Any
from datetime import datetime

# ==========================================
# CUSTOMER SCHEMAS
# ==========================================

class CustomerDataRow(BaseModel):
    """
    Dynamic Data Contract for Chimera V2.
    Handles any dataset schema by dynamically identifying the ID column 
    and storing everything else.
    """
    customer_id: str = "Unknown"

    @model_validator(mode='before')
    @classmethod
    def resolve_common_fields(cls, data: Any) -> Any:
        if isinstance(data, dict):
            # 1. Nuclear Key Normalization: convert "Senior Citizen" -> "senior_citizen"
            # This ensures CSVs from different sources match the model's snake_case expectation.
            new_data = {}
            for k, v in data.items():
                # Normalize key: lowercase, replace spaces/dashes with underscores, strip non-alphanumeric
                clean_key = k.lower().replace(" ", "_").replace("-", "_")
                new_data[clean_key] = v
            
            data = new_data

            # 2. Resolve ID column (looking at normalized keys now)
            for alias in ['customerid', 'customer_id', 'id', 'entity_id', 'uid']:
                if alias in data and 'customer_id' not in data:
                    data['customer_id'] = str(data[alias])
                    break
            
            # 3. Defaults for mandatory fields
            if 'customer_id' not in data:
                data['customer_id'] = "Unknown"
        return data

    # We allow extra fields (the rest of the dataset)
    model_config = ConfigDict(extra='allow', populate_by_name=True)

# 2. The Response Data 
class CustomerResponse(BaseModel): 
    id: Optional[int] = None
    customer_id: str
    
    # AI Results (Naming aligned with RiskDashboard.jsx expectations)
    Churn_Risk_Probability: Optional[float] = Field(None, alias='churn_risk_score')
    uplift_segment: Optional[str] = None
    Churn_Explanation: Optional[str] = Field(None, alias='shap_reason')
    
    # This allows any other fields from the dataset to be included
    model_config = ConfigDict(from_attributes=True, populate_by_name=True, extra='allow')

    @classmethod
    def from_orm(cls, obj: Any):
        # Custom logic to flatten features_json into the top-level object if it exists
        data = {c.name: getattr(obj, c.name) for c in obj.__table__.columns}
        if hasattr(obj, 'features_json') and obj.features_json:
            import json
            try:
                features = json.loads(obj.features_json)
                data.update(features)
            except:
                pass
        return cls(**data)


# ==========================================
# MODEL REGISTRY SCHEMAS (Fixes your 500 Error!)
# ==========================================

class ModelResponse(BaseModel):
    model_id: str
    tenant_id: str
    dataset_name: str
    version: int
    f1: float
    recall: float
    is_active: int
    is_deleted: int
    job_id: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)