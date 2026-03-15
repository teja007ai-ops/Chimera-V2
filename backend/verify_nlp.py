from database import SessionLocal
from db_models import SupportTicket

def verify():
    db = SessionLocal()
    # Grab 5 tickets that have been successfully processed
    tickets = db.query(SupportTicket).filter(SupportTicket.sentiment != None).limit(5).all()
    
    print("\n--- CHIMERA V2: NLP ENRICHMENT RESULTS ---")
    for t in tickets:
        print(f"ID: {t.id} | Sentiment: {t.sentiment} ({t.confidence_score})")
        print(f"Text: {t.complaint_text[:60]}...\n")
        
    db.close()

if __name__ == "__main__":
    verify()