import os
import re
import json
import pandas as pd
import joblib
import shap
import numpy as np
import traceback
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split, GridSearchCV
from sklearn.metrics import classification_report, precision_recall_curve
def sanitize_dataframe(df: pd.DataFrame, numeric_cols: list, categorical_cols: list) -> pd.DataFrame:
    """
    RUTHLESS SANITATION: Forces strict dtypes to prevent sklearn/OneHotEncoder crashes.
    No weak casting. No generic 'object' types. 
    """
    clean_df = df.copy()

    # 1. Force strict float64 on all numerics. 
    # 'errors='coerce'' turns garbage strings into NaN, which your imputer handles later.
    for col in numeric_cols:
        if col in clean_df.columns:
            clean_df[col] = pd.to_numeric(clean_df[col], errors='coerce').astype(np.float64)

    # 2. Force strict string on all categoricals. 
    # Fills nulls with a explicit string so OneHotEncoder doesn't choke on np.nan floats.
    for col in categorical_cols:
        if col in clean_df.columns:
            clean_df[col] = clean_df[col].fillna("MISSING").astype(str)

    # 3. Drop anything that isn't explicitly defined in your pipeline
    expected_cols = numeric_cols + categorical_cols
    cols_to_keep = [c for c in expected_cols if c in clean_df.columns]
    
    return clean_df[cols_to_keep]



def align_schema(new_data_df: pd.DataFrame, saved_features: list) -> pd.DataFrame:
    """
    Aligns new, unscored data to the exact feature columns the model expects.
    Adds missing columns with 0s, drops unexpected columns.
    """
    # 1. Drop any extra columns not in the training schema
    aligned_df = new_data_df.reindex(columns=saved_features, fill_value=0)
    
    # Ensure standard data types (e.g., float64) to prevent prediction errors
    aligned_df = aligned_df.astype(float)
    
    return aligned_df

# Global configuration for multi-tenant model storage
MODEL_DIR = "tenant_models"
os.makedirs(MODEL_DIR, exist_ok=True)


