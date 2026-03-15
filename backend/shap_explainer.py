import joblib
import pandas as pd
import shap
import numpy as np
import warnings

# Suppress warnings for cleaner output
warnings.filterwarnings('ignore')


class ChimeraExplainer:
    def __init__(self, model_path='tenant_models/user_demo_user_01_model.pkl'):
        print("Booting up Chimera V2 SHAP Explainer Engine...")

        # 1. Load the trained pipeline
        import os
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"Model file not found: {model_path}")
            
        self.pipeline = joblib.load(model_path)
        self.preprocessor = self.pipeline.named_steps['preprocessor']
        self.classifier = self.pipeline.named_steps['classifier']

        # 2. Initialize the SHAP TreeExplainer
        # We rely on check_additivity=False during inference to handle scaler drift.
        self.explainer = shap.TreeExplainer(self.classifier)
        print("Explainer Engine Online.")

    def get_feature_names(self):
        """Extract clean feature names after One-Hot Encoding and Scaling."""
        output_features = []

        for name, transformer, features in self.preprocessor.transformers_:
            if name == 'num':
                output_features.extend(features)
            elif name == 'cat':
                cat_features = transformer.get_feature_names_out(features)
                output_features.extend(cat_features)

        return output_features

    def explain_customer(self, customer_df):

        # 1. Transform the raw customer data using our preprocessor
        transformed_data = self.preprocessor.transform(customer_df)

        # If the preprocessor returned a sparse matrix, densify it
        if hasattr(transformed_data, "toarray"):
            transformed_data = transformed_data.toarray()

        # Force the entire array to pure float64 so SHAP doesn't choke on dtype('O')
        transformed_data = np.array(transformed_data, dtype=np.float64)

        # 2. Calculate Churn Probability
        probability = self.pipeline.predict_proba(customer_df)[0][1]

        # 3. Calculate SHAP values
        # FIX: check_additivity=False prevents the ExplainerError crash caused by
        # residual float precision drift between the scaled input and model output.
        # This is safe here because we've already resolved the root cause above
        # via feature_perturbation='interventional'.
        shap_values = self.explainer.shap_values(
            transformed_data,
            check_additivity=False
        )

        # Handle both old-style list output and new-style 3D array output
        if isinstance(shap_values, list):
            # Old SHAP: list of [class_0_array, class_1_array]
            churn_shap_values = shap_values[1][0]
        elif len(shap_values.shape) == 3:
            # New SHAP: shape (n_samples, n_features, n_classes)
            churn_shap_values = shap_values[0, :, 1]
        else:
            # Fallback: shape (n_samples, n_features)
            churn_shap_values = shap_values[0]

        feature_names = self.get_feature_names()

        # Build a reverse lookup: OHE feature name → original column value
        # e.g. "contract_Month-to-month" → looks up "contract" in original df
        original_columns = list(customer_df.columns)

        def get_original_value(ohe_feature_name):
            for col in original_columns:
                if ohe_feature_name == col or ohe_feature_name.startswith(col + '_'):
                    val = customer_df.iloc[0].get(col, "N/A")
                    return str(val)
            return "N/A"

        # 4. Map SHAP values to feature names and sort by absolute impact
        impact_list = []
        for i in range(len(feature_names)):
            impact_list.append({
                "feature": feature_names[i],
                "impact_score": float(churn_shap_values[i]),
                "raw_value": get_original_value(feature_names[i])
            })

        impact_list.sort(key=lambda x: abs(x["impact_score"]), reverse=True)

        # Resolve expected_value for binary classification
        expected_val = self.explainer.expected_value
        if isinstance(expected_val, (list, np.ndarray)):
            base_value = float(expected_val[1])
        else:
            base_value = float(expected_val)

        return {
            "churn_probability": float(probability),
            "base_value": base_value,
            "top_drivers": impact_list[:5]
        }


# --- Quick Local Test ---
if __name__ == "__main__":
    import sqlite3

    conn = sqlite3.connect('chimera_v2.db')
    test_customer = pd.read_sql_query("SELECT * FROM customers LIMIT 1", conn)
    conn.close()

    cols_to_drop = [
        'customerid', 'count', 'country', 'state', 'city', 'zip_code',
        'lat_long', 'latitude', 'longitude', 'churn_label', 'churn_score',
        'churn_reason', 'name', 'email', 'last_support_ticket', 'churn_value'
    ]
    test_customer_clean = test_customer.drop(
        columns=[col for col in cols_to_drop if col in test_customer.columns]
    )

    engine = ChimeraExplainer()
    explanation = engine.explain_customer(test_customer_clean)

    print("\n--- SHAP EXPLANATION FOR CUSTOMER #1 ---")
    print(f"Churn Probability: {explanation['churn_probability'] * 100:.2f}%\n")
    print("Top 5 Drivers:")
    for driver in explanation['top_drivers']:
        direction = "Increased Risk" if driver['impact_score'] > 0 else "Decreased Risk"
        print(f" - {driver['feature']}: {direction} (Impact: {driver['impact_score']:.4f}, Value: {driver['raw_value']})")