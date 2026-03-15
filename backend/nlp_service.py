# nlp_service.py
import os
import json
from groq import Groq

# Initialize client (ensure GROQ_API_KEY is in .env)
client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

# The categories we want to track
TICKET_CATEGORIES = ["billing", "technical", "cancellation", "customer_service", "network_outage", "hardware"]

def analyze_ticket_text(text: str) -> dict:
    """
    Analyzes raw support ticket text using Groq's llama-3.1-8b-instant.
    """
    if not text or len(text.strip()) == 0:
        return {"sentiment": "NEUTRAL", "confidence": 0.0, "category": "unknown"}

    # 1. Routing Engine Payload
    payload = {
        "model": "llama-3.1-8b-instant",
        "temperature": 0.0,
        "max_tokens": 100,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a routing engine. Output ONLY valid JSON. "
                    "Determine the sentiment (POSITIVE, NEGATIVE, or NEUTRAL) and "
                    f"the category from this list: {TICKET_CATEGORIES}. "
                    "Output keys: 'sentiment', 'category', 'confidence' (float 0-1)."
                )
            },
            {
                "role": "user",
                "content": f"Ticket Text: {text}"
            }
        ]
    }

    try:
        chat_completion = client.chat.completions.create(**payload)
        result = json.loads(chat_completion.choices[0].message.content)
        return {
            "sentiment": result.get("sentiment", "NEUTRAL"),
            "confidence": result.get("confidence", 0.95),
            "category": result.get("category", "unknown")
        }
    except Exception as e:
        print(f"[NLP ERROR] Groq Classification failed: {e}")
        return {"sentiment": "NEUTRAL", "confidence": 0.5, "category": "unknown"}