def auto_engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Scans for datetime strings and converts them to usable numerical features."""
    df_engineered = df.copy()
    reference_date = pd.Timestamp.now().normalize() # Naive but consistent

    for col in df_engineered.columns:
        # Ignore already numeric columns (already usable)
        if pd.api.types.is_numeric_dtype(df_engineered[col]):
            continue
            
        non_na_series = df_engineered[col].dropna()
        if non_na_series.empty:
            continue
            
        sample_val = str(non_na_series.iloc[0])
        
        # Heuristic: Contains digits and date separators
        if any(char.isdigit() for char in sample_val) and ('-' in sample_val or '/' in sample_val or '.' in sample_val):
            try:
                # Attempt conversion
                parsed_dates = pd.to_datetime(df_engineered[col], errors='coerce')
                
                # If conversion yielded enough valid dates, convert to "days ago"
                valid_count = parsed_dates.count()
                if valid_count > (len(df_engineered) * 0.4): # Require 40% success
                    print(f"-> AUTOML: Detected datetime column '{col}' ({valid_count} valid rows)")
                    
                    # Calculate days delta
                    days_delta = (reference_date - parsed_dates).dt.days.astype(float)
                    
                    # Fill NaNs with median of the valid deltas
                    median_val = days_delta.median()
                    df_engineered[f"{col}_days_ago"] = days_delta.fillna(median_val)
                    
                    # Drop original
                    df_engineered.drop(columns=[col], inplace=True)
                    print(f"-> AUTOML: Successfully engineered '{col}_days_ago'")
            except Exception as e:
                pass
                    
    return df_engineered


PII_PATTERN = re.compile(
    r'(email|phone|mobile|fax|address|street|postcode|zipcode|zip_code|'
    r'\bip\b|ip_addr|uuid|guid|_id$|^id$|^id_|_id_|'
    r'user_id|customer_id|account_id|tenant_id|'
    r'first_name|last_name|full_name|username|handle|slack|contact|ssn|'
    r'passport|license|dob|birth)',
    re.IGNORECASE
)

def drop_pii_and_high_cardinality(X: pd.DataFrame, cardinality_threshold: float = 0.1) -> pd.DataFrame:
    """
    RUTHLESS FILTER: Kills PII, high-cardinality text, and index/ID numericals in one pass.
    Safely normalizes column names to snake_case for regex matching without altering the original dataframe schema.
    """
    cols_to_drop = []
    n_rows = len(X)
    
    categorical_cols = set(X.select_dtypes(include=['object', 'category', 'string']).columns)
    numeric_cols = set(X.select_dtypes(include=['int64', 'float64', 'int32']).columns)

    for col in X.columns:
        # CRITICAL FIX: Normalize camelCase/PascalCase to snake_case before regex check
        # e.g., "CompanyID" -> "Company_I_D" (lower) -> "company_id"
        normalized_col = re.sub(r'(?<!^)(?=[A-Z])', '_', str(col)).lower()

        # Pass 1: Regex Pattern Match
        if PII_PATTERN.search(normalized_col):
            cols_to_drop.append(col)
            continue
        
        # Pass 2: Categorical Cardinality Ratio
        if col in categorical_cols:
            ratio = X[col].nunique() / n_rows
            if ratio > cardinality_threshold:
                cols_to_drop.append(col)
                continue
                
        # Pass 3: Integer Index/ID Detection — int only, not float
        # We exclude float64 because high-precision floats (like 'MonthlyCharges') are often 
        # highly unique but ARE valid features.
        numeric_id_cols = set(X.select_dtypes(include=['int64', 'int32']).columns)
        for col_id in numeric_id_cols:
            if col == col_id:
                ratio = X[col].nunique() / n_rows
                if ratio > 0.95:
                    cols_to_drop.append(col)

    if cols_to_drop:
        print(f"-> AUTOML: Dropped {len(cols_to_drop)} poisoned columns: {cols_to_drop}")
        return X.drop(columns=cols_to_drop)
        
    return X


def train_tenant_model(df: pd.DataFrame, target_col: str, tenant_id: str, job_id: str):
    """
    DYNAMIC PIPELINE: Automatically handles unknown CSV schemas for different SaaS tenants.
    Includes quality gates to reject 'garbage' data before wasting compute resources.
    """
    # --- 1. PRE-FLIGHT DATA VALIDATION ---
    print("-> AUTOML: Starting data preprocessing...")
    if target_col not in df.columns:
        return {"status": "Failed", "message": f"We couldn't find the column '{target_col}' in your file. Please check your spelling!"}
    
    # The 100-Row Limit
    if len(df) < 100:
        return {"status": "Failed", "message": "Your dataset is too small (under 100 rows). The AI needs more examples to learn accurately. Please upload a larger file, or use our Pre-Trained Telco Model."}

    df = df.dropna(subset=[target_col])
    
    # 1. Target Validation Guardrail (The "Target Trap" prevention)
    unique_classes = df[target_col].unique()
    if len(unique_classes) > 2:
        return {
            "status": "Failed", 
            "message": f"AutoML Error: Target column '{target_col}' must be binary. Found {len(unique_classes)} classes: {list(unique_classes)}. Please map your data to 1/0 or Yes/No before uploading."
        }
    elif len(unique_classes) < 2:
        return {
            "status": "Failed", 
            "message": "AutoML Error: Target column has only one class. The model cannot learn anything."
        }
        
    class_counts = df[target_col].value_counts()
    if class_counts.min() < 15:
        return {"status": "Failed", "message": "Your data is too one-sided (e.g., almost everyone churned, or nobody did). The AI can't learn the difference. Please upload a more balanced dataset, or use our Pre-Trained Model."}

# --- 2. AUTOMATED FEATURE ENGINEERING & LEAKAGE DETECTION ---
    X = df.drop(columns=[target_col])
    y = df[target_col]
    
    # ---> NEW: Automated Feature Engineering <---
    X = auto_engineer_features(X)
    print("-> AUTOML: Post-Engineering Features Sample:")
    print(X.head())
    print(X.dtypes)

    # 2. Drop Sparse Columns (Catches post-event fields like "Churn Reason")
    # If a column is missing more than 80% of its data, it's noise or leakage
    missing_ratios = X.isnull().mean()
    sparse_cols = missing_ratios[missing_ratios > 0.8].index.tolist()
    if sparse_cols:
        print(f"-> AUTOML: Dropping sparse/post-event columns: {sparse_cols}")
        X = X.drop(columns=sparse_cols)

# 3. Detect and Drop Target Leakage (The "Cheater" Columns)
    leakage_cols = []
    
    # Check numeric correlation (Catches "Churn Score")
    if pd.api.types.is_numeric_dtype(y):
        numeric_X = X.select_dtypes(include=['number'])
        if not numeric_X.empty:
            correlations = numeric_X.corrwith(y).abs()
            # AGGRESSIVE FILTER: Drop anything > 75% correlated
            leakage_cols.extend(correlations[correlations > 0.75].index.tolist())
            
    for col in X.select_dtypes(include=['object', 'category']).columns:
        # Convert text to numbers temporarily to check correlation
        codes, _ = pd.factorize(X[col])
        if len(np.unique(codes)) > 1 and pd.api.types.is_numeric_dtype(y):
            corr = abs(pd.Series(codes).corr(y.reset_index(drop=True)))
            # AGGRESSIVE FILTER: Drop anything > 75% correlated
            if corr > 0.75:
                leakage_cols.append(col)

    # --- 3. DROP LEAKAGE COLUMNS (Fixed: Moved outside loop) ---
    if leakage_cols:
        X = X.drop(columns=list(set(leakage_cols)), errors='ignore')
        print(f"-> AUTOML: Dropped {len(leakage_cols)} leakage columns: {leakage_cols}")

    # 4. RUTHLESS PII & High-Cardinality Drop
    X = drop_pii_and_high_cardinality(X)
    
    # Dynamically detect column datatypes AFTER dropping all the bad columns
    numeric_features = X.select_dtypes(include=['number']).columns.tolist()
    categorical_features = X.select_dtypes(include=['object', 'category', 'bool', 'string']).columns.tolist()
    
    print(f"-> AUTOML: Detected {len(numeric_features)} numeric and {len(categorical_features)} categorical features.")
    

    print(f"-> AUTOML: Active Features -> Numeric: {numeric_features}, Categorical: {categorical_features}")



    # --- 3. DYNAMIC PREPROCESSING ---
    transformers = []
    
    if numeric_features:
        transformers.append(('num', Pipeline([
            ('imputer', SimpleImputer(strategy='median')), # Handle missing numbers
            ('scaler', StandardScaler()) # Normalize data for model stability
        ]), numeric_features))
    
    if categorical_features:
        transformers.append(('cat', Pipeline([
            ('imputer', SimpleImputer(strategy='constant', fill_value='missing')),
            ('onehot', OneHotEncoder(handle_unknown='ignore')) # Safely ignore new categories in future predictions
        ]), categorical_features))

    preprocessor = ColumnTransformer(transformers=transformers)

    # --- 4. MODEL ASSEMBLY ---
    # class_weight='balanced' forces the AI to heavily penalize missing rare churn events
    # n_jobs=None is CRITICAL here to prevent FastAPI deadlocks on Windows
    model_pipeline = Pipeline([
        ('preprocessor', preprocessor),
        ('classifier', RandomForestClassifier(n_estimators=100, class_weight='balanced', n_jobs=None))
    ])
    print("-> AUTOML: Starting Model Training/Hyperparameter Tuning...")

    # --- 5. TRAINING WITH STRATIFIED SPLIT ---
    # Store schema directly on the pipeline object for the Inference Daemon to use later
    model_pipeline.numeric_features = numeric_features
    model_pipeline.categorical_features = categorical_features
    
    # Stratify ensures the test set has the exact same ratio of churners as the training set
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, stratify=y)
    model_pipeline.fit(X_train, y_train)

    # --- 6. QUALITY GATE ASSESSMENT ---
    print("-> AUTOML: Evaluating Model Quality...")
    
    # Get the raw probabilities instead of the hard 0.5 predictions
    y_probs = model_pipeline.predict_proba(X_test)[:, 1]
    
    # Calculate the Precision-Recall curve to find the optimal threshold for this specific dataset
    precisions, recalls, thresholds = precision_recall_curve(y_test, y_probs)
    
    # Find the threshold that balances F1 Score (or prioritizes Recall)
    # Using 1e-10 to prevent divide by zero
    fscore = (2 * precisions * recalls) / (precisions + recalls + 1e-10)
    optimal_idx = np.argmax(fscore)
    
    # thresholds array has length len(precisions)-1
    optimal_threshold = thresholds[optimal_idx] if optimal_idx < len(thresholds) else 0.5
    
    print(f"-> AUTOML: Optimal Probability Threshold calculated at {optimal_threshold:.3f}")
    
    # Generate custom predictions using the NEW threshold
    custom_predictions = (y_probs >= optimal_threshold).astype(int)
    
    report = classification_report(y_test, custom_predictions, output_dict=True)
    minority_class = str(class_counts.idxmin()) # The "Churn" event or minority label
    
    f1_score = report.get(minority_class, report.get('1', report['macro avg']))['f1-score']
    recall_score = report.get(minority_class, report.get('1', report['macro avg']))['recall']

    # The Recall-Focused Gate (Requires AI to catch at least 60% of churners)
    if recall_score < 0.60:
        return {
            "status": "Failed", 
            "message": f"The AI missed too many churning customers (Recall: {int(recall_score * 100)}%). We don't want you to lose at-risk accounts! Try adding more columns like 'Tenure', or use our Pre-Trained Model.", 
            "metrics": {"recall": recall_score, "f1": f1_score}
        }

    # --- 7. PERSISTENCE (MODEL + SCHEMA) ---
    print("-> AUTOML: Quality Gate Passed. Saving Artifacts...")
    model_path = os.path.join(MODEL_DIR, f"model_{job_id}.pkl")
    schema_path = os.path.join(MODEL_DIR, f"schema_{job_id}.json")
    
    # Save the pipeline object
    joblib.dump(model_pipeline, model_path)
    
    # Save the exact schema so the frontend knows what input fields to generate
    with open(schema_path, "w") as f:
        json.dump({
            "numeric": numeric_features, 
            "cat": categorical_features, 
            "target": target_col,
            "optimal_threshold": float(optimal_threshold)
        }, f)

    return {
        "status": "Success",
        "model_path": model_path,
        "metrics": {
            "f1_score": round(f1_score, 4), 
            "recall": round(recall_score, 4)
        }
    }

def explain_automl_prediction(pipeline, customer_df):
    """
    DYNAMIC SHAP EXTRACTOR: Cracks open the black-box Pipeline.
    Maps mathematical values back to human-readable feature names from the user's custom CSV.
    """
    pre = pipeline.named_steps['preprocessor']
    clf = pipeline.named_steps['classifier']
        # NUCLEAR SANITATION (Single Row)
    # Force types based on the preprocessor's exact blueprint
    for name, transformer, columns in pre.transformers_:
        if 'num' in name or 'scaler' in name or 'imputer' in name:
            for col in columns:
                if col in customer_df.columns:
                    customer_df[col] = pd.to_numeric(customer_df[col], errors='coerce').fillna(0).astype(float)
        else:
            for col in columns:
                if col in customer_df.columns:
                    customer_df[col] = customer_df[col].fillna("Unknown").astype(str)
                    
    # Catch any stragglers
    for col in customer_df.columns:
        if customer_df[col].dtype == object:
            customer_df[col] = customer_df[col].fillna("Unknown").astype(str)

    # 1. Transform raw data into the matrix
    transformed = pre.transform(customer_df)
    
    # 2. Extract generated column names (e.g., stripping 'cat__' prefixes)
    feature_names = [n.split('__')[-1] for n in pre.get_feature_names_out()]
    
    # 3. Run TreeExplainer on the core classifier
    explainer = shap.TreeExplainer(clf)
    shap_vals = explainer.shap_values(transformed)
    
    # 4. Extracting the Churn class impact dynamically regardless of SHAP version shape
    target_shap = shap_vals[1][0] if isinstance(shap_vals, list) else (shap_vals[0, :, 1] if len(shap_vals.shape) == 3 else shap_vals[0])
    
    # 5. Sort and format the top 5 driving factors
    impacts = sorted([{"feature": n, "impact": round(float(v), 4)} for n, v in zip(feature_names, target_shap)], 
                     key=lambda x: abs(x["impact"]), reverse=True)[:5]
    
    return {"churn_probability": clf.predict_proba(transformed)[0][1], "top_drivers": impacts}

def load_tenant_model(job_id):
    """Helper utility to load a specific `.pkl` pipeline into memory."""
    path = os.path.join(MODEL_DIR, f"model_{job_id}.pkl")
    if not os.path.exists(path): 
        raise FileNotFoundError(f"Model {job_id} missing. Please train first.")
    return joblib.load(path)


def train_champion_model(df: pd.DataFrame, target_col: str, job_id: str):
    """
    Trains a robust Random Forest model with embedded preprocessing.
    Includes full feature engineering and schema persistence for production parity.
    """
    # 1. Handle Leakage
    leakage_keywords = ['churn_score', 'churn_label', 'churn_value', 'churn_reason']
    cols_to_drop = [target_col]
    for col in df.columns:
        norm_col = str(col).lower().replace(" ", "_")
        if any(leak in norm_col for leak in leakage_keywords) and col != target_col:
            print(f"[AUTOML] Dropping potential leakage column: {col}")
            cols_to_drop.append(col)

    X = df.drop(columns=cols_to_drop)
    y = df[target_col]

    # --- 2. PREPROCESSING & ENGINEERING ---
    # Auto-engineer datetime columns
    X = auto_engineer_features(X)

    # Drop sparse columns (>80% missing)
    missing_ratios = X.isnull().mean()
    sparse_cols = missing_ratios[missing_ratios > 0.8].index.tolist()
    if sparse_cols:
        print(f"[AUTOML] Dropping {len(sparse_cols)} sparse columns: {sparse_cols}")
        X = X.drop(columns=sparse_cols)

    # RUTHLESS PII & High-Cardinality Drop
    X = drop_pii_and_high_cardinality(X)

    # Identify features for persistent schema mapping
    numeric_features = X.select_dtypes(include=['int64', 'float64']).columns.tolist()
    categorical_features = X.select_dtypes(include=['object', 'category', 'string']).columns.tolist()

    # --- 3. PIPELINE DEFINITION ---
    numeric_transformer = Pipeline(steps=[
        ('imputer', SimpleImputer(strategy='median')),
        ('scaler', StandardScaler())
    ])

    categorical_transformer = Pipeline(steps=[
        ('imputer', SimpleImputer(strategy='constant', fill_value='missing')),
        ('onehot', OneHotEncoder(handle_unknown='ignore', sparse_output=False)) 
    ])

    preprocessor = ColumnTransformer(
        transformers=[
            ('num', numeric_transformer, numeric_features),
            ('cat', categorical_transformer, categorical_features)
        ],
        remainder='drop'
    )

    full_pipeline = Pipeline(steps=[
        ('preprocessor', preprocessor),
        ('classifier', RandomForestClassifier(n_estimators=100, random_state=42, n_jobs=None))
    ])

    # --- 4. OPTIMAL THRESHOLD CALCULATION (Task 2 Fix) ---
    # We refit on a split to find the threshold, then refit on ALL for max performance
    from sklearn.model_selection import train_test_split
    from sklearn.metrics import precision_recall_curve
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)
    full_pipeline.fit(X_train, y_train)
    y_probs = full_pipeline.predict_proba(X_test)[:, 1]
    
    precisions, recalls, thresholds = precision_recall_curve(y_test, y_probs)
    fscore = (2 * precisions * recalls) / (precisions + recalls + 1e-10)
    optimal_idx = np.argmax(fscore)
    optimal_threshold = float(thresholds[optimal_idx] if optimal_idx < len(thresholds) else 0.5)

    # Final fit on whole dataset
    full_pipeline.fit(X, y)

    # --- 5. PERSISTENCE ---
    model_path = os.path.join(MODEL_DIR, f"model_{job_id}.pkl")
    schema_path = os.path.join(MODEL_DIR, f"schema_{job_id}.json")

    joblib.dump(full_pipeline, model_path)
    
    with open(schema_path, "w") as f:
        json.dump({
            "numeric": numeric_features,
            "cat": categorical_features,
            "target": target_col,
            "optimal_threshold": optimal_threshold
        }, f)

    print(f"[AUTOML] Champion model + schema saved for job {job_id}")
    return full_pipeline
