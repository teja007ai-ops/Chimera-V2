import sqlite3
import json

conn = sqlite3.connect("chimera_v2.db")
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

cursor.execute("SELECT features_json FROM staged_customers LIMIT 1")
row = cursor.fetchone()
if row:
    print(row['features_json'])
else:
    print("No rows found")
conn.close()