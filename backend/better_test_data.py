import pandas as pd
import numpy as np

np.random.seed(42)
n = 200

spend = np.random.uniform(20.0, 150.0, n)
tenure = np.random.randint(1, 60, n)

# The Secret Pattern: High spend and low tenure = extremely high churn risk
churn_logic = (spend > 100) & (tenure < 12)
target = np.where(churn_logic, 1, np.random.choice([0, 1], n, p=[0.9, 0.1])) 

data = {
    "Age": np.random.randint(18, 70, n),
    "Subscription": np.random.choice(["Basic", "Pro"], n),
    "Monthly_Spend": spend,
    "Tenure_Months": tenure,
    "Target_Churn": target
}

df = pd.DataFrame(data)
df.to_csv("better_test_data.csv", index=False)
print("better_test_data.csv created! Upload this to /train.")