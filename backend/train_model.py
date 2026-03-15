import os
import sqlite3
import pandas as pd
import joblib
from sklearn.model_selection import train_test_split, GridSearchCV
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, accuracy_score, precision_score, recall_score, f1_score


def train_chimera_model(
    db_name='chimera_v2.db',
    model_output_path='tenant_models/user_demo_user_01_model.pkl'
):
    print("🚀 Booting up Chimera V2 ML Training Engine...\n")

    # ------------------------------------------------------------------ #
    # 1. Load Data from SQLite                                             #
    # ------------------------------------------------------------------ #
    conn = sqlite3.connect(db_name)
    df = pd.read_sql_query("SELECT * FROM customers", conn)
    conn.close()
    print(f"✅ Loaded {len(df):,} rows from '{db_name}'")

    # ------------------------------------------------------------------ #
    # 2. Purge Leaky, Identifier, and High-Cardinality Geographic Columns #
    #                                                                      #
    # WHY: Leaving Lat/Long or Zip Code in training teaches the model to  #
    # memorise *who* churned (a specific coordinate) instead of *why*     #
    # customers churn. OHE on high-cardinality geo fields also explodes   #
    # column count and forces the tree into useless splits.               #
    #                                                                      #
    # churn_reason is hard target leakage — you only know the reason      #
    # *after* the customer has already left.                               #
    # ------------------------------------------------------------------ #
    print("🧹 Purging identifiers, geo-locators, and target-leakage columns...")

    cols_to_drop = [
        'CustomerID', 'Count', 'Country', 'State', 'City', 'Zip Code', 
        'Lat Long', 'Latitude', 'Longitude', 'Churn Label', 'Churn Score', 
        'Churn Reason', 'churn_value', # (Never include the reason they churned to predict if they will churn—that is massive target leakage)
        # Included lowercase versions as well since db columns are lowercase:
        'customerid', 'count', 'country', 'state', 'city', 'zip_code', 
        'lat_long', 'latitude', 'longitude', 'churn_label', 'churn_score', 
        'churn_reason', 'name', 'email', 'last_support_ticket'
    ]

    # Drop them before you do any feature engineering or splitting
    df = df.drop(columns=[col for col in cols_to_drop if col in df.columns])
    print(f"   Remaining columns ({len(df.columns)}): {df.columns.tolist()}\n")

    # ------------------------------------------------------------------ #
    # 3. Define Features (X) and Target (y)                               #
    # ------------------------------------------------------------------ #
    if 'churn_value' not in pd.read_sql_query("SELECT * FROM customers LIMIT 1",
                                               sqlite3.connect(db_name)):
        raise ValueError("Target column 'churn_value' not found in the database.")

    # Re-load just to safely separate target (it was dropped above as leakage guard)
    conn = sqlite3.connect(db_name)
    y = pd.read_sql_query("SELECT churn_value FROM customers", conn)['churn_value']
    conn.close()

    X = df  # everything remaining after the purge

    # ------------------------------------------------------------------ #
    # 4. Identify Categorical vs Numerical Columns Dynamically            #
    # ------------------------------------------------------------------ #
    categorical_features = X.select_dtypes(include=['object']).columns.tolist()
    numerical_features   = X.select_dtypes(exclude=['object']).columns.tolist()

    print(f"📐 Numerical features  ({len(numerical_features)}): {numerical_features}")
    print(f"📐 Categorical features ({len(categorical_features)}): {categorical_features}\n")

    # ------------------------------------------------------------------ #
    # 5. Build the Preprocessing Pipeline                                 #
    # ------------------------------------------------------------------ #
    print("⚙️  Constructing ColumnTransformer (StandardScaler + OneHotEncoder)...")
    preprocessor = ColumnTransformer(
        transformers=[
            ('num', StandardScaler(), numerical_features),
            ('cat', OneHotEncoder(handle_unknown='ignore', sparse_output=False), categorical_features)
        ]
    )

    # ------------------------------------------------------------------ #
    # 6. Define the Full ML Pipeline (Preprocessor + Classifier)          #
    # ------------------------------------------------------------------ #
    pipeline = Pipeline(steps=[
        ('preprocessor', preprocessor),
        ('classifier', RandomForestClassifier(random_state=42, class_weight='balanced'))
    ])

    # ------------------------------------------------------------------ #
    # 7. Train / Test Split — Stratified to preserve churn ratio          #
    # ------------------------------------------------------------------ #
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )
    print(f"✅ Split — Train: {len(X_train):,} rows | Test: {len(X_test):,} rows\n")

    # ------------------------------------------------------------------ #
    # 8. Hyperparameter Tuning via GridSearchCV                           #
    # ------------------------------------------------------------------ #
    print("🧠 Running GridSearchCV to tune the Random Forest... (grab a coffee)")
    param_grid = {
        'classifier__n_estimators':    [100, 200],
        'classifier__max_depth':       [None, 10, 20],
        'classifier__min_samples_split': [2, 5]
    }

    grid_search = GridSearchCV(
        pipeline, param_grid,
        cv=3, scoring='f1',
        n_jobs=-1, verbose=1
    )
    grid_search.fit(X_train, y_train)

    best_model = grid_search.best_estimator_
    print(f"\n✅ Tuning Complete!")
    print(f"   Best params: {grid_search.best_params_}\n")

    # ------------------------------------------------------------------ #
    # 9. Evaluate on Held-Out Test Set                                    #
    # ------------------------------------------------------------------ #
    y_pred = best_model.predict(X_test)

    print("📊 --- ENTERPRISE VALIDATION METRICS ---")
    print(f"   Accuracy:  {accuracy_score(y_test,  y_pred):.4f}")
    print(f"   Precision: {precision_score(y_test, y_pred):.4f}")
    print(f"   Recall:    {recall_score(y_test,    y_pred):.4f}")
    print(f"   F1-Score:  {f1_score(y_test,        y_pred):.4f}\n")
    print(classification_report(y_test, y_pred))

    # ------------------------------------------------------------------ #
    # 10. Serialize to the exact path ChimeraExplainer expects            #
    #                                                                      #
    # FIX: Old script saved to 'chimera_rf_pipeline.pkl' in the project   #
    # root — ChimeraExplainer was loading from                            #
    # 'tenant_models/user_demo_user_01_model.pkl'. That mismatch meant    #
    # the explainer was always running against a stale or wrong model.    #
    # ------------------------------------------------------------------ #
    os.makedirs(os.path.dirname(model_output_path), exist_ok=True)
    joblib.dump(best_model, model_output_path)
    print(f"💾 Model pipeline saved → '{model_output_path}'")
    print("🏁 Chimera V2 ML Engine is officially online. Restart Uvicorn to reload.")


if __name__ == "__main__":
    train_chimera_model()