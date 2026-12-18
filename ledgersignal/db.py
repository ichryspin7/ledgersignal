"""Database configuration and transaction boundaries."""
import os
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

class Base(DeclarativeBase):
    pass

def make_engine(url: str):
    if url.startswith("sqlite"):
        engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})
        @event.listens_for(engine, "connect")
        def configure_sqlite(connection, _):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()
        return engine
    return create_engine(url, pool_pre_ping=True)

engine = make_engine(os.getenv("DATABASE_URL", "sqlite:///./ledgersignal.db"))
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

def init_db(target=engine):
    from . import models  # register tables
    Base.metadata.create_all(target)
