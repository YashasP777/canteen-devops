"""Campus Canteen - order tracker.

Students place orders, the kitchen moves them through
placed -> preparing -> ready -> collected, and everything is
measured with Prometheus metrics for the Grafana dashboard.
"""
import os
import signal
import threading
import time

from flask import (Flask, Response, flash, jsonify, redirect, render_template,
                   request, url_for)
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

import metrics
from db import Database

MENU = {
    "Masala Dosa": {"price": 60, "emoji": "🥞"},
    "Idli Vada": {"price": 40, "emoji": "🍚"},
    "Veg Biryani": {"price": 90, "emoji": "🍛"},
    "Paneer Roll": {"price": 70, "emoji": "🌯"},
    "Veg Noodles": {"price": 80, "emoji": "🍜"},
    "Samosa": {"price": 15, "emoji": "🥟"},
    "Masala Chai": {"price": 12, "emoji": "☕"},
    "Cold Coffee": {"price": 45, "emoji": "🧋"},
}

NEXT_STATUS = {"placed": "preparing", "preparing": "ready", "ready": "collected"}
PENDING_STATUSES = ("placed", "preparing")


def start_of_today():
    """Epoch seconds at local midnight (default IST, UTC+5:30)."""
    offset = float(os.environ.get("UTC_OFFSET_HOURS", "5.5")) * 3600
    now = time.time() + offset
    return now - (now % 86400) - offset


