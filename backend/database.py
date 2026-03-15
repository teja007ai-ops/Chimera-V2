from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# 1. Define the database URL (SQLite file stored locally for the MVP)
SQLALCHEMY_DATABASE_URL = "sqlite:///./chimera_v2.db"

# 2. Create the Database Engine
# connect_args={"check_same_thread": False} is strictly required for SQLite in FastAPI 
# so multiple requests don't crash the single file.
engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)

# 3. Create a Session Local class
# Every time a request hits our API, this will spawn a temporary connection to the DB.
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# 4. Create the Base Class
# All of our future data tables (like Customer Profiles or Results) will inherit from this.
Base = declarative_base()

# Add this at the bottom of database.py

def get_db():
    """
    Creates a new database session for a request and closes it when the request is finished.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()