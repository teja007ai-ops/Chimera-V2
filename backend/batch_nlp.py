from database import SessionLocal
from db_models import SupportTicket
from nlp import sentiment_analyzer

def run_batch_sentiment():
    # 1. Open a secure database session
    db = SessionLocal()
    
    try:
        # 2. Query only the tickets that haven't been analyzed yet
        # Adjust 'SupportTicket.sentiment' and 'ticket_text' to match your exact class/column names
        unprocessed_tickets = db.query(SupportTicket).filter(SupportTicket.sentiment == None).all()
        
        if not unprocessed_tickets:
            print("Status: All tickets are already processed. No action needed.")
            return

        print(f"Found {len(unprocessed_tickets)} unprocessed tickets. Spinning up NLP pipeline...")
        
        # 3. Loop through and process each ticket
        success_count = 0
# Inside batch_nlp.py
        for ticket in unprocessed_tickets:
            try:
                # UPDATED: Use complaint_text instead of ticket_text
                if not ticket.complaint_text or not ticket.complaint_text.strip():
                    continue
                    
                # Run the text through the HuggingFace transformer
                result = sentiment_analyzer(ticket.complaint_text)[0]
                
                # Update the SQLAlchemy object directly
                ticket.sentiment = result['label']
                ticket.confidence_score = round(result['score'], 4)
                success_count += 1
                
            except Exception as e:
                print(f"Error processing ticket ID {ticket.id}: {e}")
                
        # 4. Commit the massive batch update to SQLite safely
        db.commit()
        print(f"Batch complete. Successfully enriched {success_count} tickets with sentiment data.")
        
    finally:
        # 5. Always close the connection
        db.close()

if __name__ == "__main__":
    run_batch_sentiment()