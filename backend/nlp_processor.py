import sqlite3
import pandas as pd
import torch
from transformers import pipeline
from tqdm import tqdm
import warnings

# Suppress HuggingFace warnings for a cleaner terminal output
warnings.filterwarnings('ignore')

def process_nlp_features(db_name='chimera_v2.db'):
    print("🚀 Booting up Chimera V2 NLP Microservice...\n")
    
    # 1. Connect to DB and load the Golden Record
    conn = sqlite3.connect(db_name)
    df = pd.read_sql_query("SELECT * FROM customers", conn)
    
    # 2. The Senior Engineer Catch: Fix the Total Charges Bug
    print("🔧 Patching the 'total_charges' data type bug...")
    df['total_charges'] = pd.to_numeric(df['total_charges'].astype(str).str.strip(), errors='coerce').fillna(0.0)
    
    # 3. Initialize the NLP Model (DistilBERT)
    print("🧠 Loading DistilBERT Transformer (this might take a minute on first run)...")
    # Automatically use GPU if available, otherwise fallback to CPU
    device = 0 if torch.cuda.is_available() else -1
    sentiment_pipeline = pipeline(
        "sentiment-analysis", 
        model="distilbert-base-uncased-finetuned-sst-2-english",
        device=device
    )
    
    # 4. Process the Unstructured Text
    print(f"⚙️ Scoring sentiment for {len(df)} support tickets...")
    sentiment_scores = []
    
    # tqdm provides a sleek progress bar in the terminal
    for ticket in tqdm(df['last_support_ticket'], desc="Analyzing NLP"):
        try:
            # Truncate to 512 tokens to prevent model crash on unusually long tickets
            result = sentiment_pipeline(str(ticket)[:512])[0] 
            
            # Map HuggingFace output to a 0.0 - 1.0 continuous feature for the ML model
            # 1.0 = Highly Positive, 0.0 = Highly Negative
            if result['label'] == 'POSITIVE':
                score = result['score']
            else:
                score = 1.0 - result['score']
                
            sentiment_scores.append(score)
        except Exception as e:
            # Fallback to neutral (0.5) if a row is completely corrupted
            sentiment_scores.append(0.5) 
            
    # 5. Append the engineered feature back to the DataFrame
    df['sentiment_score'] = sentiment_scores
    
    # 6. Save the upgraded schema back to SQLite
    print("\n💾 Saving updated schema back to SQLite database...")
    df.to_sql('customers', conn, if_exists='replace', index=False)
    conn.close()
    
    print("✅ NLP Processing Complete! The 'sentiment_score' feature is now live in the database.")

if __name__ == "__main__":
    process_nlp_features()