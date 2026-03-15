import pandas as pd
import sys
import os
from automl_engine import train_tenant_model

# Load the data
df = pd.read_csv('ecommerce_churn_binary.csv')

# Train the model
print("Starting E-Commerce Churn Training Test...")
result = train_tenant_model(df, target_col='Churn', tenant_id='demo_user_01', job_id='ecommerce_test_01')

print("\n--- TRAINING RESULT ---")
import json
print(json.dumps(result, indent=2))
