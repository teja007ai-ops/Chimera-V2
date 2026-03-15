import sqlite3
import pandas as pd
import os

def initialize_database(csv_path='chimera_master_dataset.csv', db_name='chimera_v2.db'):
    print(f"🚀 Booting up Chimera V2 Database Ingestion...")
    
    # 1. Check if the CSV exists
    if not os.path.exists(csv_path):
        print(f"❌ Error: Could not find {csv_path}. Run data_prep.py first.")
        return

    # 2. Load the Golden Record
    print(f"Loading {csv_path} into memory...")
    df = pd.read_csv(csv_path)

    # Clean up column names for SQL (replace spaces with underscores)
    df.columns = df.columns.str.replace(' ', '_').str.lower()
    
    # 3. Connect to SQLite (This creates the file if it doesn't exist)
    print(f"Connecting to SQLite database: {db_name}...")
    conn = sqlite3.connect(db_name)

    # 4. Ingest the Data
    # 'replace' ensures we don't duplicate data if you run this script twice
    table_name = 'customers'
    print(f"Pushing {len(df)} rows into the '{table_name}' table...")
    
    df.to_sql(table_name, conn, if_exists='replace', index=False)

    # 5. Validate the Insertion
    cursor = conn.cursor()
    cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
    row_count = cursor.fetchone()[0]
    
    print(f"✅ Ingestion Complete! {row_count} rows successfully written to the database.")
    
    conn.close()

if __name__ == "__main__":
    initialize_database()