import kagglehub

# Download latest version
path = kagglehub.dataset_download("suhanigupta04/saas-customer-churn-prediction-dataset")

print("Path to dataset files:", path)