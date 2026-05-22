"""Database models — token usage tracking."""

from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, Integer, Float, Boolean, ForeignKey, create_engine, Index
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

Base = declarative_base()


class APIKey(Base):
    """Tracked API keys."""
    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    key_prefix = Column(String(20), nullable=False)  # First 8 chars for display
    key_hash = Column(String(64), nullable=False, unique=True)  # SHA256 hash
    monthly_limit = Column(Integer, default=0)  # 0 = unlimited
    daily_limit = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    requests = relationship("TokenRequest", back_populates="api_key")


class TokenRequest(Base):
    """Individual API request with token usage."""
    __tablename__ = "token_requests"
    __table_args__ = (
        Index("ix_requests_created", "created_at"),
        Index("ix_requests_key_time", "api_key_id", "created_at"),
        Index("ix_requests_model", "model"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    api_key_id = Column(Integer, ForeignKey("api_keys.id"), nullable=True)
    conversation_id = Column(String(100), nullable=True)
    model = Column(String(100), nullable=False)
    endpoint = Column(String(200), default="/v1/chat/completions")

    # Token counts
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    reasoning_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)

    # Timing
    latency_ms = Column(Integer, default=0)
    time_to_first_token_ms = Column(Integer, default=0)

    # Cost (calculated)
    cost_usd = Column(Float, default=0.0)

    # Request metadata
    reasoning_mode = Column(String(50), nullable=True)
    temperature = Column(Float, nullable=True)
    max_tokens_requested = Column(Integer, nullable=True)
    is_stream = Column(Boolean, default=True)
    status = Column(String(20), default="success")  # success, error, timeout
    error_message = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)

    api_key = relationship("APIKey", back_populates="requests")


class UsageAlert(Base):
    """Alerts triggered by usage thresholds."""
    __tablename__ = "usage_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    api_key_id = Column(Integer, ForeignKey("api_keys.id"), nullable=True)
    alert_type = Column(String(50), nullable=False)  # daily_limit, monthly_limit, error_spike, latency_spike
    message = Column(Text, nullable=False)
    threshold_value = Column(Float, nullable=False)
    actual_value = Column(Float, nullable=False)
    is_resolved = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class DailySummary(Base):
    """Pre-computed daily usage summaries."""
    __tablename__ = "daily_summaries"
    __table_args__ = (
        Index("ix_daily_date_key", "date", "api_key_id", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(String(10), nullable=False)  # YYYY-MM-DD
    api_key_id = Column(Integer, ForeignKey("api_keys.id"), nullable=True)
    model = Column(String(100), nullable=False)

    total_requests = Column(Integer, default=0)
    successful_requests = Column(Integer, default=0)
    failed_requests = Column(Integer, default=0)
    total_prompt_tokens = Column(Integer, default=0)
    total_completion_tokens = Column(Integer, default=0)
    total_reasoning_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    total_cost_usd = Column(Float, default=0.0)
    avg_latency_ms = Column(Float, default=0.0)
    p95_latency_ms = Column(Float, default=0.0)


def init_db(db_url: str = "sqlite:///token_dashboard.db"):
    engine = create_engine(db_url, echo=False)
    Base.metadata.create_all(engine)
    return engine
