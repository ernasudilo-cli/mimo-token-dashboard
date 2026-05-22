"""Tests for MiMo Token Dashboard."""

import pytest
from backend.pricing import calculate_cost, estimate_monthly_cost, get_all_pricing, MODELS
from backend.database import init_db, APIKey, TokenRequest


class TestPricing:
    """Test token pricing calculations."""

    def test_calculate_cost_basic(self):
        cost = calculate_cost("mimo-v2.5-pro", 1000, 2000, 0)
        assert cost > 0
        # Input: 1000/1M * 0.60 = 0.0006
        # Output: 2000/1M * 2.40 = 0.0048
        assert abs(cost - 0.0054) < 0.001

    def test_calculate_cost_with_reasoning(self):
        cost = calculate_cost("mimo-v2.5-pro", 1000, 3000, 1500)
        assert cost > 0
        # Input: 1000/1M * 0.60 = 0.0006
        # Non-reasoning output: 1500/1M * 2.40 = 0.0036
        # Reasoning: 1500/1M * 2.40 = 0.0036
        expected = 0.0006 + 0.0036 + 0.0036
        assert abs(cost - expected) < 0.001

    def test_calculate_cost_flash(self):
        cost = calculate_cost("mimo-v2.5-flash", 1000, 2000, 0)
        assert cost > 0
        # Flash is cheaper
        pro_cost = calculate_cost("mimo-v2.5-pro", 1000, 2000, 0)
        assert cost < pro_cost

    def test_calculate_cost_unknown_model(self):
        cost = calculate_cost("unknown-model", 1000, 2000, 0)
        assert cost > 0  # Uses default pricing

    def test_calculate_cost_zero_tokens(self):
        cost = calculate_cost("mimo-v2.5-pro", 0, 0, 0)
        assert cost == 0.0

    def test_estimate_monthly_cost(self):
        result = estimate_monthly_cost(
            daily_requests=100,
            avg_prompt_tokens=500,
            avg_completion_tokens=1500,
            avg_reasoning_tokens=800,
            model="mimo-v2.5-pro",
        )
        assert result["monthly_requests"] == 3000
        assert result["estimated_cost_usd"] > 0
        assert result["daily_cost_usd"] > 0
        assert "pricing" in result

    def test_get_all_pricing(self):
        pricing = get_all_pricing()
        assert "mimo-v2.5-pro" in pricing
        assert "mimo-v2.5-flash" in pricing
        assert "mimo-v2.5-reasoning" in pricing
        assert "default" in pricing
        assert pricing["mimo-v2.5-pro"]["input_per_1m"] == 0.60

    def test_all_models_have_pricing(self):
        for key, pricing in MODELS.items():
            assert pricing.input_price >= 0
            assert pricing.output_price >= 0
            assert pricing.reasoning_price >= 0


class TestDatabase:
    """Test database models."""

    def setup_method(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from backend.database import Base
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)

    def test_create_api_key(self):
        db = self.Session()
        key = APIKey(name="Test", key_prefix="mimo-test-", key_hash="abc123")
        db.add(key)
        db.commit()
        assert db.query(APIKey).count() == 1
        db.close()

    def test_create_token_request(self):
        db = self.Session()
        req = TokenRequest(
            model="mimo-v2.5-pro",
            prompt_tokens=100,
            completion_tokens=200,
            reasoning_tokens=50,
            total_tokens=300,
            latency_ms=1500,
            cost_usd=0.005,
        )
        db.add(req)
        db.commit()
        assert db.query(TokenRequest).count() == 1
        db.close()

    def test_api_key_with_requests(self):
        db = self.Session()
        key = APIKey(name="Test", key_prefix="mimo-test-", key_hash="abc123")
        db.add(key)
        db.flush()
        req = TokenRequest(
            api_key_id=key.id,
            model="mimo-v2.5-pro",
            prompt_tokens=100,
            completion_tokens=200,
            total_tokens=300,
        )
        db.add(req)
        db.commit()
        assert db.query(TokenRequest).filter(TokenRequest.api_key_id == key.id).count() == 1
        db.close()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
