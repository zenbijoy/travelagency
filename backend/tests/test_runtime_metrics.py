import pytest
import redis.asyncio as redis

from app.core import metrics
from app.core.config import settings


class FakeRedis:
    async def ping(self):
        return True

    async def info(self, section):
        if section == "memory":
            return {"used_memory": 4096}
        return {"connected_clients": 3}

    async def llen(self, queue_name):
        return {"celery": 2, "default": 5}.get(queue_name, 0)

    async def aclose(self):
        return None


@pytest.mark.asyncio
async def test_runtime_metrics_collect_resources_redis_celery_and_api(monkeypatch):
    fake_redis = FakeRedis()

    async def get_cache_redis():
        return fake_redis

    monkeypatch.setattr(metrics, "get_redis", get_cache_redis)
    monkeypatch.setattr(metrics, "_host_resource_metrics", lambda: {
        "cpu_percent": 12.5,
        "memory_percent": 42.0,
        "memory_used_bytes": 2048,
        "memory_total_bytes": 4096,
        "disk_percent": 50.0,
        "disk_used_bytes": 4096,
        "disk_total_bytes": 8192,
    })
    monkeypatch.setattr(settings, "CELERY_BROKER_URL", "redis://example.test/1")
    monkeypatch.setattr(redis, "from_url", lambda *args, **kwargs: fake_redis)

    runtime = await metrics.collect_runtime_metrics()

    assert runtime["server"]["cpu_percent"] == 12.5
    assert runtime["redis"]["status"] == "healthy"
    assert runtime["redis"]["used_memory_bytes"] == 4096
    assert runtime["celery"]["queue_depths"] == {"celery": 2, "default": 5}
    assert runtime["celery"]["total_queue_depth"] == 7
    assert {"request_count", "error_rate_percent", "average_latency_ms", "p95_latency_ms"} <= set(runtime["api"])


def test_http_request_metrics_counts_server_errors(monkeypatch):
    before = metrics._http_request_metrics()
    labels = {"method": "GET", "endpoint": "/test-runtime-metrics", "status_code": "503"}
    metrics.HTTP_REQUESTS_TOTAL.labels(**labels).inc(2)
    metrics.HTTP_REQUEST_DURATION.labels(**labels).observe(0.25)

    after = metrics._http_request_metrics()

    assert after["request_count"] == before["request_count"] + 2
    assert after["error_count"] == before["error_count"] + 2
    assert 0 <= after["error_rate_percent"] <= 100
