"""Seed database with realistic demo data for MiMo Token Dashboard."""

import random
import uuid
from datetime import datetime, timedelta
from backend.database import init_db, APIKey, TokenRequest, UsageAlert, DailySummary
from backend.pricing import calculate_cost

engine = init_db()

MODELS = ["mimo-v2.5-pro", "mimo-v2.5-flash", "mimo-v2.5-reasoning"]
REASONING_MODES = ["default", "step-by-step", "socratic", "adversarial", "eli5", "academic", "creative", "concise"]
CONVERSATIONS = [str(uuid.uuid4()) for _ in range(20)]

from sqlalchemy.orm import sessionmaker
Session = sessionmaker(bind=engine)
db = Session()

# Create API keys
keys_data = [
    ("Production App", "mimo-prod-", 5000000, 200000),
    ("Dev Testing", "mimo-dev-a", 1000000, 50000),
    ("CI Pipeline", "mimo-ci-ke", 2000000, 100000),
    ("Internal Tools", "mimo-int-a", 3000000, 150000),
]

api_keys = []
for name, prefix, monthly, daily in keys_data:
    import hashlib, secrets
    raw = prefix + secrets.token_hex(16)
    key = APIKey(
        name=name,
        key_prefix=raw[:12],
        key_hash=hashlib.sha256(raw.encode()).hexdigest(),
        monthly_limit=monthly,
        daily_limit=daily,
    )
    db.add(key)
    db.flush()
    api_keys.append(key)

# Generate 30 days of realistic usage
now = datetime.utcnow()
total_requests = 0

for day_offset in range(30):
    day = now - timedelta(days=day_offset)
    # More requests on weekdays
    is_weekday = day.weekday() < 5
    base_requests = random.randint(80, 200) if is_weekday else random.randint(30, 80)

    for _ in range(base_requests):
        hour = random.choices(
            range(24),
            weights=[1,1,1,1,1,2,3,5,8,10,10,9,8,9,10,10,9,8,7,6,5,4,3,2],
            k=1
        )[0]
        minute = random.randint(0, 59)
        second = random.randint(0, 59)
        ts = day.replace(hour=hour, minute=minute, second=second)

        model = random.choices(MODELS, weights=[60, 25, 15], k=1)[0]
        key = random.choice(api_keys)

        # Realistic token distributions
        if model == "mimo-v2.5-pro":
            prompt = random.randint(100, 2000)
            reasoning = random.randint(200, 3000)
            completion = reasoning + random.randint(50, 800)
        elif model == "mimo-v2.5-flash":
            prompt = random.randint(80, 1500)
            reasoning = random.randint(0, 500)
            completion = reasoning + random.randint(30, 400)
        else:  # reasoning
            prompt = random.randint(150, 2500)
            reasoning = random.randint(500, 5000)
            completion = reasoning + random.randint(100, 1200)

        latency = random.randint(800, 8000) if model != "mimo-v2.5-flash" else random.randint(300, 2000)
        ttft = random.randint(100, 1500)
        cost = calculate_cost(model, prompt, completion, reasoning)

        status = "success" if random.random() > 0.02 else "error"
        error_msg = None if status == "success" else random.choice([
            "Request timeout (180s)",
            "Rate limit exceeded",
            "Internal server error",
            "Connection reset by peer",
        ])

        mode = random.choice(REASONING_MODES) if random.random() > 0.3 else None

        req = TokenRequest(
            api_key_id=key.id,
            conversation_id=random.choice(CONVERSATIONS),
            model=model,
            prompt_tokens=prompt,
            completion_tokens=completion,
            reasoning_tokens=reasoning,
            total_tokens=prompt + completion,
            latency_ms=latency,
            time_to_first_token_ms=ttft,
            cost_usd=cost,
            reasoning_mode=mode,
            temperature=round(random.choice([0.3, 0.5, 0.7, 0.9, 1.0]), 1),
            max_tokens_requested=random.choice([2048, 4096, 8192, 16384]),
            is_stream=True,
            status=status,
            error_message=error_msg,
            created_at=ts,
        )
        db.add(req)
        total_requests += 1

# Generate some alerts
for key in api_keys:
    if random.random() > 0.5:
        alert = UsageAlert(
            api_key_id=key.id,
            alert_type="daily_limit",
            message=f"Daily token usage approaching limit for {key.name}: 85%",
            threshold_value=key.daily_limit,
            actual_value=int(key.daily_limit * 0.85),
            created_at=now - timedelta(hours=random.randint(1, 48)),
        )
        db.add(alert)

db.commit()
db.close()

print(f"Seeded {total_requests} requests across {len(api_keys)} API keys over 30 days.")
