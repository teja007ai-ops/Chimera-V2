import csv
import random
import uuid

def generate_csv(filename, num_rows=10000):
    headers = [
        "CustomerID", "gender", "senior_citizen", "partner", "dependents",
        "phone_service", "multiple_lines", "internet_service", "online_security",
        "online_backup", "device_protection", "tech_support", "streaming_tv",
        "streaming_movies", "contract", "paperless_billing", "payment_method",
        "tenure_months", "monthly_charges", "total_charges", "cltv",
        "login_frequency", "daily_usage_mins"
    ]
    
    with open(filename, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        
        for i in range(num_rows):
            row = {
                "CustomerID": f"CUST-{uuid.uuid4().hex[:8].upper()}",
                "gender": random.choice(["Male", "Female"]),
                "senior_citizen": random.choice(["0", "1"]),
                "partner": random.choice(["Yes", "No"]),
                "dependents": random.choice(["Yes", "No"]),
                "phone_service": random.choice(["Yes", "No"]),
                "multiple_lines": random.choice(["Yes", "No", "No phone service"]),
                "internet_service": random.choice(["DSL", "Fiber optic", "No"]),
                "online_security": random.choice(["Yes", "No", "No internet service"]),
                "online_backup": random.choice(["Yes", "No", "No internet service"]),
                "device_protection": random.choice(["Yes", "No", "No internet service"]),
                "tech_support": random.choice(["Yes", "No", "No internet service"]),
                "streaming_tv": random.choice(["Yes", "No", "No internet service"]),
                "streaming_movies": random.choice(["Yes", "No", "No internet service"]),
                "contract": random.choice(["Month-to-month", "One year", "Two year"]),
                "paperless_billing": random.choice(["Yes", "No"]),
                "payment_method": random.choice(["Electronic check", "Mailed check", "Bank transfer (automatic)", "Credit card (automatic)"]),
                "tenure_months": random.randint(0, 72),
                "monthly_charges": round(random.uniform(18.0, 120.0), 2),
                "total_charges": round(random.uniform(18.0, 8000.0), 2),
                "cltv": round(random.uniform(2000.0, 6000.0), 2),
                "login_frequency": round(random.uniform(1.0, 30.0), 2),
                "daily_usage_mins": round(random.uniform(10.0, 300.0), 2)
            }
            
            # Intentionally corrupt data
            if i < 12:
                row["monthly_charges"] = "N/A"
            if 12 <= i < 20:
                row["tenure_months"] = ""
            if i == 20:
                row["contract"] = "lifetime"
                
            writer.writerow(row)

if __name__ == "__main__":
    generate_csv("d:/Project/chimera-v2/stress_test_payload.csv", 10000)
    print("CSV generated: d:/Project/chimera-v2/stress_test_payload.csv")
