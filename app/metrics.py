"""
app/metrics.py
==============
Prometheus metric definitions.

Each metric is created ONCE (module import) and updated throughout the app.
Prometheus scrapes them from GET /metrics.

Metric types:
  Counter   - monotonically increasing total (requests, published events)
  Histogram - distribution of values in buckets (request latency -> p50/p95/p99)
  Gauge     - a value that can go up and down (e.g. active connections)
"""

from prometheus_client import Counter, Histogram

# RATE + ERRORS: total HTTP requests, labeled so we can slice by endpoint/status.
http_requests_total = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
)

# DURATION: request latency distribution, labeled by endpoint.
http_request_duration_seconds = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
)

# DOMAIN metric: how many notification events we've accepted/published.
notifications_published_total = Counter(
    "notifications_published_total",
    "Notification events published to Kafka",
)
