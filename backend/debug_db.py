import sqlite3
import json

conn = sqlite3.connect("chimera_v2.db")
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

cursor.execute("SELECT rowid, customer_id, churn_probability, status, retention_strategy FROM staged_customers LIMIT 5")
rows = cursor.fetchall()
for row in rows:
    print(dict(row))

cursor.execute("PRAGMA table_info(staged_customers)")
cols = cursor.fetchall()
print("\nSchema:")
for col in cols:
    print(dict(col))

conn.close()
