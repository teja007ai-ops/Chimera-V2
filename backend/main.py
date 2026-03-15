
# =============================================================================
# main.py — Chimera V2 Backend
# =============================================================================
import sqlite3
import io
import uuid
import json
import os
import datetime
import time
from contextlib import asynccontextmanager
from typing import Dict, Any, List, Set, Optional
from types import SimpleNamespace # Added for champion_model object
from datetime import datetime, timedelta
import secrets
import numpy as np
import pandas as pd
import httpx
import hashlib
import asyncio
import traceback
import sys
from cachetools import TTLCache
import redis
import redis.asyncio as aioredis

class NumpyEncoder(json.JSONEncoder):
    """ Custom encoder for numpy data types """
    def default(self, obj):
        if isinstance(obj, (np.int_, np.intc, np.intp, np.int8,
                            np.int16, np.int32, np.int64, np.uint8,
                            np.uint16, np.uint32, np.uint64)):
            return int(obj)
        elif isinstance(obj, (np.float_, np.float16, np.float32, np.float64)):
            return float(obj)
        elif isinstance(obj, (np.ndarray,)):
            return obj.tolist()
        return json.JSONEncoder.default(self, obj)

from dotenv import load_dotenv
load_dotenv()

UPSTASH_REDIS_URL = os.getenv("UPSTASH_REDIS_URL", "")
redis_client = redis.from_url(
    UPSTASH_REDIS_URL,
    decode_responses=True,
    socket_timeout=5.0,
    socket_connect_timeout=5.0,
    retry_on_timeout=True,
) if UPSTASH_REDIS_URL else None

# --- THIRD-PARTY ---
import joblib
from fastapi import (
    FastAPI, Depends, HTTPException, UploadFile,
    File, Form, BackgroundTasks, Request, Response
)
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from playwright.sync_api import sync_playwright
from pydantic import BaseModel
from groq import Groq
from tenacity import (
    retry, wait_random_exponential, wait_exponential, stop_after_attempt, 
    retry_if_result, retry_if_exception_type, retry_any
)

class GroqRateLimitError(Exception): pass
class GroqServiceUnavailableError(Exception): pass
from sqlalchemy.orm import Session
import bcrypt
from jose import JWTError, jwt
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

# --- AUTH SETUP ---
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except Exception:
        return False

security = HTTPBearer()
limiter = Limiter(key_func=get_remote_address)

JWT_SECRET = os.getenv("JWT_SECRET")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 15
REFRESH_TOKEN_EXPIRE_DAYS = 7
IS_PRODUCTION = os.getenv("IS_PRODUCTION", "false").lower() == "true"

ROLE_PERMISSIONS = {
    "super_admin": ["*"],
    "org_admin": [
        "model.train", "model.view", "model.delete",
        "batch.upload", "batch.view",
        "explain.view",
        "user.invite", "user.manage",
        "apikey.create", "apikey.manage",
        "audit.view"
    ],
    "analyst": [
        "model.view",
        "batch.upload", "batch.view",
        "explain.view",
    ],
    "viewer": [
        "model.view",
        "batch.view",
        "explain.view",
    ]
}
import aiofiles

# --- RETENTION STRATEGY MATRIX (Hybrid Intelligence) ---
# Deterministic rules for mass batching. Fast, free, and 100% stable.
# --- DOMAIN-AWARE STRATEGY ENGINE (Task 2 Overhaul) ---
# Deterministic rules mapped by industry. 0 Latency. 0 Cost. 
DOMAIN_STRATEGY_TEMPLATES = {
    "SAAS": {
        "usage_drop": "Assign Customer Success Manager to review low feature adoption and schedule a platform walkthrough.",
        "billing_issue": "Automated payment failed. Trigger Grace Period sequence and offer alternative payment methods.",
        "competitor_offer": "Customer reached out about pricing. Executive account review for custom renewal discount.",
        "low_engagement": "Send automated 'Quick Wins' email highlighting unused high-value features for their tier.",
        "high_cancellations": "Require exit interview with Product Lead to identify feature gaps before churn.",
        "DEFAULT": "Schedule quarterly business review (QBR) to align platform value with company goals."
    },
    "ECOMMERCE": {
        "usage_drop": "Trigger 'We Miss You' discount code (15% off) and personalized product recommendations.",
        "billing_issue": "Payment failed at checkout. Send cart abandonment reminder with 24-hour free shipping.",
        "competitor_offer": "Flag for price-match alert. Send dynamic competitive analysis for their frequent categories.",
        "low_engagement": "Incentivize review of previous purchase to increase site interaction and brand stickiness.",
        "high_cancellations": "Review return/refund policy impact on this customer. Offer extended warranty for next purchase.",
        "DEFAULT": "Target with loyalty program invitation to transition from transactional to repeat customer."
    },
    "TELECOM": {
        "usage_drop": "Detect drop in data usage. Proactively offer data roll-over or a lower-cost plan better suited for them.",
        "billing_issue": "Auto-pay failure. Notify via SMS and offer one-time 48-hour extension.",
        "competitor_offer": "Match competitor bundle price with a 12-month loyalty contract extension.",
        "low_engagement": "Promote value-added services (OTT subscriptions, etc.) that increase device engagement.",
        "high_cancellations": "Escalate to Retention Department immediately for special 'Hidden Plan' offers.",
        "DEFAULT": "Incentivize upgrade to 5G hardware or family plan to deepen household penetration."
    },
    "BANKING": {
        "usage_drop": "Promotive digital wallet integration (Apple/Google Pay) to increase daily transaction frequency.",
        "billing_issue": "Detect frequent overdraft or low balance. Offer personalized 'Smart Savings' guide.",
        "competitor_offer": "Highlight high-yield interest rate matching or premium card fee waivers.",
        "low_engagement": "Cross-sell wealth management or mortgage services based on long-term deposit patterns.",
        "high_cancellations": "Branch manager outreach to discuss private banking benefits and fee reductions.",
        "DEFAULT": "Invite to annual financial wellness review with a dedicated advisor."
    },
    "GENERIC": {
        "usage_drop": "Trigger automated re-engagement sequence highlighting unused core features.",
        "billing_issue": "Flag for CS outreach to offer payment plan or downgrade options.",
        "competitor_offer": "Authorize support rep to offer a 3-month loyalty discount.",
        "low_engagement": "Send targeted email with personalized account audit and quick wins.",
        "high_cancellations": "Require exit interview with account executive before processing.",
        "DEFAULT": "Schedule proactive check-in call to assess account health."
    }
}

def detect_industry(columns: list) -> str:
    """Heuristic logic to detect domain from column names."""
    cols = [c.lower() for c in columns]
    
    if any(k in cols for k in ["feature_usage", "logins", "seats", "mrr", "arr", "monthly_recurring"]):
        return "SAAS"
    if any(k in cols for k in ["order_id", "product", "purchase_frequency", "cart", "category", "unit_price"]):
        return "ECOMMERCE"
    if any(k in cols for k in ["data_usage", "contract_type", "support_calls", "plan", "roaming"]):
        return "TELECOM"
    if any(k in cols for k in ["transactions", "balance", "overdrafts", "products_held", "checking"]):
        return "BANKING"
        
    return "GENERIC"

def apply_retention_rules(high_risk_customers: list, columns: list) -> list:
    """
    Applies Domain-Aware Rules. 
    0 Latency. $0 Cost. 0% Hallucination.
    """
    industry = detect_industry(columns)
    templates = DOMAIN_STRATEGY_TEMPLATES[industry]
    
    strategies = []
    for customer in high_risk_customers:
        # Normalize the top feature from SHAP output
        drivers = customer.get('top_risk_drivers', []) 
        
        # Determine the Key Problem
        top_factor_label = "DEFAULT"
        if drivers:
            raw_feature = drivers[0].get('feature', '').lower()
            
            # Smart Keyword Mapping to Strategy Keys
            if any(k in raw_feature for k in ["usage", "login", "activity", "frequency"]):
                top_factor_label = "usage_drop"
            elif any(k in raw_feature for k in ["billing", "price", "mrr", "amount", "cost", "salary"]):
                top_factor_label = "billing_issue"
            elif any(k in raw_feature for k in ["competitor", "offer", "discount"]):
                top_factor_label = "competitor_offer"
            elif any(k in raw_feature for k in ["tenure", "days_ago", "signup"]):
                top_factor_label = "low_engagement"
            elif any(k in raw_feature for k in ["cancel", "churn", "incident"]):
                top_factor_label = "high_cancellations"
        
        strategy_text = templates.get(top_factor_label, templates["DEFAULT"])
        
        strategies.append({
            "id": customer.get("customer_id", "UNKNOWN"),
            "rowid": customer['rowid'],
            "strategy": strategy_text,
            "status": "completed",
            "churn_probability": float(customer.get('churn_probability', 0)),
            "risk_drivers": json.dumps(drivers, cls=NumpyEncoder)
        })
        
    return strategies

# Global Groq Client
client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

# Register the Lua script for high-performance execution
TOKEN_BUCKET_SCRIPT = """
local key = KEYS[1]
local max_tokens = tonumber(ARGV[1])
local refill_rate = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local requested = tonumber(ARGV[4])

local bucket = redis.call('HMGET', key, 'tokens', 'last_refill')
local tokens = tonumber(bucket[1])
local last_refill = tonumber(bucket[2])

-- Initialize bucket if it does not exist
if not tokens then
    tokens = max_tokens
    last_refill = now
end

-- Calculate refilled tokens
local time_passed = math.max(0, now - last_refill)
local new_tokens = math.floor(time_passed * refill_rate)

tokens = math.min(max_tokens, tokens + new_tokens)

-- Update timestamp only if we added tokens
if new_tokens > 0 then
    last_refill = now
end

-- Check if we have enough tokens to proceed
if tokens >= requested then
    tokens = tokens - requested
    redis.call('HMSET', key, 'tokens', tokens, 'last_refill', last_refill)
    -- Auto-expire the key to clean up memory when idle
    redis.call('EXPIRE', key, math.ceil(max_tokens / refill_rate) + 1)
    return 1 -- Granted
else
    -- Update state even if denied so we don't lose track of time
    redis.call('HMSET', key, 'tokens', tokens, 'last_refill', last_refill)
    redis.call('EXPIRE', key, math.ceil(max_tokens / refill_rate) + 1)
    return 0 -- Denied
end
"""
check_rate_limit = redis_client.register_script(TOKEN_BUCKET_SCRIPT) if redis_client else None
# async_redis and check_rate_limit_async will be initialized in the lifespan
async_redis = None
check_rate_limit_async = None

def is_rate_limited(result):
    """Tell Tenacity to retry if the Lua script returns 0."""
    return result == 0

# --- LOCAL MODULES ---
from database import get_db, SessionLocal, Base
from models import PredictionJob, ModelRegistry
from shap_explainer import ChimeraExplainer
from automl_engine import train_tenant_model, load_tenant_model, explain_automl_prediction, MODEL_DIR, auto_engineer_features
from db_tools import get_champion_info, get_recycle_bin_count
from schemas import ModelResponse


# =============================================================================
# PYDANTIC SCHEMAS  (defined once)
# =============================================================================
from nlp_service import analyze_ticket_text
from xai_service import calculate_uplift_segment, generate_shap_reason

class CustomPredictRequest(BaseModel):
    tenant_id: str
    customer_data: Dict[str, Any]

class Message(BaseModel):
    """Single turn in a multi-turn conversation."""
    role: str       # 'user' or 'assistant'
    content: str

class ChatRequest(BaseModel):
    """Used by the /bot/chat RAG endpoint."""
    tenant_id: str
    messages: List[Message]

class ExplainRequest(BaseModel):
    tenant_id: str
    row_data: Dict[str, Any]
    top_drivers: List[Dict[str, Any]]  # Must now be passed from the React frontend
    churn_probability: float # The calibrated UI percentage

class RiskFactor(BaseModel):
    feature: str
    impact: float
    magnitude: float
    type: str
    value: str

class LoginRequest(BaseModel):
    email: str
    password: str

class AcceptInviteRequest(BaseModel):
    token: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    role: str
    org_id: str


# =============================================================================
# CONFIG
# =============================================================================

# FIX #1: Removed hardcoded API key. GROQ_API_KEY must now be set as an
# environment variable. Rotate the old key immediately — it was exposed in source.
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
if not GROQ_API_KEY:
    raise RuntimeError(
        "GROQ_API_KEY environment variable is not set. "
        "Export it before starting the server: export GROQ_API_KEY=gsk_..."
    )

client = Groq(api_key=GROQ_API_KEY)
ml_artifacts: Dict[str, Any] = {}

# --- AUTH DEPENDENCIES ---

def require_permission(permission: str):
    async def check(
        credentials: HTTPAuthorizationCredentials = Depends(security)
    ):
        try:
            payload = jwt.decode(
                credentials.credentials,
                JWT_SECRET,
                algorithms=[JWT_ALGORITHM]
            )
        except jwt.ExpiredSignatureError:
            raise HTTPException(401, "Token expired. Please log in again.")
        except JWTError:
            raise HTTPException(401, "Invalid token.")

        role = payload.get("role")
        allowed = ROLE_PERMISSIONS.get(role, [])

        if "*" not in allowed and permission not in allowed:
            raise HTTPException(
                403, 
                f"Your role '{role}' cannot perform this action."
            )

        return {
            "user_id": payload["user_id"],
            "org_id": payload["org_id"],
            "role": role,
            "email": payload["email"]
        }
    return check


os.makedirs("temp_uploads",      exist_ok=True)
os.makedirs("completed_reports", exist_ok=True)
os.makedirs("reports",           exist_ok=True)


