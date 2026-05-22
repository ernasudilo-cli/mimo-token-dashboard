"""FastAPI backend — REST API for token usage dashboard."""

import os
import hashlib
import secrets
from datetime import datetime, timedelta
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
from sqlalchemy import func, case

from .database import init_db, APIKey, TokenRequest, UsageAlert, DailySummary
from .pricing import calculate_cost, estimate_monthly_cost, get_all_pricing, MODELS

load_dotenv()

engine = init_db()


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(title="MiMo Token Dashboard", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")


@app.get("/")
async def serve_index():
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


@app.get("/css/{path:path}")
async def serve_css(path: str):
    return FileResponse(os.path.join(FRONTEND_DIR, "css", path))


@app.get("/js/{path:path}")
async def serve_js(path: str):
    return FileResponse(os.path.join(FRONTEND_DIR, "js", path))


# ── Pydantic models ──
class CreateAPIKey(BaseModel):
    name: str
    monthly_limit: int = 0
    daily_limit: int = 0


class LogRequest(BaseModel):
    api_key_prefix: str | None = None
    conversation_id: str | None = None
    model: str = "mimo-v2.5-pro"
    endpoint: str = "/v1/chat/completions"
    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    latency_ms: int = 0
    time_to_first_token_ms: int = 0
    reasoning_mode: str | None = None
    temperature: float | None = None
    max_tokens_requested: int | None = None
    is_stream: bool = True
    status: str = "success"
    error_message: str | None = None


# ── API Keys ──
@app.get("/api/keys")
def list_keys():
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        keys = db.query(APIKey).order_by(APIKey.created_at.desc()).all()
        result = []
        for k in keys:
            req_count = db.query(TokenRequest).filter(TokenRequest.api_key_id == k.id).count()
            total_cost = db.query(func.sum(TokenRequest.cost_usd)).filter(TokenRequest.api_key_id == k.id).scalar() or 0
            result.append({
                "id": k.id,
                "name": k.name,
                "key_prefix": k.key_prefix,
                "monthly_limit": k.monthly_limit,
                "daily_limit": k.daily_limit,
                "is_active": k.is_active,
                "total_requests": req_count,
                "total_cost": round(total_cost, 4),
                "created_at": k.created_at.isoformat(),
            })
        return result
    finally:
        db.close()


@app.post("/api/keys")
def create_key(data: CreateAPIKey):
    raw_key = "mimo-" + secrets.token_hex(24)
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    key_prefix = raw_key[:12]

    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        api_key = APIKey(
            name=data.name,
            key_prefix=key_prefix,
            key_hash=key_hash,
            monthly_limit=data.monthly_limit,
            daily_limit=data.daily_limit,
        )
        db.add(api_key)
        db.commit()
        return {"id": api_key.id, "key": raw_key, "key_prefix": key_prefix}
    finally:
        db.close()


@app.delete("/api/keys/{key_id}")
def delete_key(key_id: int):
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        key = db.query(APIKey).filter(APIKey.id == key_id).first()
        if not key:
            raise HTTPException(404, "Key not found")
        db.delete(key)
        db.commit()
        return {"ok": True}
    finally:
        db.close()


# ── Log Requests ──
@app.post("/api/requests")
def log_request(data: LogRequest):
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        total_tokens = data.prompt_tokens + data.completion_tokens
        cost = calculate_cost(data.model, data.prompt_tokens, data.completion_tokens, data.reasoning_tokens)

        api_key_id = None
        if data.api_key_prefix:
            key = db.query(APIKey).filter(APIKey.key_prefix == data.api_key_prefix).first()
            if key:
                api_key_id = key.id

        req = TokenRequest(
            api_key_id=api_key_id,
            conversation_id=data.conversation_id,
            model=data.model,
            endpoint=data.endpoint,
            prompt_tokens=data.prompt_tokens,
            completion_tokens=data.completion_tokens,
            reasoning_tokens=data.reasoning_tokens,
            total_tokens=total_tokens,
            latency_ms=data.latency_ms,
            time_to_first_token_ms=data.time_to_first_token_ms,
            cost_usd=cost,
            reasoning_mode=data.reasoning_mode,
            temperature=data.temperature,
            max_tokens_requested=data.max_tokens_requested,
            is_stream=data.is_stream,
            status=data.status,
            error_message=data.error_message,
        )
        db.add(req)
        db.commit()

        # Check alerts
        _check_alerts(db, api_key_id)

        return {"id": req.id, "cost_usd": cost, "total_tokens": total_tokens}
    finally:
        db.close()


def _check_alerts(db, api_key_id):
    """Check if usage exceeds thresholds."""
    if not api_key_id:
        return

    key = db.query(APIKey).filter(APIKey.id == api_key_id).first()
    if not key:
        return

    today = datetime.utcnow().strftime("%Y-%m-%d")

    # Daily check
    if key.daily_limit > 0:
        daily_tokens = db.query(func.sum(TokenRequest.total_tokens)).filter(
            TokenRequest.api_key_id == api_key_id,
            func.date(TokenRequest.created_at) == today,
        ).scalar() or 0
        if daily_tokens > key.daily_limit:
            alert = UsageAlert(
                api_key_id=api_key_id,
                alert_type="daily_limit",
                message=f"Daily token limit exceeded: {daily_tokens}/{key.daily_limit}",
                threshold_value=key.daily_limit,
                actual_value=daily_tokens,
            )
            db.add(alert)
            db.commit()

    # Monthly check
    if key.monthly_limit > 0:
        month_start = datetime.utcnow().replace(day=1).strftime("%Y-%m-%d")
        monthly_tokens = db.query(func.sum(TokenRequest.total_tokens)).filter(
            TokenRequest.api_key_id == api_key_id,
            func.date(TokenRequest.created_at) >= month_start,
        ).scalar() or 0
        if monthly_tokens > key.monthly_limit:
            alert = UsageAlert(
                api_key_id=api_key_id,
                alert_type="monthly_limit",
                message=f"Monthly token limit exceeded: {monthly_tokens}/{key.monthly_limit}",
                threshold_value=key.monthly_limit,
                actual_value=monthly_tokens,
            )
            db.add(alert)
            db.commit()


# ── Analytics ──
@app.get("/api/analytics/overview")
def get_overview(days: int = 30):
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        since = datetime.utcnow() - timedelta(days=days)

        total_requests = db.query(TokenRequest).filter(TokenRequest.created_at >= since).count()
        total_tokens = db.query(func.sum(TokenRequest.total_tokens)).filter(TokenRequest.created_at >= since).scalar() or 0
        total_cost = db.query(func.sum(TokenRequest.cost_usd)).filter(TokenRequest.created_at >= since).scalar() or 0
        total_prompt = db.query(func.sum(TokenRequest.prompt_tokens)).filter(TokenRequest.created_at >= since).scalar() or 0
        total_completion = db.query(func.sum(TokenRequest.completion_tokens)).filter(TokenRequest.created_at >= since).scalar() or 0
        total_reasoning = db.query(func.sum(TokenRequest.reasoning_tokens)).filter(TokenRequest.created_at >= since).scalar() or 0
        avg_latency = db.query(func.avg(TokenRequest.latency_ms)).filter(TokenRequest.created_at >= since).scalar() or 0
        success_count = db.query(TokenRequest).filter(TokenRequest.created_at >= since, TokenRequest.status == "success").count()
        error_count = db.query(TokenRequest).filter(TokenRequest.created_at >= since, TokenRequest.status == "error").count()

        return {
            "period_days": days,
            "total_requests": total_requests,
            "total_tokens": total_tokens,
            "total_prompt_tokens": total_prompt,
            "total_completion_tokens": total_completion,
            "total_reasoning_tokens": total_reasoning,
            "total_cost_usd": round(total_cost, 4),
            "avg_latency_ms": round(avg_latency, 1),
            "success_rate": round(success_count / max(total_requests, 1) * 100, 1),
            "error_count": error_count,
        }
    finally:
        db.close()


@app.get("/api/analytics/daily")
def get_daily_usage(days: int = 30):
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        since = datetime.utcnow() - timedelta(days=days)
        rows = (
            db.query(
                func.date(TokenRequest.created_at).label("date"),
                func.count(TokenRequest.id).label("requests"),
                func.sum(TokenRequest.total_tokens).label("tokens"),
                func.sum(TokenRequest.cost_usd).label("cost"),
                func.sum(TokenRequest.prompt_tokens).label("prompt_tokens"),
                func.sum(TokenRequest.completion_tokens).label("completion_tokens"),
                func.sum(TokenRequest.reasoning_tokens).label("reasoning_tokens"),
                func.avg(TokenRequest.latency_ms).label("avg_latency"),
            )
            .filter(TokenRequest.created_at >= since)
            .group_by(func.date(TokenRequest.created_at))
            .order_by(func.date(TokenRequest.created_at))
            .all()
        )

        return [
            {
                "date": str(r.date),
                "requests": r.requests,
                "tokens": r.tokens or 0,
                "cost_usd": round(r.cost or 0, 4),
                "prompt_tokens": r.prompt_tokens or 0,
                "completion_tokens": r.completion_tokens or 0,
                "reasoning_tokens": r.reasoning_tokens or 0,
                "avg_latency_ms": round(r.avg_latency or 0, 1),
            }
            for r in rows
        ]
    finally:
        db.close()


@app.get("/api/analytics/models")
def get_model_usage(days: int = 30):
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        since = datetime.utcnow() - timedelta(days=days)
        rows = (
            db.query(
                TokenRequest.model,
                func.count(TokenRequest.id).label("requests"),
                func.sum(TokenRequest.total_tokens).label("tokens"),
                func.sum(TokenRequest.cost_usd).label("cost"),
                func.avg(TokenRequest.latency_ms).label("avg_latency"),
            )
            .filter(TokenRequest.created_at >= since)
            .group_by(TokenRequest.model)
            .order_by(func.sum(TokenRequest.total_tokens).desc())
            .all()
        )

        return [
            {
                "model": r.model,
                "requests": r.requests,
                "tokens": r.tokens or 0,
                "cost_usd": round(r.cost or 0, 4),
                "avg_latency_ms": round(r.avg_latency or 0, 1),
            }
            for r in rows
        ]
    finally:
        db.close()


@app.get("/api/analytics/reasoning-modes")
def get_reasoning_mode_usage(days: int = 30):
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        since = datetime.utcnow() - timedelta(days=days)
        rows = (
            db.query(
                TokenRequest.reasoning_mode,
                func.count(TokenRequest.id).label("requests"),
                func.sum(TokenRequest.total_tokens).label("tokens"),
                func.sum(TokenRequest.reasoning_tokens).label("reasoning_tokens"),
                func.avg(TokenRequest.latency_ms).label("avg_latency"),
            )
            .filter(TokenRequest.created_at >= since, TokenRequest.reasoning_mode.isnot(None))
            .group_by(TokenRequest.reasoning_mode)
            .order_by(func.count(TokenRequest.id).desc())
            .all()
        )

        return [
            {
                "mode": r.reasoning_mode or "default",
                "requests": r.requests,
                "tokens": r.tokens or 0,
                "reasoning_tokens": r.reasoning_tokens or 0,
                "avg_latency_ms": round(r.avg_latency or 0, 1),
            }
            for r in rows
        ]
    finally:
        db.close()


@app.get("/api/analytics/hourly")
def get_hourly_distribution(days: int = 7):
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        since = datetime.utcnow() - timedelta(days=days)
        rows = (
            db.query(
                func.strftime("%H", TokenRequest.created_at).label("hour"),
                func.count(TokenRequest.id).label("requests"),
                func.sum(TokenRequest.total_tokens).label("tokens"),
            )
            .filter(TokenRequest.created_at >= since)
            .group_by(func.strftime("%H", TokenRequest.created_at))
            .order_by(func.strftime("%H", TokenRequest.created_at))
            .all()
        )

        return [
            {"hour": int(r.hour), "requests": r.requests, "tokens": r.tokens or 0}
            for r in rows
        ]
    finally:
        db.close()


@app.get("/api/analytics/top-conversations")
def get_top_conversations(limit: int = 10, days: int = 30):
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        since = datetime.utcnow() - timedelta(days=days)
        rows = (
            db.query(
                TokenRequest.conversation_id,
                func.count(TokenRequest.id).label("requests"),
                func.sum(TokenRequest.total_tokens).label("tokens"),
                func.sum(TokenRequest.cost_usd).label("cost"),
                func.sum(TokenRequest.reasoning_tokens).label("reasoning_tokens"),
            )
            .filter(TokenRequest.created_at >= since, TokenRequest.conversation_id.isnot(None))
            .group_by(TokenRequest.conversation_id)
            .order_by(func.sum(TokenRequest.total_tokens).desc())
            .limit(limit)
            .all()
        )

        return [
            {
                "conversation_id": r.conversation_id,
                "requests": r.requests,
                "tokens": r.tokens or 0,
                "cost_usd": round(r.cost or 0, 4),
                "reasoning_tokens": r.reasoning_tokens or 0,
            }
            for r in rows
        ]
    finally:
        db.close()


# ── Alerts ──
@app.get("/api/alerts")
def list_alerts(resolved: bool = False, limit: int = 50):
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        q = db.query(UsageAlert).filter(UsageAlert.is_resolved == resolved)
        alerts = q.order_by(UsageAlert.created_at.desc()).limit(limit).all()
        return [
            {
                "id": a.id,
                "type": a.alert_type,
                "message": a.message,
                "threshold": a.threshold_value,
                "actual": a.actual_value,
                "is_resolved": a.is_resolved,
                "created_at": a.created_at.isoformat(),
            }
            for a in alerts
        ]
    finally:
        db.close()


@app.post("/api/alerts/{alert_id}/resolve")
def resolve_alert(alert_id: int):
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        alert = db.query(UsageAlert).filter(UsageAlert.id == alert_id).first()
        if not alert:
            raise HTTPException(404, "Alert not found")
        alert.is_resolved = True
        db.commit()
        return {"ok": True}
    finally:
        db.close()


# ── Pricing ──
@app.get("/api/pricing")
def pricing():
    return get_all_pricing()


@app.post("/api/estimate")
def estimate(data: dict):
    return estimate_monthly_cost(
        daily_requests=data.get("daily_requests", 100),
        avg_prompt_tokens=data.get("avg_prompt_tokens", 500),
        avg_completion_tokens=data.get("avg_completion_tokens", 1500),
        avg_reasoning_tokens=data.get("avg_reasoning_tokens", 800),
        model=data.get("model", "mimo-v2.5-pro"),
    )


# ── Requests List ──
@app.get("/api/requests")
def list_requests(
    limit: int = 50,
    offset: int = 0,
    model: str | None = None,
    status: str | None = None,
):
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        q = db.query(TokenRequest)
        if model:
            q = q.filter(TokenRequest.model == model)
        if status:
            q = q.filter(TokenRequest.status == status)
        total = q.count()
        reqs = q.order_by(TokenRequest.created_at.desc()).offset(offset).limit(limit).all()

        return {
            "total": total,
            "requests": [
                {
                    "id": r.id,
                    "conversation_id": r.conversation_id,
                    "model": r.model,
                    "prompt_tokens": r.prompt_tokens,
                    "completion_tokens": r.completion_tokens,
                    "reasoning_tokens": r.reasoning_tokens,
                    "total_tokens": r.total_tokens,
                    "latency_ms": r.latency_ms,
                    "cost_usd": round(r.cost_usd, 6),
                    "reasoning_mode": r.reasoning_mode,
                    "status": r.status,
                    "created_at": r.created_at.isoformat(),
                }
                for r in reqs
            ],
        }
    finally:
        db.close()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
