from pathlib import Path
from dotenv import load_dotenv

from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime
from pathlib import Path
from fastapi.staticfiles import StaticFiles

from backend.upload import router as upload_router
from backend.ask import router as ask_router
from backend.monitoring import get_database_monitoring
from backend.auth import router as auth_router, require_admin
from backend.assistant import router as assistant_router
from backend.memory import router as memory_router
from backend.speech import router as speech_router
from backend.dashboard import router as dashboard_router
from backend.admin import router as admin_router
from backend.calendar import router as calendar_router
from backend.subscriptions import router as subscriptions_router


load_dotenv(Path(__file__).resolve().parent.parent / ".env")


# --------------------------------------------------
# Initialize FastAPI Application
# --------------------------------------------------

app = FastAPI(
    title="AI Document Assistant",
    description="RAG-based AI Document Question Answering System",
    version="1.0.0"
)


# --------------------------------------------------
# CORS Configuration for Capacitor Android
# --------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://localhost"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# --------------------------------------------------
# Authentication Router
# --------------------------------------------------

app.include_router(auth_router)


# --------------------------------------------------
# Welcome API
# --------------------------------------------------

@app.get("/")
def home():
    return {
        "message": "Welcome to AI Document Assistant",
        "status": "Running successfully",
        "project": "AI Document Assistant"
    }


# --------------------------------------------------
# Health Check API
# --------------------------------------------------

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat()
    }


# --------------------------------------------------
# Application Information API
# --------------------------------------------------

@app.get("/api/info")
def application_info():
    return {
        "application": "AI Document Assistant",
        "backend": "FastAPI",
        "python": "3.13",
        "database": "PostgreSQL",
        "vector_database": "pgvector",
        "ai_model": "Google Gemini"
    }


# --------------------------------------------------
# Admin Database Monitoring API
# --------------------------------------------------

@app.get("/monitoring/database")
def database_monitoring(
    current_admin: dict = Depends(require_admin)
):
    return get_database_monitoring()


# --------------------------------------------------
# Document Upload and Question Answering Routers
# --------------------------------------------------

app.include_router(upload_router)
app.include_router(ask_router)
app.include_router(assistant_router)
app.include_router(memory_router)
app.include_router(speech_router)
app.include_router(dashboard_router)
app.include_router(admin_router)
app.include_router(calendar_router)
app.include_router(subscriptions_router)


# --------------------------------------------------
# Serve Frontend Application
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"

app.mount(
    "/app",
    StaticFiles(directory=FRONTEND_DIR, html=True),
    name="frontend"
)
