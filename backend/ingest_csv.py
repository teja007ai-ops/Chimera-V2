import pandas as pd
import sqlite3

# ── Point this at your actual CSV file ──────────────────────────────────────
CSV_PATH = r'D:\Project\chimera-v2\backend\data\your_file.csv'  # ← change this
DB_PATH  = r'D:\Project\chimera-v2\backend\chimera_v2.db'
# ────────────────────────────────────────────────────────────────────────────

df = pd.read_csv(CSV_PATH)

# Normalise column names to lowercase (matches train.py expectations)
df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]

conn = sqlite3.connect(DB_PATH)
df.to_sql('customers', conn, if_exists='replace', index=False)
conn.close()

print(f"✅ Ingested {len(df):,} rows into chimera_v2.db → customers table")
print(f"   Columns: {df.columns.tolist()}")