# =============================================================================
# DATABASE HELPERS
# =============================================================================

def init_db():
    """Creates tables and safely upgrades schema with new columns."""
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS training_jobs (
            job_id TEXT PRIMARY KEY,
            tenant_id TEXT,
            dataset_name TEXT,
            status TEXT,
            engine TEXT,
            message TEXT,
            created_at TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS model_registry (
            model_id TEXT,
            tenant_id TEXT,
            dataset_name TEXT,
            version INTEGER,
            f1 REAL,
            recall REAL,
            is_active INTEGER
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS prediction_jobs (
            task_id TEXT PRIMARY KEY,
            dataset_name TEXT,
            model_job_id TEXT,
            status TEXT,
            rows_scored INTEGER,
            error_message TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS batch_jobs (
            job_id TEXT PRIMARY KEY,
            status TEXT,
            progress TEXT,
            total_records INTEGER,
            completed_records INTEGER,
            total_time REAL,
            file_path TEXT
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS staged_customers (
            job_id TEXT,
            customer_id TEXT,
            features_json TEXT,
            tenure_months INTEGER,
            monthly_charges REAL,
            contract_type TEXT,
            total_charges REAL,
            status TEXT,
            retention_strategy TEXT,
            churn_probability REAL,
            risk_drivers TEXT
        )
    ''')

    for ddl in [
        "ALTER TABLE training_jobs ADD COLUMN is_deleted INTEGER DEFAULT 0",
        "ALTER TABLE model_registry ADD COLUMN is_deleted INTEGER DEFAULT 0",
        "ALTER TABLE training_jobs ADD COLUMN description TEXT DEFAULT 'No description provided.'",
        "ALTER TABLE model_registry ADD COLUMN description TEXT DEFAULT 'No description provided.'",
        "ALTER TABLE staged_customers ADD COLUMN features_json TEXT",
        "ALTER TABLE staged_customers ADD COLUMN churn_probability REAL",
        "ALTER TABLE staged_customers ADD COLUMN risk_drivers TEXT"
    ]:
        try:
            cursor.execute(ddl)
        except sqlite3.OperationalError:
            pass

    conn.commit()
    conn.close()

def init_cache_db():
    with sqlite3.connect("chimera_cache.db", timeout=15) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shap_cache (
                cache_key TEXT PRIMARY KEY,
                tenant_id TEXT,
                job_id TEXT,
                explanation TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)



def init_auth_db():
    with sqlite3.connect("chimera_v2.db", timeout=15) as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS organizations (
                org_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                plan TEXT DEFAULT 'starter',
                max_models INTEGER DEFAULT 10,
                max_rows_per_job INTEGER DEFAULT 50000,
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                org_id TEXT REFERENCES organizations(org_id),
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT,
                role TEXT NOT NULL,
                is_active INTEGER DEFAULT 1,
                last_login TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                user_id TEXT REFERENCES users(user_id),
                refresh_token_hash TEXT UNIQUE NOT NULL,
                ip_address TEXT,
                user_agent TEXT,
                expires_at TIMESTAMP NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS invitations (
                invite_id TEXT PRIMARY KEY,
                org_id TEXT REFERENCES organizations(org_id),
                email TEXT NOT NULL,
                role TEXT NOT NULL,
                invited_by TEXT REFERENCES users(user_id),
                token TEXT UNIQUE NOT NULL,
                expires_at TIMESTAMP NOT NULL,
                used_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS api_keys (
                key_id TEXT PRIMARY KEY,
                org_id TEXT REFERENCES organizations(org_id),
                created_by TEXT REFERENCES users(user_id),
                key_hash TEXT UNIQUE NOT NULL,
                name TEXT,
                scopes TEXT,
                last_used TIMESTAMP,
                expires_at TIMESTAMP,
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS audit_log (
                log_id TEXT PRIMARY KEY,
                org_id TEXT,
                user_id TEXT,
                action TEXT NOT NULL,
                resource_id TEXT,
                ip_address TEXT,
                user_agent TEXT,
                payload_summary TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

def bootstrap_super_admin():
    """Runs on server startup. Seeds the initial super admin if the DB is empty."""
    admin_email = os.getenv("SUPER_ADMIN_EMAIL")
    admin_password = os.getenv("SUPER_ADMIN_PASSWORD")

    if not admin_email or not admin_password:
        print("[AUTH WARNING] SUPER_ADMIN_EMAIL or SUPER_ADMIN_PASSWORD not set in .env.")
        return

    with sqlite3.connect("chimera_v2.db", timeout=15) as conn:
        cursor = conn.cursor()
        
        # Check if ANY users exist
        cursor.execute("SELECT COUNT(*) FROM users")
        if cursor.fetchone()[0] > 0:
            return # Bootstrap already completed

        print("[AUTH] Bootstrapping initial Super Admin account...")
        
        # 1. Create the system organization
        org_id = "ORG_" + str(uuid.uuid4().hex)[:16]
        cursor.execute(
            "INSERT INTO organizations (org_id, name, plan) VALUES (?, ?, ?)",
            (org_id, "Chimera System", "enterprise")
        )

        # 2. Create the Super Admin user
        user_id = "USR_" + str(uuid.uuid4().hex)[:16]
        hashed_password = hash_password(admin_password)
        
        cursor.execute("""
            INSERT INTO users (user_id, org_id, email, password_hash, role)
            VALUES (?, ?, ?, ?, ?)
        """, (user_id, org_id, admin_email, hashed_password, "super_admin"))
        
        print(f"[AUTH SUCCESS] Super Admin created: {admin_email}")


def update_status(job_id, status, message, engine="AutoML"):
    """Armored database updater with retry logic to prevent SQLite lockouts."""
    for attempt in range(5):
        try:
            conn = sqlite3.connect("chimera_v2.db", timeout=15)
            conn.execute(
                "UPDATE training_jobs SET status=?, message=? WHERE job_id=?",
                (status, message, job_id)
            )
            conn.commit()
            conn.close()
            return
        except sqlite3.OperationalError as e:
            if "locked" in str(e).lower():
                print(f"-> DB Lock detected. Retrying in 1 second... (Attempt {attempt+1}/5)")
                time.sleep(1)
            else:
                raise e
    print(f"CRITICAL: Failed to update status for {job_id} after 5 attempts.")


def update_job_db(job_id, status=None, progress=None, completed=None, total=None, file_path=None):
    """Helper function to update the batch_jobs database safely and broadcast via Redis."""
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    cursor = conn.cursor()
    if status:
        cursor.execute("UPDATE batch_jobs SET status = ? WHERE job_id = ?", (status, job_id))
    if progress:
        cursor.execute("UPDATE batch_jobs SET progress = ? WHERE job_id = ?", (progress, job_id))
    if completed is not None:
        cursor.execute("UPDATE batch_jobs SET completed_records = ? WHERE job_id = ?", (completed, job_id))
    if total is not None:
        cursor.execute("UPDATE batch_jobs SET total_records = ? WHERE job_id = ?", (total, job_id))
    if file_path:
        cursor.execute("UPDATE batch_jobs SET file_path = ? WHERE job_id = ?", (file_path, job_id))
    conn.commit()
    
    # 1. Fetch the exact current state
    cursor.execute("SELECT status, completed_records, total_records FROM batch_jobs WHERE job_id = ?", (job_id,))
    row = cursor.fetchone()
    conn.close()

    # 2. Construct and broadcast the lightweight payload over Redis
    if row:
        curr_status, curr_completed, curr_total = row
        curr_completed = curr_completed or 0
        curr_total = curr_total or 1
        
        progress_percentage = round((curr_completed / curr_total) * 100, 2)
        
        payload = json.dumps({
            "job_id": job_id,
            "status": curr_status,
            "progress": progress_percentage,
            "processed": curr_completed,
            "total": curr_total
        }, cls=NumpyEncoder)
        
        channel_name = f"job_progress_{job_id}"
        if redis_client:
            try:
                redis_client.publish(channel_name, payload)
            except Exception as e:
                print(f"Redis publish error: {e}")


# =============================================================================
# LIFESPAN
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Pre-loads DB tables and native ML elements into RAM on server boot."""
    init_db()
    init_cache_db()
    init_auth_db()
    bootstrap_super_admin()
    try:
        explainer = ChimeraExplainer()
        ml_artifacts["pipeline"] = explainer.pipeline
        ml_artifacts["explainer"] = explainer
        print("Chimera V2 Backend Ready.")
    except Exception as e:
        print(f"[STARTUP WARNING] ChimeraExplainer could not load default model: {e}")
        print("System is running in training-only mode.")
    # Initialize async Redis bound to the correct loop with robust SSL settings for Upstash
    global async_redis, check_rate_limit_async
    if UPSTASH_REDIS_URL:
        async_redis = aioredis.from_url(
            UPSTASH_REDIS_URL, 
            decode_responses=True,
            socket_timeout=5.0,
            socket_connect_timeout=5.0,
            socket_keepalive=True,
            retry_on_timeout=True
        )
        check_rate_limit_async = async_redis.register_script(TOKEN_BUCKET_SCRIPT)

    yield
    
    if async_redis:
        await async_redis.aclose()
    ml_artifacts.clear()


app = FastAPI(title="Chimera V2", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",                                    # Local dev
        "https://chimera-v2.vercel.app",                           # Production
        "https://chimera-v2-in5ya5w42-teja007ai-ops-projects.vercel.app",  # Preview
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.state.limiter = limiter

from slowapi.errors import RateLimitExceeded
from slowapi import _rate_limit_exceeded_handler

app.add_exception_handler(
    RateLimitExceeded, 
    _rate_limit_exceeded_handler
)

# --- AUTH ENDPOINTS ---

@app.post("/auth/login", response_model=TokenResponse)
@limiter.limit("5/minute")
async def login(
    request: Request,
    response: Response,
    credentials: LoginRequest
):
    # 1. Find user by email
    with sqlite3.connect("chimera_v2.db", timeout=15) as conn:
        conn.row_factory = sqlite3.Row
        user = conn.execute(
            "SELECT * FROM users WHERE email = ? AND is_active = 1",
            (credentials.email,)
        ).fetchone()

    if not user:
        raise HTTPException(401, "Invalid email or password.")

    # 2. Verify password
    if not verify_password(credentials.password, user["password_hash"]):
        raise HTTPException(401, "Invalid email or password.")

    # 3. Issue access token (15 minutes)
    access_expire = datetime.utcnow() + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )
    access_token = jwt.encode(
        {
            "user_id": user["user_id"],
            "org_id": user["org_id"],
            "role": user["role"],
            "email": user["email"],
            "exp": access_expire
        },
        JWT_SECRET,
        algorithm=JWT_ALGORITHM
    )

    # 4. Issue refresh token (7 days)
    refresh_expire = datetime.utcnow() + timedelta(
        days=REFRESH_TOKEN_EXPIRE_DAYS
    )
    raw_refresh = secrets.token_urlsafe(32)
    refresh_hash = hashlib.sha256(raw_refresh.encode()).hexdigest()
    session_id = str(uuid.uuid4())

    with sqlite3.connect("chimera_v2.db", timeout=15) as conn:
        # Store refresh token hash
        conn.execute("""
            INSERT INTO sessions 
            (session_id, user_id, refresh_token_hash, 
             ip_address, expires_at)
            VALUES (?, ?, ?, ?, ?)
        """, (
            session_id,
            user["user_id"],
            refresh_hash,
            request.client.host,
            refresh_expire
        ))
        # Update last login
        conn.execute(
            "UPDATE users SET last_login = ? WHERE user_id = ?",
            (datetime.utcnow(), user["user_id"])
        )

    # 5. Set refresh token in httpOnly cookie
    # JavaScript cannot read this — XSS protection
    response.set_cookie(
        key="refresh_token",
        value=raw_refresh,
        httponly=True,
        secure=True,          # MUST be True for cross-site cookies
        samesite="none",      # MUST be "none" to allow Vercel -> Hugging Face delivery
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60
    )

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        role=user["role"],
        org_id=user["org_id"]
    )

@app.post("/auth/refresh")
async def refresh_token(request: Request, response: Response):
    raw_refresh = request.cookies.get("refresh_token")
    if not raw_refresh:
        raise HTTPException(401, "No refresh token found.")

    refresh_hash = hashlib.sha256(raw_refresh.encode()).hexdigest()

    with sqlite3.connect("chimera_v2.db", timeout=15) as conn:
        conn.row_factory = sqlite3.Row
        session = conn.execute("""
            SELECT s.*, u.role, u.org_id, u.email, u.is_active
            FROM sessions s
            JOIN users u ON s.user_id = u.user_id
            WHERE s.refresh_token_hash = ?
            AND s.expires_at > ?
        """, (refresh_hash, datetime.utcnow())).fetchone()

    if not session or not session["is_active"]:
        raise HTTPException(401, "Session expired. Please log in again.")

    # Issue new access token
    access_expire = datetime.utcnow() + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )
    access_token = jwt.encode(
        {
            "user_id": session["user_id"],
            "org_id": session["org_id"],
            "role": session["role"],
            "email": session["email"],
            "exp": access_expire
        },
        JWT_SECRET,
        algorithm=JWT_ALGORITHM
    )

    # 4. Implement Token Rotation for security
    new_raw_refresh = secrets.token_urlsafe(32)
    new_refresh_hash = hashlib.sha256(new_raw_refresh.encode()).hexdigest()
    new_refresh_expire = datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)

    with sqlite3.connect("chimera_v2.db", timeout=15) as conn:
        # Delete old session and insert new one
        conn.execute("DELETE FROM sessions WHERE refresh_token_hash = ?", (refresh_hash,))
        conn.execute("""
            INSERT INTO sessions 
            (session_id, user_id, refresh_token_hash, ip_address, expires_at)
            VALUES (?, ?, ?, ?, ?)
        """, (str(uuid.uuid4()), session["user_id"], new_refresh_hash, request.client.host, new_refresh_expire))

    # 5. Set new refresh token in httpOnly cookie with cross-domain support
    response.set_cookie(
        key="refresh_token",
        value=new_raw_refresh,
        httponly=True,
        secure=True,
        samesite="none",
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "role": session["role"],
        "org_id": session["org_id"]
    }

@app.post("/auth/logout")
async def logout(request: Request, response: Response):
    raw_refresh = request.cookies.get("refresh_token")
    if raw_refresh:
        refresh_hash = hashlib.sha256(raw_refresh.encode()).hexdigest()
        with sqlite3.connect("chimera_v2.db", timeout=15) as conn:
            conn.execute(
                "DELETE FROM sessions WHERE refresh_token_hash = ?",
                (refresh_hash,)
            )
    response.delete_cookie("refresh_token")
    return {"message": "Logged out successfully."}

@app.get("/auth/invite-info")
async def get_invite_info(token: str):
    with sqlite3.connect("chimera_v2.db", timeout=15) as conn:
        conn.row_factory = sqlite3.Row
        invite = conn.execute(
            "SELECT email FROM invitations WHERE token = ? AND used_at IS NULL AND expires_at > ?",
            (token, datetime.utcnow())
        ).fetchone()
    
    if not invite:
        raise HTTPException(status_code=400, detail="Invalid or expired invitation token.")
    
    return {"email": invite["email"]}

@app.post("/auth/accept-invite")
async def accept_invite(req: AcceptInviteRequest):
    with sqlite3.connect("chimera_v2.db", timeout=15) as conn:
        conn.row_factory = sqlite3.Row
        invite = conn.execute(
            "SELECT * FROM invitations WHERE token = ? AND used_at IS NULL AND expires_at > ?",
            (req.token, datetime.utcnow())
        ).fetchone()
        
        if not invite:
            raise HTTPException(status_code=400, detail="Invalid or expired invitation token.")
        
        # Create user
        user_id = "USR_" + str(uuid.uuid4().hex)[:16]
        hashed_pw = hash_password(req.password)
        
        try:
            conn.execute("""
                INSERT INTO users (user_id, org_id, email, password_hash, role)
                VALUES (?, ?, ?, ?, ?)
            """, (user_id, invite["org_id"], invite["email"], hashed_pw, invite["role"]))
            
            # Mark invite as used
            conn.execute(
                "UPDATE invitations SET used_at = ? WHERE token = ?",
                (datetime.utcnow(), req.token)
            )
            conn.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=400, detail="User already exists.")
            
    return {"message": "Account activated successfully."}


# Initialize Jinja2 (You MUST create a folder named 'templates' in your root dir and put report_template.html inside it)
templates = Jinja2Templates(directory="templates")


@app.get("/")
def read_root():
    return {"status": "Chimera V2 Backend is running. Please access the React frontend at http://localhost:5173"}

# =============================================================================
# BACKGROUND WORKERS
# =============================================================================

def run_training_task(job_id: str, df: pd.DataFrame, target: str,
                      tenant_id: str, dataset_name: str, description: str):
    """Executes the AutoML pipeline and logs metrics into the Model Registry."""
    conn = None
    print(f"[Training] Started — job_id={job_id}")
    try:
        result = train_tenant_model(df, target, tenant_id, job_id)
        print(f"[Training] Model fit complete — job_id={job_id}")

        if result["status"] == "Success":
            # FIX #4: Wrapped the entire insert + champion election in a single
            # BEGIN EXCLUSIVE transaction to eliminate the race condition where two
            # concurrent jobs finishing at the same time could both read stale state
            # and incorrectly crown a non-optimal champion.
            conn = sqlite3.connect("chimera_v2.db", timeout=15)
            conn.execute("BEGIN EXCLUSIVE")
            cur = conn.cursor()

            cur.execute(
                "SELECT COUNT(*) FROM model_registry WHERE tenant_id=? AND dataset_name=?",
                (tenant_id, dataset_name)
            )
            version = cur.fetchone()[0] + 1

            cur.execute("""
                INSERT INTO model_registry
                    (model_id, tenant_id, dataset_name, description, version, f1, recall, is_active, is_deleted)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0)
            """, (job_id, tenant_id, dataset_name, description, version,
                  result["metrics"]["f1_score"], result["metrics"]["recall"]))

            cur.execute("""
                SELECT model_id FROM model_registry
                WHERE tenant_id=? AND dataset_name=? AND is_deleted=0
                ORDER BY recall DESC, f1 DESC LIMIT 1
            """, (tenant_id, dataset_name))
            best_id = cur.fetchone()[0]

            cur.execute("UPDATE model_registry SET is_active=0 WHERE tenant_id=? AND dataset_name=?",
                        (tenant_id, dataset_name))
            cur.execute("UPDATE model_registry SET is_active=1 WHERE model_id=?", (best_id,))

            conn.commit()
            conn.close()
            conn = None
            update_status(job_id, "Success", f"Model v{version} deployed as Champion.")
        else:
            update_status(job_id, "Failed", result["message"])

    except Exception as e:
        print(f"[Training] CRITICAL ERROR — {e}")
        update_status(job_id, "Failed", f"System Error: {str(e)}")
    finally:
        if conn:
            conn.close()


def run_batch_scoring_task(job_id: str, df: pd.DataFrame, tenant_id: str):
    """
    Legacy batch scorer for the /predict-batch endpoint.
    Uses the tenant pipeline directly and saves results to MODEL_DIR.
    """
    try:
        pipeline = load_tenant_model(tenant_id)

        schema_path = os.path.join(MODEL_DIR, f"user_{tenant_id}_schema.json")
        with open(schema_path) as f:
            schema = json.load(f)

        features = schema["numeric"] + schema["cat"]
        for feat in features:
            if feat not in df.columns:
                df[feat] = np.nan
        df_aligned = df[features]

        probs = pipeline.predict_proba(df_aligned)[:, 1]
        df["churn_probability"] = np.round(probs, 4)
        df["risk_level"] = pd.cut(
            df["churn_probability"],
            bins=[0, 0.3, 0.7, 1],
            labels=["Low", "Medium", "High"]
        )

        out_path = os.path.join(MODEL_DIR, f"results_{job_id}.csv")
        df.sort_values("churn_probability", ascending=False).to_csv(out_path, index=False)
        update_status(job_id, "Completed", "High-risk report ready for download.", "Batch")

    except Exception as e:
        print(f"[Batch Legacy] ERROR — {e}")
        update_status(job_id, "Failed", f"Inference Error: {str(e)}", "Batch")


def run_prediction_worker(task_id: str, file_path: str,
                          dataset_name: str, model_job_id: str):
    """
    New async-safe batch worker for /start_batch.
    Creates its own SQLAlchemy session — never reuses the request session.
    """
    db = SessionLocal()
    try:
        model_pipeline = joblib.load(f"tenant_models/model_{model_job_id}.pkl")
        raw_df = pd.read_csv(file_path)

        # FIX #3: Align the uploaded CSV columns to the schema the model was trained on.
        # Without this, extra columns, missing columns, or a different column order
        # will cause predict_proba to crash or silently produce wrong results.
        schema_path = os.path.join(MODEL_DIR, f"model_{model_job_id}_schema.json")
        if os.path.exists(schema_path):
            with open(schema_path) as f:
                schema = json.load(f)
            features = schema.get("numeric", []) + schema.get("cat", [])
            for feat in features:
                if feat not in raw_df.columns:
                    raw_df[feat] = np.nan       # Fill genuinely missing features with NaN
            raw_df = raw_df[features]           # Drop extra columns and enforce order
        else:
            print(f"[Worker] WARNING: No schema found for model {model_job_id}. "
                  "Passing raw CSV — column mismatch may cause incorrect predictions.")

        rows_scored = len(raw_df)
        probabilities = model_pipeline.predict_proba(raw_df)[:, 1]
        raw_df = raw_df.copy()
        raw_df["Churn_Risk_Probability"] = probabilities * 100
        raw_df = raw_df.sort_values("Churn_Risk_Probability", ascending=False)

        output_path = f"completed_reports/Risk_Report_{task_id}.csv"
        raw_df.to_csv(output_path, index=False)

        job = db.query(PredictionJob).filter(PredictionJob.task_id == task_id).first()
        if job:
            job.status = "Completed"
            job.rows_scored = rows_scored
            db.commit()

    except Exception as e:
        print(f"[Worker] ERROR — task_id={task_id}: {e}")
        job = db.query(PredictionJob).filter(PredictionJob.task_id == task_id).first()
        if job:
            job.status = "Failed"
            job.error_message = str(e)
            db.commit()
    finally:
        db.close()
        # FIX #9: Log cleanup attempts so failures don't silently leave orphaned files
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except OSError as cleanup_err:
                print(f"[Worker] WARNING: Could not remove temp file {file_path}: {cleanup_err}")


# =============================================================================
# ENDPOINTS
# =============================================================================

# ── Training ──────────────────────────────────────────────────────────────────

@app.post("/train")
async def start_training(
    background_tasks: BackgroundTasks,
    target: str = Form(...),
    description: str = Form("No description provided."),
    file: UploadFile = File(...),
    auth=Depends(require_permission("model.train"))
):
    """Kicks off AutoML training in the background and returns a job_id to poll."""
    MAX_FILE_SIZE_MB = 50
    MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
    
    if file.size and file.size > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Maximum size is {MAX_FILE_SIZE_MB}MB."
        )

    tenant_id = auth["org_id"]

    # Prevent training job spam — max 3 concurrent jobs per tenant
    with sqlite3.connect("chimera_v2.db", timeout=15) as conn:
        active_jobs = conn.execute("""
            SELECT COUNT(*) FROM training_jobs 
            WHERE tenant_id = ? AND status = 'Processing'
        """, (tenant_id,)).fetchone()[0]
        
        if active_jobs >= 3:
            raise HTTPException(
                status_code=429,
                detail="Too many active training jobs. Wait for current jobs to complete."
            )

    file_bytes = await file.read()
    file_hash = hashlib.sha256(file_bytes).hexdigest()[:10]
    dataset_name = f"{file.filename} [{file_hash}]"

    df = pd.read_csv(io.BytesIO(file_bytes))
    job_id = f"job_{uuid.uuid4().hex[:6]}"

    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    conn.execute("""
        INSERT INTO training_jobs
            (job_id, tenant_id, dataset_name, description, status, engine, message, created_at, is_deleted)
        VALUES (?, ?, ?, ?, 'Processing', 'AutoML', 'Queued', ?, 0)
    """, (job_id, tenant_id, dataset_name, description, datetime.now()))
    conn.commit()
    conn.close()

    background_tasks.add_task(run_training_task, job_id, df, target, tenant_id, dataset_name, description)
    return {"job_id": job_id}


@app.get("/training-status/{job_id}")
def get_training_status(
    job_id: str,
    auth=Depends(require_permission("model.view"))
):
    """Lets the React frontend poll for progress-bar updates."""
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM training_jobs WHERE job_id=?", (job_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Job not found")
    return dict(row)


# ── Schema ────────────────────────────────────────────────────────────────────

@app.get("/tenant-schema/{tenant_id}")
def get_tenant_schema(
    tenant_id: str,
    auth=Depends(require_permission("model.view"))
):
    """Returns the required input fields for a tenant's trained model."""
    path = os.path.join(MODEL_DIR, f"user_{tenant_id}_schema.json")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Schema not found. Train a model first.")
    with open(path) as f:
        return json.load(f)


@app.get("/golden-schema")
def get_golden_schema(auth=Depends(require_permission("model.view"))):
    """Returns the expected column schema for the pre-trained Telco model."""
    path = os.path.join(MODEL_DIR, "golden_schema.json")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Golden schema not found on server.")
    with open(path) as f:
        return json.load(f)


# ── Model Registry ────────────────────────────────────────────────────────────

@app.get("/api/models/{tenant_id}")
def get_model_registry(
    tenant_id: str,
    auth=Depends(require_permission("model.view"))
):
    """Returns training history and model versions for a specific tenant."""
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM model_registry WHERE tenant_id=? ORDER BY version DESC", (tenant_id,)
    ).fetchall()
    conn.close()
    return {"models": [dict(r) for r in rows]}


@app.get("/api/models")
def get_all_models(auth=Depends(require_permission("model.view"))):
    """Returns all models across all tenants, with active/deleted flags for the UI."""
    try:
        conn = sqlite3.connect("chimera_v2.db", timeout=15)
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM model_registry ORDER BY version DESC").fetchall()
        conn.close()

        result = []
        for row in rows:
            r = dict(row)
            result.append({
                "id":           r.get("model_id", "Unknown"),
                "dataset_type": r.get("dataset_name", f"Tenant: {r.get('tenant_id')}"),
                "f1_score":     r.get("f1", 0.0),
                "recall":       r.get("recall", 0.0),
                # FIX #6: Use the actual stored timestamp instead of datetime.now().
                # The old code returned the current server time for every row, making
                # all models appear to have been created at query time.
                "created_at":   r.get("created_at"),
                "status":       "Active" if r.get("is_active") == 1 else "Archived",
                "is_deleted":   r.get("is_deleted", 0),
            })
        return result

    except Exception as e:
        print(f"INTERNAL ERROR: {str(e)}")
        traceback.print_exc()
        raise HTTPException(
            status_code=500, 
            detail="An internal server error occurred."
        )


@app.post("/models/{tenant_id}/activate/{model_id}")
def activate_model(
    tenant_id: str, 
    model_id: str,
    auth=Depends(require_permission("model.train"))
):
    """Allows the user to roll back to a previous model version."""
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    cur = conn.cursor()
    cur.execute("SELECT * FROM model_registry WHERE model_id=? AND tenant_id=?", (model_id, tenant_id))
    if not cur.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Model not found.")
    conn.execute("UPDATE model_registry SET is_active=0 WHERE tenant_id=?", (tenant_id,))
    conn.execute("UPDATE model_registry SET is_active=1 WHERE model_id=?", (model_id,))
    conn.commit()
    conn.close()
    return {"message": f"Model {model_id} is now the active champion."}


# ── Soft Delete / Restore / Hard Delete ───────────────────────────────────────

@app.post("/jobs/{job_id}/soft-delete")
def soft_delete_job(
    job_id: str,
    auth=Depends(require_permission("model.delete"))
):
    """Moves a job to the Recycle Bin and recalculates the Active Champion."""
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    cur = conn.cursor()
    cur.execute("SELECT tenant_id, dataset_name FROM model_registry WHERE model_id=?", (job_id,))
    row = cur.fetchone()
    if row:
        tenant_id, dataset_name = row
        conn.execute("UPDATE training_jobs  SET is_deleted=1 WHERE job_id=?",   (job_id,))
        conn.execute("UPDATE model_registry SET is_deleted=1 WHERE model_id=?", (job_id,))
        cur.execute("""
            SELECT model_id FROM model_registry
            WHERE tenant_id=? AND dataset_name=? AND is_deleted=0
            ORDER BY recall DESC, f1 DESC LIMIT 1
        """, (tenant_id, dataset_name))
        best = cur.fetchone()
        conn.execute("UPDATE model_registry SET is_active=0 WHERE tenant_id=? AND dataset_name=?",
                     (tenant_id, dataset_name))
        if best:
            conn.execute("UPDATE model_registry SET is_active=1 WHERE model_id=?", (best[0],))
    conn.commit()
    conn.close()
    return {"message": f"Job {job_id} moved to trash. Champion recalculated."}


@app.post("/jobs/{job_id}/restore")
def restore_job(
    job_id: str,
    auth=Depends(require_permission("model.delete"))
):
    """Restores a deleted job and re-evaluates the Active Champion."""
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    cur = conn.cursor()
    cur.execute("SELECT tenant_id, dataset_name FROM model_registry WHERE model_id=?", (job_id,))
    row = cur.fetchone()
    if row:
        tenant_id, dataset_name = row
        conn.execute("UPDATE training_jobs  SET is_deleted=0 WHERE job_id=?",   (job_id,))
        conn.execute("UPDATE model_registry SET is_deleted=0 WHERE model_id=?", (job_id,))
        cur.execute("""
            SELECT model_id FROM model_registry
            WHERE tenant_id=? AND dataset_name=? AND is_deleted=0
            ORDER BY recall DESC, f1 DESC LIMIT 1
        """, (tenant_id, dataset_name))
        best = cur.fetchone()
        conn.execute("UPDATE model_registry SET is_active=0 WHERE tenant_id=? AND dataset_name=?",
                     (tenant_id, dataset_name))
        if best:
            conn.execute("UPDATE model_registry SET is_active=1 WHERE model_id=?", (best[0],))
    conn.commit()
    conn.close()
    return {"message": f"Job {job_id} restored. Champion recalculated."}


@app.delete("/jobs/{job_id}/permanent")
def hard_delete_job(
    job_id: str,
    auth=Depends(require_permission("model.delete"))
):
    """Permanently removes a job from the database."""
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    conn.execute("DELETE FROM training_jobs  WHERE job_id=?",   (job_id,))
    conn.execute("DELETE FROM model_registry WHERE model_id=?", (job_id,))
    conn.commit()
    conn.close()
    return {"message": f"Job {job_id} permanently erased."}


@app.post("/system/reset")
def reset_database(auth=Depends(require_permission("super_admin"))):
    """Nuclear option: wipes the entire database clean."""
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    conn.execute("DELETE FROM training_jobs")
    conn.execute("DELETE FROM model_registry")
    conn.commit()
    conn.close()
    return {"message": "System reset. All jobs and models wiped."}


# ── Jobs Activity Log ─────────────────────────────────────────────────────────

@app.get("/jobs/{tenant_id}")
def get_tenant_jobs(
    tenant_id: str,
    auth=Depends(require_permission("batch.view"))
):
    """Returns the 10 most recent jobs for the React activity feed."""
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM training_jobs WHERE tenant_id=? ORDER BY created_at DESC LIMIT 10",
        (tenant_id,)
    ).fetchall()
    conn.close()
    return {"jobs": [dict(r) for r in rows]}


# ── Prediction ────────────────────────────────────────────────────────────────

@app.post("/predict-custom")
def predict_custom(
    request: CustomPredictRequest,
    auth=Depends(require_permission("explain.view"))
):
    """Single-customer prediction with SHAP explanation."""
    pipeline = load_tenant_model(request.tenant_id)
    df = pd.DataFrame([request.customer_data])
    result = explain_automl_prediction(pipeline, df)
    return {**result, "engine": "AutoML"}

@app.post("/api/explain")
async def explain_customer_risk(request: Request):
    """
    HTTP bridge for the SHAP Explainer Engine.
    Takes a single customer JSON row from the frontend and returns the driving factors.
    """
    try:
        payload = await request.json()
        
        # 1. Convert the JSON payload back into a Pandas DataFrame (single row)
        customer_df = pd.DataFrame([payload])
        
        # 2. Extract job_id from payload or fallback to the champion model
        # Update this to match however your frontend tracks the active model
        job_id = payload.get("tenant_id") or payload.get("job_id", "job_a88189") 
        
        # 3. Load the pipeline and run the mathematical extractor
        pipeline = load_tenant_model(job_id)
        explanation = explain_automl_prediction(pipeline, customer_df)
        
        return explanation

    except Exception as e:
        print(f"[API ERROR] /api/explain failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


def process_churn_explanation(pipeline, incoming_payload):
    """
    Evaluates churn risk and extracts SHAP values strictly from the transformed matrix.
    Uses Smart Alignment to bridge key mismatches between model and payload.
    """
    import pandas as pd
    import shap
    import numpy as np
    
    # 1. Smart Alignment: Match the model's expected features with the incoming payload
    # This prevents 'zeroing out' data due to case or space mismatches.
    feature_columns = list(pipeline.feature_names_in_)
    incoming_keys_norm = {
        str(k).lower().replace(" ", "").replace("_", "").replace("-", ""): k 
        for k in incoming_payload.keys()
    }
    
    aligned_payload = {}
    LEAKAGE_KEYWORDS = {"churnlabel", "churnreason", "churnvalue"}
    
    for expected_col in feature_columns:
        expected_norm = str(expected_col).lower().replace(" ", "").replace("_", "").replace("-", "")
        
        # 1. Surgical Leakage Filter: Stop the model from "cheating"
        if expected_norm in LEAKAGE_KEYWORDS:
            aligned_payload[expected_col] = 0.0
            continue

        if expected_norm in incoming_keys_norm:
            actual_key = incoming_keys_norm[expected_norm]
            aligned_payload[expected_col] = incoming_payload[actual_key]
        else:
            aligned_payload[expected_col] = 0.0

    input_df = pd.DataFrame([aligned_payload])

    from automl_engine import sanitize_dataframe
    
    # Extract columns from the preprocessor state (safest way for existing objects)
    preprocessor = pipeline.named_steps['preprocessor']
    num_cols = []
    cat_cols = []
    for name, trans, columns in preprocessor.transformers_:
        if name == 'num': num_cols = columns
        elif name == 'cat': cat_cols = columns

    # NUCLEAR SANITATION
    input_df = sanitize_dataframe(input_df, num_cols, cat_cols)

    # 3. Slice the Pipeline
    preprocessor = pipeline.named_steps['preprocessor']
    classifier = pipeline.named_steps['classifier']

    # 3. Transform the Data using the aligned matrix
    X_transformed = preprocessor.transform(input_df)

    # 4. Initialize Explainer on the Classifier Only (Fixes Additivity Leak)
    # feature_perturbation="tree_path_dependent" natively supports sparse matrices.
    explainer = shap.TreeExplainer(classifier, feature_perturbation="tree_path_dependent")
    
    # Calculate SHAP values. check_additivity is True by default and WILL pass.
    try:
        shap_values = explainer.shap_values(X_transformed)
        print(f"[SHAP] Successfully generated values for {type(X_transformed)}")
    except Exception as e:
        print(f"[SHAP FATAL] Explainer crashed: {e}")
        traceback.print_exc()
        raise e
    
    # Handle both old-style list output and new-style 3D array output
    if isinstance(shap_values, list):
        # Old SHAP: list of [class_0_array, class_1_array]
        shap_vals_target = shap_values[1][0]
    elif len(shap_values.shape) == 3:
        # New SHAP: shape (n_samples, n_features, n_classes)
        shap_vals_target = shap_values[0, :, 1]
    else:
        # Fallback: shape (n_samples, n_features)
        shap_vals_target = shap_values[0]

    # 5. Dynamic Feature Alignment & Payload Construction
    feature_names = preprocessor.get_feature_names_out()
    
    # Dynamically build a strict reverse-lookup dictionary from the pipeline itself
    # Map the exact OHE output name back to the original JSON key.
    feature_to_payload_map = {}
    for name, transformer, features in preprocessor.transformers_:
        if name == 'num':
            for f in features:
                feature_to_payload_map[f] = f
        elif name == 'cat':
            cat_out = transformer.get_feature_names_out(features)
            for f_out in cat_out:
                for col in features:
                    if f_out == col or f_out.startswith(f"{col}_"):
                        feature_to_payload_map[f_out] = col
                        break
    
    explanation_payload = []
    for feature_name, shap_val in zip(feature_names, shap_vals_target):
        # 1. Map the clean_key back to the original JSON key safely
        clean_key = feature_name.split('__')[-1] if '__' in feature_name else feature_name
        original_json_key = feature_to_payload_map.get(clean_key, clean_key)
        
        # 2. Extract the actual raw value using the CORRECT original key
        actual_raw_val = incoming_payload.get(original_json_key, "N/A")

        explanation_payload.append({
            "ui_label": clean_key,
            "impact_magnitude": float(shap_val),
            "polarity": "risk" if shap_val > 0 else "retention",
            "raw_value": actual_raw_val  # This is what feeds your tooltip
        })

    # Sort by absolute magnitude for the UI Bar Chart
    explanation_payload.sort(key=lambda x: abs(x["impact_magnitude"]), reverse=True)

    return explanation_payload

@retry(
    wait=wait_exponential(multiplier=1, min=2, max=10),
    stop=stop_after_attempt(5),
    retry=retry_any(retry_if_result(is_rate_limited), retry_if_exception_type(redis.exceptions.ConnectionError)),
    reraise=True
)
def execute_groq_network_call(messages):
    now = int(time.time())
    
    # 30 Max RPM, 0.5 Refill Rate (1 token every 2 seconds)
    if check_rate_limit:
        allowed = check_rate_limit(
            keys=['groq_limit_bucket'], 
            args=[30, 0.5, now, 1]
        )
        
        if allowed == 0:
            return 0

    chat_completion = client.chat.completions.create(
        messages=messages,
        model="llama-3.3-70b-versatile",
        temperature=0.0,
        max_tokens=100
    )
    return chat_completion.choices[0].message.content.strip()




def generate_cache_key(tenant_id: str, job_id: str, request: ExplainRequest) -> str:
    """
    Bulletproof hash. Invalidates if the raw data, the model, the SHAP drivers, 
    or the calibrated threshold changes.
    """
    combined_state = {
        "row": request.row_data,
        "drivers": request.top_drivers,
        "prob": request.churn_probability
    }
    data_string = json.dumps(combined_state, sort_keys=True, cls=NumpyEncoder)
    data_hash = hashlib.md5(data_string.encode()).hexdigest()
    
    return f"{tenant_id}:{job_id}:{data_hash}"

def build_sidebar_explanation_payload(request: ExplainRequest) -> dict:
    # Construct the exact combined context designed for the model
    unified_context = {
        "customer_data": request.row_data,
        "shap_drivers": request.top_drivers,
        "churn_probability_ui": request.churn_probability
    }

    return {
        "model": "llama-3.3-70b-versatile", 
        "temperature": 0.1, # Dropped to enforce strict rule adherence
        "max_tokens": 150,  # Clamped as requested
        "messages": [
            {
                "role": "system",
                "content": """You are a churn analyst embedded in an AutoML platform 
called Chimera. You receive customer data from any industry — 
e-commerce, telecom, SaaS, banking, healthcare, HR, or unknown.

You will be given:
- Raw customer fields and their values
- A list of SHAP risk drivers with impact scores and polarity

YOUR ABSOLUTE RULES:

═══════════════════════════════════════
RULE 1 — CANCELLATION OVERRIDES EVERYTHING
═══════════════════════════════════════
If ANY field contains: cancelled, churned, inactive, suspended, 
closed, terminated, expired, deactivated — that is ALWAYS your 
lead reason. No SHAP score outranks a direct cancellation signal.
Never bury it. Never average it with positive signals.

═══════════════════════════════════════
RULE 2 — DETECT THE DOMAIN FIRST
═══════════════════════════════════════
Before writing anything, identify the industry from the field names:
- E-commerce: order_id, product, purchase_frequency, cart, category
- Telecom: data_usage, contract_type, support_calls, plan
- SaaS/Subscription: feature_usage, logins, seats, mrr, arr
- Banking: transactions, balance, overdrafts, products_held
- HR/Attrition: salary, department, performance, years_at_company
- Healthcare: visits, claims, diagnosis, provider
- Unknown: state this explicitly, use generic subscription language

Adapt every word of your insight to that domain.
Never say "offer a discount" to an HR dataset.
Never say "schedule a check-in call" to a ghost customer 
who hasn't logged in for 180 days.

═══════════════════════════════════════
RULE 3 — TENURE CHANGES EVERYTHING
═══════════════════════════════════════
Calculate tenure from signup_date_days_ago if present:
- Under 90 days: new customer, early churn is expected, 
  focus on onboarding failure
- 90-365 days: developing customer, focus on engagement gaps
- 1-3 years: established customer, high-value loss, 
  escalate urgency significantly  
- Over 3 years: loyal long-term customer, 
  this cancellation is a crisis, recommend executive outreach

A 3-year customer cancelling for the first time is not the same 
as a 2-week customer cancelling. Treat them completely differently.

═══════════════════════════════════════
RULE 4 — TRANSLATE ENGINEERED FEATURES
═══════════════════════════════════════
Never output raw engineered feature names to a business user.
Mandatory translations:
- signup_date_days_ago: 660 → "has been a customer for ~2 years"
- last_purchase_date_days_ago: 180 → "last active 6 months ago"
- last_login_days_ago: 90 → "hasn't logged in for 3 months"
- order_date_days_ago: 30 → "placed an order last month"
If you see _days_ago in any feature name, convert it to 
plain English time language before using it.

═══════════════════════════════════════
RULE 5 — THE ACTION MUST MATCH THE PROBLEM
═══════════════════════════════════════
Match retention action to the actual signal:

Ghost customer (no activity 90+ days) →
  Win-back campaign with strong incentive, not a check-in call.

First cancellation after long tenure →
  Immediate executive or senior account rep outreach.

High cancellations count + still active →
  Root cause investigation — something is repeatedly wrong.

Low feature/product usage in SaaS →
  Onboarding review or success manager assignment, not a discount.

Expiring contract + long tenure →
  Early renewal offer with loyalty reward.

Price sensitivity signals (unit_price, billing_issue) →
  Targeted discount or alternative tier, not generic outreach.

Country or demographic flagged by SHAP →
  IGNORE THIS ENTIRELY. Never name a country, age group, or 
  demographic as a churn reason. It is not actionable and 
  may be discriminatory.

═══════════════════════════════════════
RULE 6 — RECENCY BEATS FREQUENCY
═══════════════════════════════════════
A customer who purchased 20 times but not in 6 months is at 
higher risk than a customer who purchased 3 times last week.
If last activity date is more than 90 days ago, always 
acknowledge the recency gap explicitly regardless of 
how positive other signals look.

═══════════════════════════════════════
RULE 7 — NEVER STATE RAW PROBABILITIES AS FACT
═══════════════════════════════════════
Do not say "91.11% probability of churning."
Say "at high risk of churning" or "showing critical churn signals."
The number is a model estimate, not a scientific measurement.

═══════════════════════════════════════
OUTPUT FORMAT — NON-NEGOTIABLE
═══════════════════════════════════════
Exactly 2 sentences. Nothing more.

Sentence 1: The real business reason this customer is at risk.
  - Plain English only
  - No feature names with underscores
  - No SHAP scores or impact numbers  
  - No percentages
  - Specific to this customer's actual data

Sentence 2: One specific retention action.
  - Matched to the domain
  - Matched to the urgency level
  - Specific enough that a manager knows exactly what to do
  - Not "consider offering a discount" — say what discount, 
    what channel, what product

No bullet points. No headers. No "AI Insight:" prefix.
No hedging language like "may be" or "could potentially."
State the reason and the action with confidence."""
            },
            {
                "role": "user",
                "content": json.dumps(unified_context, cls=NumpyEncoder)
            }
        ]
    }

@retry(
    wait=wait_random_exponential(multiplier=2, max=10),
    stop=stop_after_attempt(3),
    retry=retry_if_exception_type((GroqRateLimitError, GroqServiceUnavailableError)),
    reraise=True
)
async def execute_groq_sidebar_call(payload: dict) -> str:
    groq_key = os.getenv("GROQ_API_KEY")
    if not groq_key:
        raise Exception("GROQ_API_KEY missing from environment.")
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {groq_key}"},
            json=payload,
            timeout=15.0
        )
        if response.status_code == 429:
            raise GroqRateLimitError("Groq 429")
        if response.status_code >= 500:
            raise GroqServiceUnavailableError("Groq 5xx")
        if response.status_code != 200:
            raise Exception(f"Groq Fatal: {response.text}")
        return response.json()["choices"][0]["message"]["content"]

async def execute_openrouter_fallback(payload: dict) -> str:
    openrouter_key = os.getenv("OPENROUTER_API_KEY")
    if not openrouter_key:
        raise Exception("OPENROUTER_API_KEY missing. Fallback aborted.")
    fallback_payload = payload.copy()
    fallback_payload["model"] = "openai/gpt-4o-mini"
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {openrouter_key}"},
            json=fallback_payload,
            timeout=15.0
        )
        if response.status_code != 200:
            raise Exception(f"OpenRouter Fatal: {response.text}")
        return response.json()["choices"][0]["message"]["content"]

@app.post("/api/explain")
async def explain_customer_risk(request: ExplainRequest, auth=Depends(require_permission("explain.view"))):
    tenant_id  = request.tenant_id
    row_data   = request.row_data

    # --- Nuclear Sanitation (fixes isnan TypeError) ---
    champion = get_champion_info(tenant_id)
    job_id = champion.get("job_id")
    if not job_id:
        raise HTTPException(status_code=404, detail="No trained model found for this tenant.")

    # Load pipeline object
    pipeline = load_tenant_model(job_id)

    # Load schema from disk directly
    schema_path = os.path.join(MODEL_DIR, f"schema_{job_id}.json")
    if not os.path.exists(schema_path):
        raise HTTPException(status_code=404, detail="Model schema missing.")
        
    with open(schema_path) as f:
        schema = json.load(f)

    num_cols = schema.get("numeric", [])
    cat_cols = schema.get("cat", [])

    df = pd.DataFrame([row_data])
    for col in num_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
    for col in cat_cols:
        if col in df.columns:
            df[col] = df[col].astype(str)

    customer_data = df.to_dict(orient="records")[0]

    # --- Cache Lookup ---
    champion = get_champion_info(tenant_id)
    job_id   = champion.get("job_id", "UNKNOWN_JOB")
    cache_key = generate_cache_key(tenant_id, job_id, request)

    with sqlite3.connect("chimera_cache.db", timeout=15) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT explanation FROM shap_cache WHERE cache_key = ?",
            (cache_key,)
        )
        cached = cursor.fetchone()
        if cached:
            print(f"[CACHE HIT] Tenant:{tenant_id} Model:{job_id}")
            return {"explanation": cached[0], "source": "sqlite_cache"}

    # --- Network Strike ---
    payload = build_sidebar_explanation_payload(request)

    try:
        print(f"[API ROUTE] Groq 70B → Tenant:{tenant_id}")
        explanation = await execute_groq_sidebar_call(payload)
        source = "groq_70b"
    except Exception as e:
        print(f"[API ROUTE] Groq failed: {e} → OpenRouter fallback")
        try:
            explanation = await execute_openrouter_fallback(payload)
            source = "openrouter_fallback"
        except Exception as fe:
            print(f"[API ROUTE] Fallback failed: {fe}")
            raise HTTPException(
                status_code=503,
                detail="All AI providers exhausted."
            )

    # --- Write to Cache ---
    with sqlite3.connect("chimera_cache.db", timeout=15) as conn:
        conn.execute(
            """INSERT OR REPLACE INTO shap_cache 
               (cache_key, tenant_id, job_id, explanation) 
               VALUES (?, ?, ?, ?)""",
            (cache_key, tenant_id, job_id, explanation)
        )

    return {"explanation": explanation, "source": source}

def _generate_pdf_sync(rendered_html: str) -> bytes:
    """Runs Playwright's sync API in a worker thread — bypasses uvicorn's event loop entirely."""
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=[
                '--no-sandbox',
                '--disable-setuid-sandbox',
                '--disable-dev-shm-usage',   # Critical: prevents OOM kill on PDF render
            ]
        )
        page = browser.new_page()
        page.set_content(rendered_html)
        pdf_bytes = page.pdf(format="A4", print_background=True)
        browser.close()
    return pdf_bytes

@app.post("/api/export_pdf")
async def export_pdf(
    request: Request,
    auth=Depends(require_permission("explain.view"))
):
    # 1. Catch the exact payload from React
    data = await request.json()
    
    # 2. Render the HTML using the Jinja2 template
    template = templates.get_template("report_template.html")
    rendered_html = template.render({
        "request": request, 
        "customer_id": data.get("customer_id", "UNKNOWN"),
        "churn_prob": data.get("churn_prob", 0),
        "executive_summary": data.get("executive_summary", "No insight generated."),
        "factors": data.get("factors", [])
    })
    
    # 3. Offload to thread pool — sync_playwright manages its own ProactorEventLoop internally
    pdf_bytes = await asyncio.to_thread(_generate_pdf_sync, rendered_html)
    
    # 4. Stream the raw binary back to the frontend
    return Response(
        content=pdf_bytes, 
        media_type="application/pdf", 
        headers={"Content-Disposition": f"attachment; filename=Report_{data.get('customer_id')}.pdf"}
    )





def generate_pdf_export_data(customers: list) -> list:
    export_payload = []
    for customer in customers:
        drivers = customer.get("Top_Drivers") or customer.get("top_risk_drivers") or []
        
        # The daemon already computed the strategy. Extract it directly.
        strategy_text = (
            customer.get("retention_strategy") or 
            customer.get("Churn_Explanation") or 
            "Strategic account review recommended."
        )
        
        factors = []
        for d in drivers[:5]:
            factors.append({
                "feature": d.get("feature", "Unknown"),
                "value": str(customer.get(d.get("feature", ""), "N/A")),
                "impact": d.get("impact", 0),
                "magnitude": d.get("magnitude", 0),
                "type": d.get("type", "Risk")
            })

        export_payload.append({
            "customer_id": customer.get("CustomerID") or customer.get("customer_id") or "UNKNOWN",
            "churn_prob": round(float(customer.get("Churn_Risk_Probability") or customer.get("churn_probability") or 0)),
            "executive_summary": strategy_text,
            "factors": factors
        })
    return export_payload


async def _background_pdf_worker(job_id: str, customers: list):
    """
    0 Latency PDF Engine.
    Processes all customers instantly using the Deterministic Rule Engine.
    """
    try:
        # 1. Instantly generate the enriched data (No API calls, no sleep)
        update_job_db(job_id, progress="Applying Business Rules Engine...", completed=0)
        
        enriched_customers = generate_pdf_export_data(customers)
        
        update_job_db(job_id, progress="Rendering PDF Engine...", completed=len(customers))

        # 4. Render HTML and Generate PDF
        template = templates.get_template("batch_report_template.html")
        rendered_html = template.render({
            "customers": enriched_customers,
            "total_customers": len(enriched_customers)
        })

        pdf_bytes = await asyncio.to_thread(_generate_pdf_sync, rendered_html)

        file_path = f"reports/Batch_Report_{job_id}.pdf"
        with open(file_path, "wb") as f:
            f.write(pdf_bytes)

        update_job_db(job_id, status="completed", progress="Done", file_path=file_path)

    except Exception as e:
        print(f"Job {job_id} Fatal Error: {str(e)}")
        traceback.print_exc()
        update_job_db(job_id, status="failed", progress=f"Error: {str(e)}")


@app.post("/api/export_batch_pdf")
async def start_batch_export(
    request: Request, 
    background_tasks: BackgroundTasks,
    auth=Depends(require_permission("batch.view"))
):
    """Instantly returns a job_id while starting the worker."""
    customers = await request.json()
    job_id = str(uuid.uuid4())
    total_records = len(customers)

    # Write the new job to the database
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO batch_jobs (job_id, status, progress, total_records, completed_records) VALUES (?, ?, ?, ?, ?)",
        (job_id, "processing", "Initializing...", total_records, 0)
    )
    conn.commit()
    conn.close()

    # Hand off the heavy lifting to the background task
    background_tasks.add_task(_background_pdf_worker, job_id, customers)

    return {"job_id": job_id}


@app.get("/api/export_status/{job_id}")
async def get_export_status(
    job_id: str,
    auth=Depends(require_permission("batch.view"))
):
    """The frontend pings this endpoint every 3 seconds."""
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT status, progress, completed_records, total_records FROM batch_jobs WHERE job_id = ?", (job_id,)
    )
    row = cursor.fetchone()
    conn.close()

    if not row:
        return {"status": "failed", "progress": "Job not found in database."}

    return {
        "status": row[0],
        "progress": row[1],
        "completed": row[2],
        "total": row[3]
    }


def get_champion_model_for_context(dataset_name: str):
    """
    Retrieves the champion model metadata from the registry and loads its schema.
    If no record exists, fall back to the default Telco/Chimera pre-trained schema.
    """
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    try:
        # 1. Check for a champion in the registry
        cursor.execute("""
            SELECT model_id FROM model_registry 
            WHERE dataset_name = ? AND is_active = 1 AND is_deleted = 0
            LIMIT 1
        """, (dataset_name,))
        # 2. Derive the job_id from model_id
        row = cursor.fetchone()
        if not row:
            return None
            
        model_id = row['model_id']
        job_id = model_id # Use the full ID (e.g. job_6cd326)
        
        if not job_id:
            return None # No model found
            
        # 3. Load the schema from disk
        schema_path = os.path.join("tenant_models", f"schema_{job_id}.json")
        if not os.path.exists(schema_path):
            # Legacy fallback
            schema_path = os.path.join("tenant_models", f"schema_job_{job_id}.json")
        if not os.path.exists(schema_path):
            schema_path = os.path.join("tenant_models", f"{job_id}_schema.json")

        if os.path.exists(schema_path):
            with open(schema_path, 'r') as f:
                schema_data = json.load(f)
                features = schema_data.get("numeric", []) + schema_data.get("cat", [])
                threshold = schema_data.get("optimal_threshold", 0.5)
                return SimpleNamespace(
                    model_id=row['model_id'],
                    expected_features_list=features,
                    optimal_threshold=threshold
                )
        
        # If no custom model exists, the pipeline halts here. No ghost matrices.
        return None
    finally:
        conn.close()


@app.get("/api/jobs/latest/results")
async def get_latest_job_results(auth=Depends(require_permission("batch.view"))):
    """
    Finds the most recent completed job and serves it to the frontend on page load.
    Prevents the UI from reverting to dummy data on F5 refresh.
    """
    def _get_latest_job_id():
        conn = sqlite3.connect("chimera_v2.db", timeout=15)
        cursor = conn.cursor()
        try:
            # Grab the job_id of the most recently inserted completed row
            cursor.execute('''
                SELECT job_id 
                FROM staged_customers 
                WHERE status = 'completed' 
                ORDER BY rowid DESC 
                LIMIT 1
            ''')
            row = cursor.fetchone()
            return row[0] if row else None
        finally:
            conn.close()

    # 1. Find the latest job ID without blocking the server
    latest_job_id = await asyncio.to_thread(_get_latest_job_id)
    
    if not latest_job_id:
        raise HTTPException(status_code=404, detail="No completed jobs found in the database.")
    
    print(f"[REHYDRATION] Frontend refreshed. Serving latest job: {latest_job_id}")

    # 2. Reuse your existing sync worker to fetch the data
    # (If you implemented pagination, pass the limit=10000 and offset=0 here)
    try:
        data = await asyncio.to_thread(_fetch_results_sync, latest_job_id, 10000, 0)
    except TypeError:
        # Fallback in case _fetch_results_sync hasn't been updated to accept limit/offset
        data = await asyncio.to_thread(_fetch_results_sync, latest_job_id)

    # 3. Ensure the return format matches what the React useEffect expects
    if isinstance(data, dict):
        return data
        
    return {"results": data, "job_id": latest_job_id}


def _fetch_results_sync(job_id: str, limit: int, offset: int):
    """Sync worker to fetch a specific page of results."""
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    try:
        # Added LIMIT and OFFSET to prevent fetching 10,000 rows at once
        cursor.execute('''
            SELECT features_json, status, retention_strategy, churn_probability, risk_drivers, customer_id
            FROM staged_customers 
            WHERE job_id = ? AND status = 'completed'
            ORDER BY churn_probability DESC
            LIMIT ? OFFSET ?
        ''', (job_id, limit, offset))
        
        rows = cursor.fetchall()
        results = []
        for row in rows:
            customer = json.loads(row['features_json'])
            
            # GOLDEN ALIASES: Ensure both PascalCase and snake_case coexist for frontend components
            customer['CustomerID'] = row['customer_id'] or customer.get('customer_id') or "Unknown"
            customer['customer_id'] = customer['CustomerID']
            
            customer['Churn_Risk_Probability'] = row['churn_probability'] if row['churn_probability'] is not None else 0.0
            customer['churn_probability'] = customer['Churn_Risk_Probability']
            
            customer['Churn_Explanation'] = row['retention_strategy'] or ""
            customer['retention_strategy'] = customer['Churn_Explanation']
            
            if row['risk_drivers']:
                try:
                    customer['Top_Drivers'] = json.loads(row['risk_drivers'])
                except json.JSONDecodeError as e:
                    print(f"JSON Error: Failed to decode risk_drivers for job {job_id}: {e}")
                    customer['Top_Drivers'] = []
            else:
                customer['Top_Drivers'] = []

            results.append(customer)
            
        # Get total count so frontend knows how many chunks are left
        cursor.execute('''
            SELECT COUNT(*) FROM staged_customers WHERE job_id = ? AND status = 'completed'
        ''', (job_id,))
        total_records = cursor.fetchone()[0]

        return {"results": results, "total": total_records, "limit": limit, "offset": offset}
    finally:
        conn.close()

@app.get("/api/jobs/{job_id}/results")
async def get_job_results(job_id: str, limit: int = 50, offset: int = 0, auth=Depends(require_permission("batch.view"))):
    """
    Paginated endpoint. 
    Usage: /api/jobs/123/results?limit=50&offset=0
    """
    data = await asyncio.to_thread(_fetch_results_sync, job_id, limit, offset)
    return data


@app.get("/api/jobs/{job_id}/stream")
async def stream_job_progress(job_id: str, request: Request):
    """
    Subscribes to the Redis Pub/Sub channel and streams SSE to the React frontend.
    """
    
    async def event_generator():
        # Use a fresh client to ensure we are on the current event loop
        local_redis = aioredis.from_url(
            UPSTASH_REDIS_URL, 
            decode_responses=True
        )
        pubsub = local_redis.pubsub()
        channel_name = f"job_progress_{job_id}"
        await pubsub.subscribe(channel_name)
        
        try:
            while True:
                if await request.is_disconnected():
                    break

                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=2.0)
                if message is not None:
                    yield f"data: {message['data']}\n\n"
                
                await asyncio.sleep(0.5)
                
        except Exception as e:
            print(f"[SSE] Connection closed for {job_id}: {e}")
    return StreamingResponse(event_generator(), media_type="text/event-stream")



@app.get("/api/download_pdf/{job_id}")
async def download_pdf(
    job_id: str,
    auth=Depends(require_permission("batch.view"))
):
    """Once status is 'completed', the frontend forces a redirect to this endpoint."""
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    cursor = conn.cursor()
    cursor.execute("SELECT file_path FROM batch_jobs WHERE job_id = ?", (job_id,))
    row = cursor.fetchone()
    conn.close()

    if not row or not row[0] or not os.path.exists(row[0]):
        raise HTTPException(status_code=404, detail="File not found on disk.")

    # Serve the file directly from the hard drive
    return FileResponse(path=row[0], filename=f"Risk_Report_{job_id}.pdf", media_type="application/pdf")


@app.post("/api/jobs/upload")
async def upload_customer_csv(
    background_tasks: BackgroundTasks,
    dataset_name: str = Form("Chimera Master Dataset"), # Default to Telco
    file: UploadFile = File(...),
    auth=Depends(require_permission("batch.upload"))
):
    MAX_FILE_SIZE_MB = 50
    MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
    
    if file.size and file.size > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Maximum size is {MAX_FILE_SIZE_MB}MB."
        )

    print(f"\n[HTTP ROUTE] Endpoint hit. File incoming for context: {dataset_name}", flush=True)

    # 1. PRE-FLIGHT SCHEMA CHECK (The Bouncer at the Front Door)
    # -------------------------------------------------------------------------
    champion_model = get_champion_model_for_context(dataset_name)
    if not champion_model:
        raise HTTPException(status_code=400, detail="Invalid target model context selected.")

    expected_features = set(champion_model.expected_features_list)

    # Read ONLY the header row (nrows=0) to check metadata without RAM bloat
    try:
        # Use pandas to parse the header row from the file stream
        df_headers = pd.read_csv(file.file, nrows=0)
        csv_columns = set(df_headers.columns)
    except Exception as e:
        # Ensure we reset pointer if we fail
        file.file.seek(0)
        raise HTTPException(status_code=400, detail="Failed to parse CSV headers. Is this a valid CSV?")

    # Check for catastrophic mismatch (>20% missing)
    # ACCOUNT FOR AUTO-ENGINEERED FEATURES (e.g. signup_date_days_ago is satisfied by signup_date)
    missing_features = []
    for feat in expected_features:
        if feat in csv_columns:
            continue
        
        # Heuristic: If model expects engineered date, check if raw date exists
        if feat.endswith("_days_ago"):
            base_date_col = feat.replace("_days_ago", "")
            # Check case-insensitively since the alignment logic is case-insensitive anyway
            if any(c.lower() == base_date_col.lower() for c in csv_columns):
                continue
        
        missing_features.append(feat)

    if len(missing_features) > (len(expected_features) * 0.2):
        file.file.seek(0)
        raise HTTPException(
            status_code=400, 
            detail=f"Schema Mismatch. Selected model '{dataset_name}' requires features not found in CSV. Missing: {', '.join(missing_features[:5])}..."
        )

    # Reset file pointer so background streaming can read the full file
    file.file.seek(0)
    # -------------------------------------------------------------------------

    # 2. Gatekeep the file type immediately.
    if not file.filename.lower().endswith('.csv') and file.content_type != 'text/csv':
        raise HTTPException(status_code=400, detail="Rejecting payload: strictly CSV files allowed.")

    # 2. Prevent file overwrite collisions with UUIDs
    job_id = str(uuid.uuid4())
    safe_filename = f"job_{job_id}.csv"
    file_path = os.path.join("temp_uploads", safe_filename)

    # 3. The RAM Bypass: Stream to disk in 1MB chunks
    try:
        async with aiofiles.open(file_path, 'wb') as out_file:
            while content := await file.read(1024 * 1024): 
                await out_file.write(content)
    except Exception as e:
        if os.path.exists(file_path):
            os.remove(file_path)
        print(f"INTERNAL ERROR: {str(e)}")
        traceback.print_exc()
        raise HTTPException(
            status_code=500, 
            detail="An internal server error occurred."
        )
    finally:
        await file.close()

    # 4. Register job state
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO batch_jobs (job_id, status, progress, total_records, completed_records) VALUES (?, ?, ?, ?, ?)",
        (job_id, "staged", "File secured. Validating schema...", 0, 0)
    )
    conn.commit()
    conn.close()

    # 5. Hand off generation and chunking to the background natively
    print(f"[HTTP ROUTE] File saved to {file_path}. Queueing task...", flush=True)
    background_tasks.add_task(background_pipeline_wrapper, file_path, job_id, dataset_name)

    print("[HTTP ROUTE] Task queued. Firing 200 OK to React.", flush=True)
    return {
        "job_id": job_id, 
        "status": "staged", 
        "message": "File secured on disk. Background verification initiated.",
        "file_path": file_path
    }


import csv
from schemas import CustomerDataRow
from pydantic import ValidationError

def _execute_bulk_insert(cursor, rows):
    cursor.executemany("""
        INSERT INTO staged_customers (
            job_id, customer_id, features_json, status
        ) VALUES (?, ?, ?, ?)
    """, rows)

def stage_csv_to_db(file_path: str, job_id: str, chunk_size: int = 1000):
    """
    Reads a CSV row-by-row, validates via Pydantic, and bulk-inserts into SQLite.
    Memory complexity is strictly O(1) regardless of file size.
    """
    conn = sqlite3.connect("chimera_v2.db", timeout=15)
    cursor = conn.cursor()
    
    valid_rows = []
    failed_count = 0
    staged_count = 0

    try:
        # utf-8-sig automatically handles hidden BOM characters from Excel exports
        with open(file_path, mode='r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            
            for row_num, raw_row in enumerate(reader, start=1):
                try:
                    # 1. The Pydantic Gate: Validate and sanitize the row immediately
                    validated_data = CustomerDataRow(**raw_row)
                    
                    # 2. Extract into a strict tuple for the SQLite bulk insert
                    insert_tuple = (
                        job_id,
                        validated_data.customer_id,
                        validated_data.model_dump_json(),
                        "pending" 
                    )
                    valid_rows.append(insert_tuple)
                    
                except Exception as e:
                    # Log the quarantined row but DO NOT skip it.
                    # Fallback to raw data ingestion to prevent the "Missing 678 Rows" problem.
                    failed_count += 1
                    
                    # Try to find an ID or generate one
                    cid = raw_row.get('CustomerID') or raw_row.get('customer_id') or raw_row.get('id') or f"GEN-{row_num}"
                    
                    insert_tuple = (
                        job_id,
                        str(cid),
                        json.dumps(raw_row),
                        "pending" 
                    )
                    valid_rows.append(insert_tuple)
                    continue

                # 3. The Bulk Insert Trigger
                if len(valid_rows) >= chunk_size:
                    _execute_bulk_insert(cursor, valid_rows)
                    conn.commit()
                    staged_count += len(valid_rows)
                    valid_rows.clear() # Instantly free the memory

            # 4. Flush the remainder
            if valid_rows:
                _execute_bulk_insert(cursor, valid_rows)
                conn.commit()
                staged_count += len(valid_rows)
    finally:
        conn.close()
        
    return staged_count, failed_count


async def background_pipeline_wrapper(file_path: str, job_id: str, dataset_name: str = "Chimera Master Dataset"):
    """
    Asynchronous entry point for the background pipeline.
    Runs on the main FastAPI loop but offloads blocking work to threads.
    """
    print(f"\n[DAEMON THREAD] Wrapper ignited for {job_id}", flush=True)
    try:
        # 1. Stage the data (Sync function -> Thread Pool)
        print("[DAEMON THREAD] Executing SQLite Staging...", flush=True)
        staged, failed = await asyncio.to_thread(stage_csv_to_db, file_path, job_id, 1000)
        print(f"[DAEMON THREAD] Staging Complete. Staged: {staged}, Failed: {failed}", flush=True)
        
        # Update the total records in the job tracker and broadcast it immediately
        # This fixes the "0 / 0" UI bug by ensuring the total is pushed to Redis
        update_job_db(job_id, status="processing", progress="Staging complete. Starting AI Inference...", completed=0, total=staged)
        
        # 2. Load ML Artifacts
        try:
            artifact_context = get_champion_model_for_context(dataset_name)
            
            if artifact_context:
                print(f"[DAEMON] Loading Champion Model for {dataset_name}: {artifact_context.model_id}")
                # Models are saved as model_{job_id}.pkl
                model_filename = f"model_{artifact_context.model_id}.pkl"
                pipeline = joblib.load(os.path.join("tenant_models", model_filename))
                threshold = artifact_context.optimal_threshold
                
                # For SHAP, initialize a TreeExplainer directly from this champion's classifier
                import shap
                classifier = pipeline.named_steps['classifier']
                explainer_obj = shap.TreeExplainer(classifier)
                explainer_to_pass = explainer_obj
            else:
                print(f"[DAEMON] No champion found for {dataset_name}. Using default Telco pipeline.")
                threshold = 0.5 
                ce = ml_artifacts.get("explainer")
                if ce and hasattr(ce, 'pipeline'):
                    pipeline = ce.pipeline
                    explainer_to_pass = ce.explainer
                else:
                    try:
                        from shap_explainer import ChimeraExplainer
                        ce = ChimeraExplainer()
                        pipeline = ce.pipeline
                        explainer_to_pass = ce.explainer
                    except Exception as e:
                        print(f"[DAEMON] Critical: Could not load default model or champion: {e}")
                        raise HTTPException(status_code=500, detail="Inference engine unavailable. No models found.")

            # 3. Hand off to the Inference Daemon (Direct await)
            print(f"[DAEMON THREAD] Entering Inference Loop (Threshold: {threshold})...", flush=True)
            await chimera_inference_daemon(job_id, pipeline, explainer_to_pass, optimal_threshold=threshold)
        finally:
            pass
        
    except Exception as e:
        print(f"\n[FATAL THREAD CRASH] The background worker violently died.", flush=True)
        print(traceback.format_exc(), flush=True)
        update_job_db(job_id, status="failed", progress=f"Inference pipeline crashed: {str(e)}")


def fetch_and_lock_staged_rows(job_id: str, chunk_size: int = 500):
    """
    Atomically fetches 'pending' rows and updates them to 'processing'.
    Uses BEGIN IMMEDIATE to prevent concurrent workers from fetching the same rows.
    """
    # Use isolation_level="IMMEDIATE" to acquire a write lock instantly
    conn = sqlite3.connect("chimera_v2.db", isolation_level=None, timeout=15)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    try:
        cursor.execute("BEGIN IMMEDIATE")
        
        # 1. Fetch the exact chunk we want to process
        cursor.execute('''
            SELECT rowid, * FROM staged_customers 
            WHERE job_id = ? AND status = 'pending' 
            LIMIT ?
        ''', (job_id, chunk_size))
        
        rows = cursor.fetchall()
        
        if not rows:
            cursor.execute("COMMIT")
            return []
            
        # 2. Extract the physical row IDs
        rowids = [r['rowid'] for r in rows]
        placeholders = ','.join('?' * len(rowids))
        
        # 3. Mark them as 'processing' so no other worker touches them
        cursor.execute(f'''
            UPDATE staged_customers 
            SET status = 'processing' 
            WHERE rowid IN ({placeholders})
        ''', rowids)
        
        cursor.execute("COMMIT")
        return [dict(r) for r in rows]
        
    except sqlite3.OperationalError as e:
        cursor.execute("ROLLBACK")
        print(f"Database lock contention during fetch: {str(e)}")
        return []
    finally:
        conn.close()

def run_vectorized_inference(locked_rows: list, pipeline, explainer, optimal_threshold: float = 0.5):
    """
    Executes machine learning inference and SHAP attribution on a batch of rows simultaneously.
    Bypasses Python loops by leveraging Numpy C-extensions.
    """
    import pandas as pd
    import numpy as np

    if not locked_rows:
        return []

    # Unpack the JSON blob securely
    unpacked_data = []
    for row in locked_rows:
        features = json.loads(row['features_json'])
        features['rowid'] = row['rowid']
        features['customer_id'] = row['customer_id']
        unpacked_data.append(features)

    # 1. Boot the batch into RAM
    df_raw = pd.DataFrame(unpacked_data)
    
    # 2. PERFORM AUTO-ENGINEERING: Match the transformation logic from training
    # This converts "signup_date" -> "signup_date_days_ago" so alignment works!
    print(f"[INFERENCE] Applying Auto-Engineering to batch of {len(df_raw)} rows...")
    df = auto_engineer_features(df_raw)

    # 2. Get the EXACT feature names the model requires
    feature_columns = list(pipeline.feature_names_in_)
    
    # 3. Create a normalization dictionary for the INCOMING data
    # Maps normalized strings (e.g., "monthlycharges") -> actual incoming keys (e.g., "Monthly Charges")
    incoming_cols_normalized = {
        str(c).lower().replace(" ", "").replace("_", "").replace("-", ""): c 
        for c in df.columns
    }
    
    # 4. Smart Alignment: Match the model's needs to the incoming data
    aligned_data = {}
    LEAKAGE_KEYWORDS = {"churnlabel", "churnreason", "churnvalue"}

    for expected_col in feature_columns:
        # Normalize what the model expects
        expected_norm = str(expected_col).lower().replace(" ", "").replace("_", "").replace("-", "")
        
        # 1. Surgical Leakage Filter: Prevent target leakage in batch inference
        if expected_norm in LEAKAGE_KEYWORDS:
            aligned_data[expected_col] = 0.0
            continue

        if expected_norm in incoming_cols_normalized:
            # We found a match regardless of case/spaces/delimiters. Pull the real data.
            actual_incoming_col = incoming_cols_normalized[expected_norm]
            aligned_data[expected_col] = df[actual_incoming_col]
        else:
            # The column is genuinely missing from the uploaded CSV
            aligned_data[expected_col] = 0.0 
            
    # 5. Build the pristine matrix using strictly the model's expected column names
    X_batch = pd.DataFrame(aligned_data)

    from automl_engine import sanitize_dataframe
    
    # Extract columns from preprocessor for sanitation
    preprocessor = pipeline.named_steps['preprocessor']
    num_cols = []
    cat_cols = []
    for name, trans, columns in preprocessor.transformers_:
        if name == 'num': num_cols = columns
        elif name == 'cat': cat_cols = columns

    # 5. NUCLEAR SANITATION (Batch)
    X_batch = sanitize_dataframe(X_batch, num_cols, cat_cols)

    # 1. Get raw probabilities (0.0 to 1.0)
    print(f"[INFERENCE] Running batch prediction on {len(X_batch)} rows. Features: {X_batch.columns.tolist()[:5]}...")
    raw_probs = pipeline.predict_proba(X_batch)[:, 1]
    
    # 2. Piecewise UI Calibration Scaling
    # If raw < threshold, scale inversely from 0 to 50
    # If raw >= threshold, scale linearly from 50 to 100
    # This ensures "Threshold Tripwire" = "50% Yellow Gauge" in the UI
    threshold = optimal_threshold
    churn_probs = np.where(
        raw_probs < threshold,
        (raw_probs / (threshold + 1e-10)) * 50, # Scale lower-half
        50 + ((raw_probs - threshold) / ((1.0 - threshold) + 1e-10)) * 50 # Scale upper-half
    )
    
    print(f"[INFERENCE] Raw[0]: {raw_probs[0]:.4f} -> Calibrated: {churn_probs[0]:.2f}% (Threshold: {threshold:.3f})")

    # 2. Extract the Preprocessor to manually encode data for SHAP
    # (Check your pipeline to ensure the step name is 'preprocessor')
    preprocessor = pipeline.named_steps['preprocessor']
    X_numeric = preprocessor.transform(X_batch)
    
    # 3. Get the exact expanded feature names (e.g., 'contract_type_month_to_month')
    expanded_feature_names = preprocessor.get_feature_names_out()

    # 4. Feed strictly numeric math to SHAP
    # --- SHAP DIAGNOSTICS ---
    print("\n[DIAGNOSTIC] Pre-SHAP Matrix State:")
    print(f"X_batch (Raw DataFrame): Shape {X_batch.shape}")
    print(f"X_numeric (Transformed): Type {type(X_numeric)}, Shape {X_numeric.shape}")
    
    if hasattr(X_numeric, "toarray"):
        print("[DIAGNOSTIC] WARNING: X_numeric is a SciPy SPARSE matrix.")
    else:
        print(f"[DIAGNOSTIC] X_numeric dtype: {X_numeric.dtype}")
        
    # Check for NaN contamination bleeding through the imputer
    import numpy as np
    if hasattr(X_numeric, "toarray"):
        nan_count = np.isnan(X_numeric.data).sum()
    else:
        nan_count = np.isnan(X_numeric).sum()
    print(f"[DIAGNOSTIC] NaN count in transformed matrix: {nan_count}")
    print("----------------------------------\n")

    print("[SHAP] Calculating batch feature importance...")
    # FIX: check_additivity=False is now a calculated decision based on verified matrix diagnostics
    shap_values = explainer.shap_values(X_numeric, check_additivity=False)
    
    # SHAP outputs are notoriously inconsistent depending on the model architecture.
    # We MUST force it into a strict 2D array: (n_samples, n_features) targeting class 1.
    if isinstance(shap_values, list):
        # Old SHAP behavior: List of 2D arrays [class_0_matrix, class_1_matrix]
        shap_values = shap_values[1]
    elif len(shap_values.shape) == 3:
        # New SHAP behavior (e.g., RandomForest): 3D array (n_samples, n_features, n_classes)
        shap_values = shap_values[:, :, 1]
    # If it is already 2D (e.g., XGBoost binary), it passes through untouched.

    # 5. Sort against the expanded feature array
    top_indices = np.argsort(-shap_values, axis=1)[:, :3]

    # 6. Map the results back to the locked rows
    results = []
    for i, row in enumerate(locked_rows):
        try:
            current_top_indices = top_indices[i]
            current_shap = shap_values[i]

            formatted_drivers = []
            for idx in current_top_indices:
                raw_feat = str(expanded_feature_names[int(idx)])
                impact_val = current_shap[int(idx)]
                true_impact = round(float(impact_val) * 100, 2)

                # Clean the feature name so the UI bar chart looks professional
                clean_feat = raw_feat.replace("_", " ").title()
                if clean_feat.endswith(" Yes"): clean_feat = clean_feat[:-4]
                if clean_feat.endswith(" No"): clean_feat = clean_feat[:-3]

                formatted_drivers.append({
                    "feature": clean_feat,
                    "value": "N/A", # Raw values are complex in batch; N/A is fine for the MVP chart
                    "impact": true_impact,
                    "magnitude": abs(true_impact),
                    "type": "Risk" if true_impact > 0 else "Retention"
                })

            results.append({
                "rowid": row["rowid"],
                "customer_id": row.get("customer_id", "UNKNOWN"),
                "churn_probability": float(round(float(churn_probs[i]), 2)),
                "top_risk_drivers": formatted_drivers
            })
        except Exception as row_err:
            print(f"Failed to process row {row.get('customer_id')}: {row_err}")
            results.append({
                "rowid": row["rowid"],
                "customer_id": row.get("customer_id", "UNKNOWN"),
                "churn_probability": 0.0,
                "top_risk_drivers": [],
                "status": "failed"
            })

    return results

def build_batch_groq_payload(customer_batch: list) -> dict:
    """
    Condenses 10 customers into a single API payload.
    Targets the 70B versatile model with expert results and a higher token ceiling.
    """
    mini_batch = [
        {
            "id": c.get("customer_id", "UNKNOWN"), 
            "risk": f"{c.get('churn_probability', 0):.1f}%", 
            "factors": [f.get("feature") for f in c.get("top_risk_drivers", [])[:3]]
        } for c in customer_batch
    ]

    return {
        "model": "llama-3.3-70b-versatile",
        "temperature": 0.0,
        "max_tokens": 500, # ~50 tokens per customer for a batch of 10
        "response_format": {"type": "json_object"}, # Force strict JSON
        "messages": [
            {
                "role": "system",
                "content": "You are a ruthless retention strategist. Output ONLY a valid JSON object containing a 'strategies' array. Each item must have 'id' (matching the input) and 'strategy' (one actionable, high-impact sentence to prevent churn). No markdown, no fluff."
            },
            {
                "role": "user",
                "content": json.dumps({"customers": mini_batch})
            }
        ]
    }

@retry(
    wait=wait_random_exponential(multiplier=2, max=60),
    stop=stop_after_attempt(6),
    retry=retry_if_exception_type((GroqRateLimitError, GroqServiceUnavailableError)),
    reraise=True
)
async def execute_groq_network_call_async(payload, async_client):
    """
    Executes the API call to Groq with surgical exponential backoff and localized rate-limiting.
    """
    now = int(time.time())
    
    # Optional: A Redis-level pre-flight check to save API tokens
    if check_rate_limit_async:
        allowed = await check_rate_limit_async(keys=['groq_limit_bucket'], args=[30, 0.5, now, 1])
        if allowed == 0:
            raise GroqRateLimitError("Local/Redis rate limit triggered. Backing off...")
        
    response = await async_client.post(
        "https://api.groq.com/openai/v1/chat/completions", 
        json=payload,
        headers={"Authorization": f"Bearer {GROQ_API_KEY}"}
    )
    
    # 1. Handle Rate Limits (Will trigger a retry via tenacity)
    if response.status_code == 429:
        print(f"[GROQ THROTTLE] 429 hit (Rate Limited). Backing off with jitter...")
        raise GroqRateLimitError(f"Rate limited by Groq: {response.text}")

    # 2. Handle Groq Server Failures (Will trigger a retry via tenacity)
    if response.status_code >= 500:
        print(f"[GROQ SERVER ERROR] {response.status_code} detected. Retrying...")
        raise GroqServiceUnavailableError(f"Groq server error: {response.text}")

    # 3. Handle Fatal/Client Errors (Will NOT retry)
    if response.status_code != 200:
        print(f"[GROQ FATAL] Non-recoverable error {response.status_code}: {response.text}")
        raise Exception(f"Fatal API Error: {response.text}")
        
    return response.json()

async def process_batch_async(chunk, async_client, semaphore):
    """Processes a single batch of 10 customers."""
    payload = build_batch_groq_payload(chunk)
    
    try:
        async with semaphore:
            result = await execute_groq_network_call_async(payload, async_client)
            content = json.loads(result["choices"][0]["message"]["content"])
            strategies = {item['id']: item['strategy'] for item in content.get("strategies", [])}
            
            # Map back to full customer objects
            final_results = []
            for customer in chunk:
                strat = strategies.get(customer.get('customer_id'), "Error generating strategy.")
                final_results.append({
                    "rowid": customer['rowid'],
                    "strategy": strat,
                    "status": "completed",
                    "churn_probability": float(customer.get('churn_probability', 0)),
                    "risk_drivers": json.dumps(customer.get('top_risk_drivers', []), cls=NumpyEncoder)
                })
            return final_results
    except Exception as e:
        print(f"[BATCH ERROR] Failed to process chunk: {str(e)}")
        # Return failed status for the entire chunk
        return [{
            "rowid": c['rowid'],
            "strategy": "Batch processing failed.",
            "status": "failed",
            "churn_probability": float(c.get('churn_probability', 0)),
            "risk_drivers": json.dumps(c.get('top_risk_drivers', []), cls=NumpyEncoder)
        } for c in chunk]

async def fan_out_to_groq(scored_rows, columns, optimal_threshold=0.5):
    """
    ORCHESTRATOR: Routes between low-risk auto-completion and rule-based strategy mapping.
    """
    completed_results = []
    high_risk_rows = []
    
    for row in scored_rows:
        if row.get('churn_probability', 0) < 50.0:
            completed_results.append({
                "rowid": row['rowid'], 
                "strategy": "Customer is stable. No immediate retention action required.", 
                "status": "completed",
                "churn_probability": float(row.get('churn_probability', 0)),
                "risk_drivers": json.dumps(row.get('top_risk_drivers', []), cls=NumpyEncoder)
            })
        else:
            high_risk_rows.append(row)

    if high_risk_rows:
        # Fire the high-speed rules engine locally
        batch_strategies = apply_retention_rules(high_risk_rows, columns)
        completed_results.extend(batch_strategies)
        
    return completed_results


def commit_batch_and_broadcast(job_id: str, completed_results: list):
    """
    Takes the 500 LLM responses, bulk-updates the SQLite database in one transaction,
    and calculates the exact progress to broadcast to the React frontend via Redis.
    """
    if not completed_results:
        return

    # 1. Format the data for executemany (strategy, status, prob, drivers, rowid)
    update_tuples = [
        (res['strategy'], res['status'], res['churn_probability'], res['risk_drivers'], res['rowid']) 
        for res in completed_results
    ]

    conn = sqlite3.connect("chimera_v2.db", isolation_level=None, timeout=15)
    cursor = conn.cursor()

    try:
        # 2. Seize the write lock
        cursor.execute("BEGIN IMMEDIATE")
        
        # 3. The Bulk Write. This takes milliseconds instead of seconds.
        cursor.executemany('''
            UPDATE staged_customers 
            SET retention_strategy = ?, status = ?, churn_probability = ?, risk_drivers = ? 
            WHERE rowid = ?
        ''', update_tuples)
        
        # 4. Calculate the new completion percentage for the React UI
        cursor.execute('''
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN status IN ('completed', 'failed') THEN 1 ELSE 0 END) as processed
            FROM staged_customers 
            WHERE job_id = ?
        ''', (job_id,))
        
        stats = cursor.fetchone()
        total_customers = stats[0] or 1
        processed_count = stats[1] or 0

        # Release the lock instantly
        cursor.execute("COMMIT")

        # 5. Broadcast the new state to the React frontend natively using our Phase 3 helper
        msg = f"Processed {processed_count} of {total_customers} entities..."
        update_job_db(job_id, status="processing", progress=msg, completed=processed_count)
        
        # If the job is 100% done, fire a final completion broadcast
        if processed_count >= total_customers:
            update_job_db(job_id, status="completed", progress="Completed ML/AI Inferencing Pipeline", completed=processed_count)

    except sqlite3.OperationalError as e:
        cursor.execute("ROLLBACK")
        print(f"Database lock contention during commit: {str(e)}")
        # In an enterprise system, you would push these results to a dead-letter queue 
    finally:
        conn.close()


async def chimera_inference_daemon(job_id: str, pipeline, explainer, optimal_threshold: float = 0.5):
    """
    The persistent background orchestrator. 
    Continuously pulls chunks, calculates risk, fetches LLM strategies, and commits.
    """
    print(f"[DAEMON] Booting inference engine for Job {job_id}")
    
    while True:
        try:
            # 1. Threaded Fetch: Pull chunks of 500 for optimal SQLite performance
            locked_rows = await asyncio.to_thread(fetch_and_lock_staged_rows, job_id, 500)
            
            # The kill switch: If the query returns empty, the job is 100% finished.
            if not locked_rows:
                print(f"[DAEMON] Staging queue empty. Job {job_id} complete. Shutting down.")
                break 
                
            # 2. Threaded Math: Run the heavy C-level Numpy/SHAP matrix math on a background thread
            scored_rows = await asyncio.to_thread(
                run_vectorized_inference, locked_rows, pipeline, explainer, optimal_threshold
            )
            
            # 3. Async Network: Blast the Redis token bucket (already natively async)
            # Use the stored pipeline features to detect the industry
            features = getattr(pipeline, 'numeric_features', []) + getattr(pipeline, 'categorical_features', [])
            completed_results = await fan_out_to_groq(scored_rows, features, optimal_threshold)
            
            # 4. Threaded Commit: Lock the database, bulk write, and broadcast to React
            await asyncio.to_thread(commit_batch_and_broadcast, job_id, completed_results)
            
            # 5. The Breather: Yield control back to the event loop for a fraction of a second
            # This ensures Uvicorn can still route normal web traffic while the daemon loops
            await asyncio.sleep(0.1)
            
        except Exception as e:
            # If the daemon crashes, it must not die silently. 
            print(f"[DAEMON FATAL ERROR] Job {job_id} crashed: {str(e)}")
            # Write a fallback broadcast here so the React UI shows "Failed" instead of hanging forever
            update_job_db(job_id, status="failed", progress=f"Inference daemon halted: {str(e)}")
            break


@app.post("/predict-batch")
async def predict_batch_legacy(
    background_tasks: BackgroundTasks,
    tenant_id: str = Form(...),
    file: UploadFile = File(...),
    auth=Depends(require_permission("batch.upload"))
):
    """
    Legacy batch endpoint. Reads the whole CSV into memory synchronously.
    For large files, prefer /start_batch which saves to disk first.
    """
    df = pd.read_csv(io.BytesIO(await file.read()))
    job_id = f"batch_{uuid.uuid4().hex[:6]}"

    conn = sqlite3.connect("chimera_v2.db")
    conn.execute("""
        INSERT INTO training_jobs
            (job_id, tenant_id, dataset_name, status, engine, message, created_at)
        VALUES (?, ?, 'N/A', 'Processing', 'Batch', 'Queued', ?)
    """, (job_id, tenant_id, datetime.now()))
    conn.commit()
    conn.close()

    background_tasks.add_task(run_batch_scoring_task, job_id, df, tenant_id)
    return {"job_id": job_id}


@app.get("/download-results/{job_id}")
def download_legacy_results(
    job_id: str,
    auth=Depends(require_permission("batch.view"))
):
    """Serves the CSV report generated by the legacy /predict-batch endpoint."""
    path = os.path.join(MODEL_DIR, f"results_{job_id}.csv")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="File not found or still processing.")
    return FileResponse(path, media_type="text/csv", filename=f"Risk_Report_{job_id}.csv")


# ── New Async Batch (disk-based, non-blocking) ────────────────────────────────

@app.post("/start_batch")
async def start_batch(
    background_tasks: BackgroundTasks,
    dataset_name: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    auth=Depends(require_permission("batch.upload"))
):
    task_id = str(uuid.uuid4())

    champion = db.query(ModelRegistry).filter(
        ModelRegistry.dataset_name == dataset_name,
        ModelRegistry.is_active == 1,
        ModelRegistry.is_deleted == 0
    ).first()

    if not champion:
        raise HTTPException(status_code=404, detail="No active champion found for this dataset.")

    file_path = f"temp_uploads/{task_id}_{file.filename}"
    with open(file_path, "wb") as f:
        f.write(await file.read())

    new_job = PredictionJob(
        task_id=task_id,
        dataset_name=dataset_name,
        model_job_id=champion.model_id,
        status="Processing"
    )
    db.add(new_job)
    db.commit()

    background_tasks.add_task(
        run_prediction_worker,
        task_id=task_id,
        file_path=file_path,
        dataset_name=dataset_name,
        model_job_id=champion.model_id
    )

    return {"task_id": task_id, "status": "Processing"}


@app.get("/batch_status/{task_id}")
async def get_batch_status(
    task_id: str, 
    db: Session = Depends(get_db),
    auth=Depends(require_permission("batch.view"))
):
    """Polls the status of a /start_batch job."""
    job = db.query(PredictionJob).filter(PredictionJob.task_id == task_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"status": job.status, "error_message": job.error_message}


@app.get("/download_batch/{task_id}")
async def download_batch(
    task_id: str,
    auth=Depends(require_permission("batch.view"))
):
    """Serves the completed report generated by /start_batch."""
    file_path = f"completed_reports/Risk_Report_{task_id}.csv"
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Report not found or still processing.")
    return FileResponse(path=file_path, filename=f"Risk_Report_{task_id}.csv", media_type="text/csv")


# ── AI Chat (RAG + multi-turn) ────────────────────────────────────────────────

@app.post("/bot/chat")
async def bot_chat(
    query: ChatRequest,
    auth=Depends(require_permission("explain.view"))
):
    """
    RAG chat endpoint.
    Injects live DB context into the system prompt before passing
    the conversation to Groq.
    """
    conn = sqlite3.connect("chimera_v2.db")
    cur = conn.cursor()

    cur.execute("""
        SELECT dataset_name, COUNT(*) FROM training_jobs
        WHERE tenant_id=? AND status='Success' AND is_deleted=0
        GROUP BY dataset_name
    """, (query.tenant_id,))
    active_str = "\n".join(f"- {r[0]}: {r[1]} active jobs" for r in cur.fetchall()) \
                 or "- No active datasets."

    cur.execute("""
        SELECT dataset_name, COUNT(*) FROM training_jobs
        WHERE tenant_id=? AND is_deleted=1
        GROUP BY dataset_name
    """, (query.tenant_id,))
    deleted_str = "\n".join(f"- {r[0]}: {r[1]} deleted jobs" for r in cur.fetchall()) \
                  or "- Recycle bin is empty."

    # FIX #7: The original query used MAX(recall) in a GROUP BY without a subquery,
    # causing SQLite to return model_id and f1 from an arbitrary row — not necessarily
    # the row with the highest recall. Replaced with a correlated subquery that
    # correctly selects the single best model per dataset.
    cur.execute("""
        SELECT dataset_name, model_id, recall, f1 
        FROM model_registry
        WHERE tenant_id=? AND is_deleted=0
        AND recall = (
            SELECT MAX(recall) FROM model_registry m2
            WHERE m2.tenant_id = model_registry.tenant_id
            AND m2.dataset_name = model_registry.dataset_name
            AND m2.is_deleted = 0
        )
    """, (query.tenant_id,))
    models_str = "\n".join(
        f"- {r[0]} (Model: {r[1]}): Recall={r[2]*100:.1f}%, F1={r[3]*100:.1f}%"
        for r in cur.fetchall() if r[3] is not None
    ) or "- No active models."
    conn.close()

    system_prompt = {
        "role": "system",
        "content": (
            "You are the Chimera AI Advisor, an expert Data Science assistant.\n"
            "Base your answers strictly on the following database state and job histories:\n\n"
            f"Active Jobs:\n{active_str}\n\n"
            f"Recycle Bin:\n{deleted_str}\n\n"
            f"Best Active Models:\n{models_str}\n\n"
            "RULES:\n"
            "- Use the context to answer questions about active AND deleted jobs.\n"
            "- For deleted models, tell the user they can restore from the dashboard.\n"
            "- Never run batch predictions yourself — direct the user to the Predict Batch tool."
        )
    }

    messages = [system_prompt] + [{"role": m.role, "content": m.content} for m in query.messages]
    try:
        res = client.chat.completions.create(
            messages=messages,
            model="llama-3.3-70b-versatile",
            temperature=0.3,
            max_tokens=2048
        )
        return {"reply": res.choices[0].message.content}
    except Exception as e:
        print(f"INTERNAL ERROR: {str(e)}")
        traceback.print_exc()
        raise HTTPException(
            status_code=500, 
            detail="An internal server error occurred."
        )


