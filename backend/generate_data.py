import pandas as pd
import numpy as np

# Set random seed
np.random.seed(42)
n_samples = 1500 # Tripled the data size!

# 1. Generate Realistic Features
customer_id = [f"CUST-{i:04d}" for i in range(n_samples)]
tenure = np.random.randint(1, 72, n_samples)
monthly_charges = np.random.uniform(20.0, 120.0, n_samples)
contract = np.random.choice(["Month-to-month", "One year", "Two year"], n_samples, p=[0.5, 0.3, 0.2])
tech_support = np.random.choice(["Yes", "No", "No internet service"], n_samples, p=[0.3, 0.5, 0.2])

# 2. Build the "Secret Math" (Now with much stronger, obvious patterns)
churn = []
for i in range(n_samples):
    churn_prob = 0.05 # Low base chance
    
    # HUGE red flags for the AI to find
    if contract[i] == "Month-to-month": churn_prob += 0.50
    elif contract[i] == "Two year": churn_prob -= 0.40
        
    # People who just joined leave fast
    if tenure[i] < 6: churn_prob += 0.40
    elif tenure[i] > 60: churn_prob -= 0.30
        
    if tech_support[i] == "No": churn_prob += 0.30
    if monthly_charges[i] > 90: churn_prob += 0.20
        
    # Cap probabilities and roll the dice
    churn_prob = max(0.01, min(0.99, churn_prob))
    churn.append(1 if np.random.rand() < churn_prob else 0)

# 3. Save to CSV
df = pd.DataFrame({
    "CustomerID": customer_id,
    "Tenure_Months": tenure,
    "Monthly_Charges": np.round(monthly_charges, 2),
    "Contract_Type": contract,
    "Tech_Support": tech_support,
    "Churn_Target": churn
})

df.to_csv("perfect_test_dataset.csv", index=False)
print("✅ Generated 'perfect_test_dataset.csv' with 1500 rows!")