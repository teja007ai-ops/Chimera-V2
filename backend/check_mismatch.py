import joblib
import pandas as pd
import json

# Load the model
pipeline = joblib.load("tenant_models/user_demo_user_01_model.pkl")
expected_features = list(pipeline.feature_names_in_)

# Load a sample of the data
df = pd.read_csv("chimera_master_dataset.csv", nrows=5)
csv_columns = list(df.columns)

print("Expected by Model:", expected_features[:10], "... (Total:", len(expected_features), ")")
print("Found in CSV:", csv_columns[:10], "... (Total:", len(csv_columns), ")")

missing = [f for f in expected_features if f not in csv_columns]
print("\nMissing from CSV:", missing)

# Check for case/space mismatch
lowercase_csv = [f.lower().replace(" ", "") for f in csv_columns]
mismatch_but_similar = []
for f in expected_features:
    if f not in csv_columns:
        if f.lower().replace(" ", "") in lowercase_csv:
            mismatch_but_similar.append(f)

print("\nMismatch but similar (Case/Space issue):", mismatch_but_similar)
