from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from transformers import pipeline

# 1. Initialize the modular router
router = APIRouter(
    prefix="/nlp",
    tags=["NLP Service"]
)

# 2. Load the pre-trained transformer model into memory
# We use DistilBERT: lightweight, fast, and optimized for English sentiment
try:
    sentiment_analyzer = pipeline(
        "sentiment-analysis", 
        model="distilbert-base-uncased-finetuned-sst-2-english"
    )
except Exception as e:
    print(f"Failed to load NLP model: {e}")

# 3. Define the strict data guardrail for incoming text
class TicketPayload(BaseModel):
    ticket_text: str

# 4. The core inference endpoint
@router.post("/analyze-sentiment")
async def analyze_ticket_sentiment(payload: TicketPayload):
    if not payload.ticket_text.strip():
        raise HTTPException(status_code=400, detail="Ticket text cannot be empty.")
        
    try:
        # Pass the unstructured text through the model
        result = sentiment_analyzer(payload.ticket_text)[0]
        
        return {
            "status": "success",
            "sentiment": result['label'],  # Usually 'POSITIVE' or 'NEGATIVE'
            "confidence_score": round(result['score'], 4),
            "text_preview": payload.ticket_text[:50] + "..."
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"NLP Processing Error: {str(e)}")