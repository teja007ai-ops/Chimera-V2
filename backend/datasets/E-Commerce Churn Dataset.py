import kagglehub

# Download latest version
path = kagglehub.dataset_download("nabihazahid/e-commerce-customer-insights-and-churn-dataset")

print("Path to dataset files:", path)