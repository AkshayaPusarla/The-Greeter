from pathlib import Path
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATABASE_DIR = PROJECT_ROOT / "database"
DATABASE_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_URL = f"sqlite:///{(DATABASE_DIR / 'the_greeter.db').as_posix()}"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    pass

def ensure_sqlite_schema_compatibility(target_engine=engine):
    """Add Phase 3 journey columns to existing local SQLite databases."""
    inspector = inspect(target_engine)
    tables = set(inspector.get_table_names())
    if "guest_journeys" in tables:
        existing = {column["name"] for column in inspector.get_columns("guest_journeys")}
        additions = {
        "experience_type": "VARCHAR(40) NOT NULL DEFAULT 'golf'",
        "next_action": "VARCHAR(120) NOT NULL DEFAULT 'validate_reservation'",
        "missing_fields": "TEXT NOT NULL DEFAULT '[]'",
        "guest_details": "TEXT NOT NULL DEFAULT '{}'",
        "reservation_evidence": "TEXT NOT NULL DEFAULT '{}'",
        "route_decision": "TEXT",
        "last_event_id": "VARCHAR(140)",
        }
        with target_engine.begin() as connection:
            for name, definition in additions.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE guest_journeys ADD COLUMN {name} {definition}"))
    if "resort_registry" in tables:
        registry_columns = {column["name"] for column in inspector.get_columns("resort_registry")}
        registry_additions = {
            "relationship_status": "VARCHAR(24) NOT NULL DEFAULT 'unconfirmed'",
            "relationship_evidence": "TEXT",
        }
        with target_engine.begin() as connection:
            for name, definition in registry_additions.items():
                if name not in registry_columns:
                    connection.execute(text(f"ALTER TABLE resort_registry ADD COLUMN {name} {definition}"))

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