def create_app(database_url=None):
    app = Flask(__name__)
    app.secret_key = os.environ.get("SECRET_KEY", "dev-only-secret")
    app.config["VERSION"] = os.environ.get("APP_VERSION", "dev")
    app.config["CHAOS_ENABLED"] = os.environ.get("CHAOS_ENABLED", "false").lower() == "true"
    app.config["HEALTH_BROKEN"] = False

    db = Database(database_url or os.environ.get("DATABASE_URL", "sqlite:///canteen.db"))
    db.init_schema()
    app.db = db

    # ---- metrics wiring ----------------------------------------------------
    metrics.APP_INFO.labels(version=app.config["VERSION"]).set(1)
    metrics.APP_HEALTHY.set(1)

    def safe(fn):
        def wrapped():
            try:
                return fn()
            except Exception:  # noqa: BLE001 - DB down: report "no data"
                return float("nan")
        return wrapped

    metrics.ORDERS_PENDING.set_function(safe(lambda: db.query(
        "SELECT COUNT(*) AS n FROM orders WHERE status IN ('placed', 'preparing')")[0]["n"]))
    metrics.ORDERS_TODAY.set_function(safe(lambda: db.query(
        "SELECT COUNT(*) AS n FROM orders WHERE created_at >= ?", (start_of_today(),))[0]["n"]))
    metrics.REVENUE_TODAY.set_function(safe(lambda: db.query(
        "SELECT COALESCE(SUM(amount), 0) AS n FROM orders WHERE created_at >= ?",
        (start_of_today(),))[0]["n"]))

    @app.before_request
    def start_timer():
        request._start = time.perf_counter()

    @app.after_request
    def record_request(response):
        endpoint = request.url_rule.rule if request.url_rule else "unknown"
        if endpoint != "/metrics":
            metrics.HTTP_REQUESTS.labels(request.method, endpoint, response.status_code).inc()
            metrics.HTTP_LATENCY.labels(endpoint).observe(
                time.perf_counter() - getattr(request, "_start", time.perf_counter()))
        return response

    @app.context_processor
    def inject_globals():
        return {"version": app.config["VERSION"], "chaos": app.config["CHAOS_ENABLED"]}

    # ---- business logic ------------------------------------------------------
    def place_order(name, item, quantity):
        name = (name or "").strip()[:40]
        if not name:
            raise ValueError("Please enter your name.")
        if item not in MENU:
            raise ValueError("Please choose an item from the menu.")
        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            raise ValueError("Quantity must be a number.")
        if not 1 <= quantity <= 10:
            raise ValueError("Quantity must be between 1 and 10.")

        amount = MENU[item]["price"] * quantity
        row = db.query(
            "INSERT INTO orders (student_name, item, quantity, amount, status, created_at) "
            "VALUES (?, ?, ?, ?, 'placed', ?) RETURNING id",
            (name, item, quantity, amount, time.time()),
        )[0]
        metrics.ORDERS_PLACED.labels(item=item).inc(quantity)
        metrics.REVENUE.inc(amount)
        return {"id": row["id"], "item": item, "quantity": quantity,
                "amount": amount, "status": "placed"}

    def advance_order(order_id):
        rows = db.query("SELECT * FROM orders WHERE id = ?", (order_id,))
        if not rows:
            return None
        order = rows[0]
        new_status = NEXT_STATUS.get(order["status"])
        if new_status is None:
            return order  # already collected
        if new_status == "ready":
            now = time.time()
            db.execute("UPDATE orders SET status = ?, ready_at = ? WHERE id = ?",
                       (new_status, now, order_id))
            metrics.ORDERS_READY.inc()
            metrics.PREP_TIME.observe(now - order["created_at"])
        else:
            db.execute("UPDATE orders SET status = ? WHERE id = ?", (new_status, order_id))
        order["status"] = new_status
        return order

    def list_orders(statuses, limit=50):
        marks = ", ".join("?" for _ in statuses)
        return db.query(
            f"SELECT * FROM orders WHERE status IN ({marks}) ORDER BY id DESC LIMIT ?",
            (*statuses, limit),
        )

    # ---- web pages -------------------------------------------------------------
    @app.get("/")
    def index():
        recent = db.query("SELECT * FROM orders ORDER BY id DESC LIMIT 12")
        return render_template("index.html", menu=MENU, recent=recent)

    @app.post("/order")
    def order_form():
        try:
            order = place_order(request.form.get("name"), request.form.get("item"),
                                request.form.get("quantity", 1))
            flash(f"Order #{order['id']} placed! {order['quantity']} × {order['item']} "
                  f"= ₹{order['amount']}. Watch the board below.", "success")
        except ValueError as err:
            flash(str(err), "error")
        return redirect(url_for("index"))

    @app.get("/kitchen")
    def kitchen():
        active = list(reversed(list_orders(("placed", "preparing", "ready"), limit=100)))
        columns = {s: [o for o in active if o["status"] == s]
                   for s in ("placed", "preparing", "ready")}
        return render_template("kitchen.html", columns=columns, now=time.time())

    @app.post("/kitchen/<int:order_id>/advance")
    def kitchen_advance(order_id):
        advance_order(order_id)
        return redirect(url_for("kitchen"))

    # ---- JSON API (used by the lunch-rush simulator) ----------------------------
    @app.get("/api/menu")
    def api_menu():
        return jsonify(MENU)

    @app.post("/api/orders")
    def api_place_order():
        data = request.get_json(silent=True) or {}
        try:
            return jsonify(place_order(data.get("name"), data.get("item"),
                                       data.get("quantity", 1))), 201
        except ValueError as err:
            return jsonify({"error": str(err)}), 400

    @app.get("/api/orders")
    def api_list_orders():
        status = request.args.get("status")
        statuses = (status,) if status else ("placed", "preparing", "ready", "collected")
        return jsonify(list_orders(statuses, limit=int(request.args.get("limit", 50))))

    @app.post("/api/orders/<int:order_id>/advance")
    def api_advance(order_id):
        order = advance_order(order_id)
        if order is None:
            return jsonify({"error": "order not found"}), 404
        return jsonify(order)

    # ---- operations endpoints ------------------------------------------------------
    @app.get("/health")
    def health():
        problems = []
        if app.config["HEALTH_BROKEN"]:
            problems.append("health manually broken (chaos test)")
        try:
            db.ping()
        except Exception as exc:  # noqa: BLE001
            problems.append(f"database unreachable: {exc.__class__.__name__}")
        healthy = not problems
        metrics.APP_HEALTHY.set(1 if healthy else 0)
        body = {"status": "ok" if healthy else "unhealthy",
                "version": app.config["VERSION"], "problems": problems}
        return jsonify(body), 200 if healthy else 503

    @app.get("/metrics")
    def prometheus_metrics():
        return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

    # ---- chaos endpoints for the self-healing demo ------------------------------
    @app.post("/admin/crash")
    def crash():
        if not app.config["CHAOS_ENABLED"]:
            return jsonify({"error": "chaos endpoints disabled"}), 403

        def die():
            # In Docker, gunicorn's master process is PID 1. Stopping it stops
            # the container, and Docker's restart policy brings it back.
            if os.getpid() != 1 and os.path.exists("/.dockerenv"):
                os.kill(1, signal.SIGINT)
            os._exit(1)

        threading.Timer(0.5, die).start()
        flash("💥 App crashed on purpose! Refresh in a few seconds - Docker restarts it.",
              "error")
        return redirect(url_for("kitchen"))

    @app.post("/admin/break-health")
    def break_health():
        if not app.config["CHAOS_ENABLED"]:
            return jsonify({"error": "chaos endpoints disabled"}), 403
        app.config["HEALTH_BROKEN"] = True
        metrics.APP_HEALTHY.set(0)
        flash("🩺 Health check broken! In ~20s Docker marks the app unhealthy and "
              "autoheal restarts it.", "error")
        return redirect(url_for("kitchen"))

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)), debug=True)
