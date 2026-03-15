# xai_service.py
import shap
import numpy as np
import pandas as pd

def calculate_uplift_segment(churn_probability: float) -> str:
    """
    Classifies the customer into an uplift segment based on their risk score.
    """
    if churn_probability > 0.85:
        return "Lost Cause" # Too high risk, don't waste retention budget
    elif churn_probability > 0.40:
        return "Persuadable" # Prime target for marketing/discounts
    else:
        return "Sure Thing" # Low risk, leave them alone

def generate_shap_reason(model_pipeline, row_df: pd.DataFrame) -> str:
    """
    Calculates SHAP values to find the #1 reason driving the churn risk.
    """
    try:
        # 1. Extract the preprocessor and the actual Random Forest from the pipeline
        preprocessor = model_pipeline.named_steps['preprocessor']
        rf_model = model_pipeline.named_steps['classifier']

        # 2. Transform the raw data row using the preprocessor
        X_transformed = preprocessor.transform(row_df)

        # 3. Initialize the SHAP TreeExplainer
        # (check_additivity=False prevents errors from slight float rounding in RFs)
        explainer = shap.TreeExplainer(rf_model)
        
        # 4. Calculate SHAP values for the positive class (Churn)
        # explainer.shap_values returns a list for classification [class_0_shaps, class_1_shaps]
        shap_values = explainer.shap_values(X_transformed, check_additivity=False)
        
        # Get the SHAP values for Class 1 (Churn)
        churn_shaps = shap_values[1] if isinstance(shap_values, list) else shap_values[:, :, 1]
        
        # 5. Get Feature Names
        # If your preprocessor generates new columns (like OneHotEncoder), 
        # get_feature_names_out() pulls the exact names used by the RF model.
        feature_names = preprocessor.get_feature_names_out()

        # 6. Find the feature with the highest positive impact on churn
        # We only care about the single row we passed in (index 0)
        row_shaps = churn_shaps[0]
        max_impact_index = np.argmax(row_shaps)
        top_feature = feature_names[max_impact_index]
        top_impact_value = row_shaps[max_impact_index]

        # If the highest impact is negative or 0, there is no strong churn driver
        if top_impact_value <= 0:
            return "No strong risk drivers detected."

        # Clean up the feature name for the database (e.g., "num__dropped_calls" -> "dropped_calls")
        clean_feature = top_feature.split("__")[-1]

        return f"High risk driven primarily by {clean_feature}"

    except Exception as e:
        print(f"SHAP Error: {e}")
        return "Explanation unavailable."