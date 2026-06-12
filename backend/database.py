"""Database configuration — PostgreSQL (with SQLite fallback for quick local dev)."""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# PostgreSQL connection — edit these for your environment or set DATABASE_URL env var.
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:ccsai@localhost/pan_eservice",
)

def _make_engine(url):
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_pre_ping=True)

try:
    engine = _make_engine(DATABASE_URL)
    with engine.connect():
        pass
except Exception as e:  # Postgres not reachable -> fall back so the app still runs
    print(f"[WARN] Could not connect to PostgreSQL ({e}).\n[WARN] Falling back to SQLite (dev mode). Set up Postgres for production.")
    engine = _make_engine("sqlite:///./pan_eservice.db")

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
