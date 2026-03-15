from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import os
from dotenv import load_dotenv
from langchain_community.utilities import SQLDatabase
from langchain_groq import ChatGroq
from langchain_community.agent_toolkits import create_sql_agent

# 1. Load the secret API key from the .env file
load_dotenv()

# 2. Initialize the modular router
router = APIRouter(
    prefix="/agent",
    tags=["Agentic Assistant"]
)

# 3. Connect LangChain directly to your SQLite database
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# REPLACE "chimera.db" WITH YOUR ACTUAL WEEK 1 DATABASE NAME
DB_PATH = os.path.join(BASE_DIR, "chimera_v2.db") 

db_url = f"sqlite:///{DB_PATH}" 
db = SQLDatabase.from_uri(db_url)

# 4. Initialize the Groq LLM Engine 
# We use the 70B model because it has the heavy reasoning power needed for flawless SQL syntax
llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0,
    api_key=os.getenv("GROQ_API_KEY")
)

# 5. Create the SQL Agent
# We use "tool-calling" so the LLM knows it has permission to execute queries
agent_executor = create_sql_agent(llm, db=db, agent_type="tool-calling", verbose=True)

# 6. Strict payload guardrail
class QueryPayload(BaseModel):
    question: str

# 7. The core conversational endpoint
@router.post("/chat")
async def chat_with_data(payload: QueryPayload):
    if not payload.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
        
    try:
        # Pass the human question to the Groq-powered Agent
        response = agent_executor.invoke({"input": payload.question})
        
        return {
            "status": "success",
            "question": payload.question,
            "answer": response["output"]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent Error: {str(e)}")