import pandas as pd
import numpy as np

# Generates 150 rows of dummy data that will pass our AutoML gates
data = {
    "Age": np.random.randint(18, 70, 150),
    "Subscription": np.random.choice(["Basic", "Pro"], 150),
    "Monthly_Spend": np.random.uniform(20.0, 150.0, 150),
    "Target_Churn": np.random.choice([0, 1], 150, p=[0.7, 0.3]) # Ensures enough churners
}
df = pd.DataFrame(data)
df.to_csv("test_data.csv", index=False)
print("test_data.csv created!")