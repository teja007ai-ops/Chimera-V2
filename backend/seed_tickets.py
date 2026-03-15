from database import SessionLocal
from db_models import SupportTicket

def seed_data():
    db = SessionLocal()
    
    # Create a dummy ticket for our high-risk customer
    dummy_ticket = SupportTicket(
        ticket_id="TKT-9999",
        customer_id="CUST-1004",
        complaint_text="I am incredibly frustrated! My calls keep dropping and your network outages are unacceptable. I am going to cancel my plan if this isn't fixed today."
    )
    
    db.add(dummy_ticket)
    db.commit()
    print("Success: Injected 1 highly negative support ticket for CUST-1004.")
    db.close()

if __name__ == "__main__":
    seed_data()