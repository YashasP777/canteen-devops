"""Lunch-rush simulator.

Plays two roles at the same time:
  * hungry students placing orders (slow start -> big rush -> calm down)
  * the kitchen, which can only cook a limited number of orders at once

Because orders arrive faster than the kitchen can cook during the peak, the
queue grows, the KitchenOverloaded alert fires, and the Grafana graphs spike.
Uses only the Python standard library, so no pip install is needed.

Run with:  docker compose --profile demo run --rm lunch-rush
"""
import json
import math
import os
import random
import threading
import time
import urllib.request

BASE = os.environ.get("TARGET_URL", "http://localhost:8080").rstrip("/")
DURATION = int(os.environ.get("DURATION_SECONDS", "120"))
PEAK_ORDERS_PER_SEC = float(os.environ.get("PEAK_ORDERS_PER_SEC", "0.8"))
KITCHEN_STOVES = int(os.environ.get("KITCHEN_STOVES", "10"))   # orders cooked at once
COOK_SECONDS = (10, 25)                                         # random cook time range

NAMES = ["Aarav", "Priya", "Rohan", "Ananya", "Vikram", "Sneha", "Arjun", "Diya",
         "Karthik", "Meera", "Rahul", "Isha", "Aditya", "Kavya", "Nikhil", "Pooja"]
# Popular items appear more often
ITEMS = (["Masala Dosa"] * 5 + ["Veg Biryani"] * 4 + ["Masala Chai"] * 4 +
         ["Samosa"] * 3 + ["Paneer Roll"] * 2 + ["Cold Coffee"] * 2 +
         ["Idli Vada"] * 2 + ["Veg Noodles"])

stop_students = threading.Event()
stats = {"placed": 0, "failed": 0, "ready": 0}


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as res:
        return json.loads(res.read() or "null")


def wait_for_app():
    for _ in range(30):
        try:
            call("GET", "/health")
            return
        except Exception:  # noqa: BLE001
            print("Waiting for the app to be reachable...", flush=True)
            time.sleep(2)
    raise SystemExit(f"App not reachable at {BASE}")


def students():
    """Orders arrive following a bell curve: quiet -> rush -> quiet."""
    start = time.time()
    while not stop_students.is_set():
        progress = (time.time() - start) / DURATION
        if progress >= 1:
            break
        rate = 0.15 + PEAK_ORDERS_PER_SEC * math.sin(math.pi * progress) ** 2
        try:
            call("POST", "/api/orders", {
                "name": random.choice(NAMES),
                "item": random.choice(ITEMS),
                "quantity": random.choices([1, 2, 3], weights=[6, 3, 1])[0],
            })
            stats["placed"] += 1
        except Exception:  # noqa: BLE001 - app may be restarting during chaos tests
            stats["failed"] += 1
        time.sleep(random.expovariate(rate))


def kitchen(stop_kitchen):
    cooking = {}          # order id -> time it will be ready
    collecting = {}       # order id -> time student picks it up
    while not stop_kitchen.is_set():
        now = time.time()
        try:
            # 1. start cooking new orders if a stove is free (oldest first)
            free = KITCHEN_STOVES - len(cooking)
            if free > 0:
                waiting = sorted(call("GET", "/api/orders?status=placed&limit=200"),
                                 key=lambda o: o["id"])
                for order in waiting[:free]:
                    call("POST", f"/api/orders/{order['id']}/advance")
                    cooking[order["id"]] = now + random.uniform(*COOK_SECONDS)
            # 2. finished cooking -> ready
            for oid, done_at in list(cooking.items()):
                if now >= done_at:
                    call("POST", f"/api/orders/{oid}/advance")
                    del cooking[oid]
                    collecting[oid] = now + random.uniform(3, 10)
                    stats["ready"] += 1
            # 3. students collect their food
            for oid, pick_at in list(collecting.items()):
                if now >= pick_at:
                    call("POST", f"/api/orders/{oid}/advance")
                    del collecting[oid]
        except Exception:  # noqa: BLE001
            cooking.clear()  # app restarted; pick orders up again from the DB
            time.sleep(2)
        time.sleep(1)


def pending():
    return (len(call("GET", "/api/orders?status=placed&limit=500")) +
            len(call("GET", "/api/orders?status=preparing&limit=500")))


def main():
    wait_for_app()
    print(f"🍛 Lunch rush started for {DURATION}s against {BASE}", flush=True)
    print("   Open Grafana (http://localhost:3000) and watch the graphs!\n", flush=True)

    stop_kitchen = threading.Event()
    kitchen_thread = threading.Thread(target=kitchen, args=(stop_kitchen,), daemon=True)
    student_threads = [threading.Thread(target=students, daemon=True) for _ in range(2)]
    kitchen_thread.start()
    for t in student_threads:
        t.start()

    start = time.time()
    try:
        while any(t.is_alive() for t in student_threads):
            time.sleep(5)
            try:
                queue = pending()
            except Exception:  # noqa: BLE001
                queue = "?"
            print(f"  t={int(time.time() - start):>3}s  placed={stats['placed']:<4} "
                  f"ready={stats['ready']:<4} waiting={queue}", flush=True)

        print("\n🧹 Rush over - kitchen is clearing the backlog...", flush=True)
        deadline = time.time() + 180
        while time.time() < deadline:
            try:
                queue = pending()
            except Exception:  # noqa: BLE001
                queue = -1
            print(f"  waiting={queue}", flush=True)
            if queue == 0:
                break
            time.sleep(5)
    except KeyboardInterrupt:
        print("\nStopped by user.")
    finally:
        stop_students.set()
        stop_kitchen.set()

    print(f"\n✅ Done. Orders placed: {stats['placed']}, served: {stats['ready']}, "
          f"failed requests: {stats['failed']}")


if __name__ == "__main__":
    main()
