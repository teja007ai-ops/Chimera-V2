from database import engine
from sqlalchemy import text

def run_patch():
    with engine.connect() as conn:
        try:
            # Injecting the missing columns directly into the SQLite schema
            conn.execute(text("ALTER TABLE support_tickets ADD COLUMN sentiment VARCHAR;"))
            conn.execute(text("ALTER TABLE support_tickets ADD COLUMN confidence_score FLOAT;"))
            conn.commit()
            print("Success: Database schema safely patched!")
        except Exception as e:
            print(f"Error (columns might already exist): {e}")

if __name__ == "__main__":
    run_patch()