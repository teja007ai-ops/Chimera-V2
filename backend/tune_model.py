import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split, GridSearchCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, accuracy_score
import joblib
import os

def tune_and_evaluate():
    print("Initializing Hyperparameter Tuning Pipeline...")
    
    # 1. Generate/Load the same synthetic data architecture you used in Week 1
    # (If you are pulling directly from SQLite now, you can swap this to a pd.read_sql query)
    np.random.seed(42)
    n_samples = 1000
    data = pd.DataFrame({
        'age': np.random.randint(18, 70, n_samples),
        'tenure_months': np.random.randint(1, 72, n_samples),
        'monthly_charges': np.random.uniform(20, 120, n_samples),
        'data_usage_gb': np.random.uniform(1, 100, n_samples),
        'dropped_calls': np.random.randint(0, 15, n_samples),
        'network_outages_hrs': np.random.uniform(0, 10, n_samples)
    })
    
    # Simulate a realistic binary target: 1 = Churned, 0 = Stayed
    # Higher dropped calls and outages increase the likelihood of churn
    risk_factor = (data['dropped_calls'] * 0.4) + (data['network_outages_hrs'] * 0.3) - (data['tenure_months'] * 0.1)
    data['churn'] = (risk_factor > np.percentile(risk_factor, 75)).astype(int)
    
    X = data.drop('churn', axis=1)
    y = data['churn']
    
    # 2. Split into Training and Testing sets (80/20 split)
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    
    # 3. Define the Hyperparameter Grid
    param_grid = {
        'n_estimators': [50, 100, 200],         # Number of trees
        'max_depth': [None, 10, 20],            # Maximum depth of the trees
        'min_samples_split': [2, 5, 10],        # Minimum samples required to split an internal node
        'min_samples_leaf': [1, 2, 4]           # Minimum samples required to be at a leaf node
    }
    
    # 4. Initialize GridSearchCV (This will train 3x3x3x3 * 5 folds = 405 separate models!)
    print("Running GridSearchCV (Cross-Validation = 5)... This might take a few seconds.")
    rf = RandomForestClassifier(random_state=42)
    grid_search = GridSearchCV(estimator=rf, param_grid=param_grid, cv=5, n_jobs=-1, scoring='f1')
    
    grid_search.fit(X_train, y_train)
    
    # 5. Extract the absolute best model
    best_model = grid_search.best_estimator_
    print(f"\n[+] Best Hyperparameters Found: {grid_search.best_params_}")
    
    # 6. Evaluate the tuned model on the unseen Test Set
    y_pred = best_model.predict(X_test)
    
    print("\n" + "="*50)
    print("🔥 CHIMERA V2: MODEL EVALUATION REPORT 🔥")
    print("="*50)
    print(f"Accuracy Score: {accuracy_score(y_test, y_pred):.4f}\n")
    print("Classification Report:")
    print(classification_report(y_test, y_pred))
    print("="*50)
    
    # 7. Save the Tuned Model
    os.makedirs('models', exist_ok=True)
    model_path = os.path.join('models', 'churn_model.pkl')
    joblib.dump(best_model, model_path)
    print(f"\n[+] Tuned model successfully saved to {model_path}")

if __name__ == "__main__":
    tune_and_evaluate()