"""Prometheus metrics exposed at /metrics.

Counters/histograms record events as they happen (good for rates in Grafana).
Gauges marked "from DB" are calculated from the database every time
Prometheus scrapes, so they stay correct even after the app restarts.
"""
from prometheus_client import Counter, Gauge, Histogram

ORDERS_PLACED = Counter(
    "canteen_orders_placed_total", "Orders placed by students", ["item"]
)
ORDERS_READY = Counter(
    "canteen_orders_ready_total", "Orders marked ready by the kitchen"
)
REVENUE = Counter(
    "canteen_revenue_rupees_total", "Money collected from orders (rupees)"
)
PREP_TIME = Histogram(
    "canteen_order_prep_seconds",
    "Time from order placed to order ready",
    buckets=(10, 20, 30, 45, 60, 90, 120, 180, 300, 600),
)

# Calculated from the database at scrape time
ORDERS_PENDING = Gauge(
    "canteen_orders_pending", "Orders waiting in the kitchen (placed + preparing)"
)
ORDERS_TODAY = Gauge("canteen_orders_today", "Orders placed today (from DB)")
REVENUE_TODAY = Gauge("canteen_revenue_today_rupees", "Revenue today in rupees (from DB)")

# App health and info
APP_HEALTHY = Gauge("canteen_app_healthy", "1 if the app health check passes, else 0")
APP_INFO = Gauge("canteen_app_info", "App build information", ["version"])

# Web traffic
HTTP_REQUESTS = Counter(
    "canteen_http_requests_total",
    "HTTP requests handled",
    ["method", "endpoint", "status"],
)
HTTP_LATENCY = Histogram(
    "canteen_http_request_duration_seconds",
    "HTTP request latency",
    ["endpoint"],
)
