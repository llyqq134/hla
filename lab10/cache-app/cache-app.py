import json
import os
import time
from collections import deque
from threading import BoundedSemaphore, Lock
from uuid import uuid4

import pika
import redis
from flask import Flask, Response, g, jsonify, request
from prometheus_client import Counter, Gauge, Histogram, generate_latest
from psycopg import Error
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout
from shared import resilience
from shared.compute import count_duplicates
from shared.tasks import run_task

app = Flask(__name__)

PROTECTION_MODE = os.getenv("PROTECTION_MODE", "none").strip().lower()
if PROTECTION_MODE not in {"none", "rate", "backpressure"}:
    raise ValueError("PROTECTION_MODE must be none, rate or backpressure")

request_times = deque()
rate_lock = Lock()
slots = BoundedSemaphore(5)

REQUESTS_SUCCESS = Counter(
    "app_requests_success_total", "Successful API requests", ["mode", "status"]
)
REQUESTS_REJECTED = Counter(
    "app_requests_rejected_total", "Requests rejected by overload protection",
    ["mode", "status"],
)
ACTIVE_REQUESTS = Gauge(
    "app_active_requests", "Admitted requests in progress", ["mode"]
).labels(PROTECTION_MODE)
REQUEST_DURATION = Histogram(
    "app_request_duration_seconds", "API request duration including admission checks",
    ["mode", "status"],
    buckets=(0.001, 0.005, 0.01, 0.05, 0.1, 0.25, 0.5, 0.505, 0.51,
             0.55, 0.6, 0.75, 1, 2, 5, 10, 30, 60),
)

for status in ("200", "202"):
    REQUESTS_SUCCESS.labels(PROTECTION_MODE, status)
for status in ("429", "503"):
    REQUESTS_REJECTED.labels(PROTECTION_MODE, status)


@app.before_request
def check_capacity():
    if request.endpoint not in {
        "task_sync", "task_async", "get_orders", "get_data", "recommendations", "compute", "io"
    }:
        return

    g.request_started = time.perf_counter()
    if PROTECTION_MODE == "rate":
        with rate_lock:
            now = time.monotonic()
            while request_times and request_times[0] <= now - 1:
                request_times.popleft()
            if len(request_times) >= 50:
                REQUESTS_REJECTED.labels(PROTECTION_MODE, "429").inc()
                return jsonify(error="Too many requests"), 429
            request_times.append(now)
    elif PROTECTION_MODE == "backpressure":
        if not slots.acquire(blocking=False):
            REQUESTS_REJECTED.labels(PROTECTION_MODE, "503").inc()
            return jsonify(error="Service unavailable"), 503
        g.has_slot = True

    ACTIVE_REQUESTS.inc()
    g.active_request = True


@app.after_request
def record_response(response):
    if "request_started" in g:
        status = str(response.status_code)
        elapsed = time.perf_counter() - g.request_started
        REQUEST_DURATION.labels(PROTECTION_MODE, status).observe(elapsed)
        if request.endpoint == "recommendations":
            resilience.DURATION.labels(resilience.MODE, status).observe(elapsed)
        if 200 <= response.status_code < 300:
            REQUESTS_SUCCESS.labels(PROTECTION_MODE, status).inc()
    return response


@app.teardown_request
def release_capacity(error):
    if g.pop("active_request", False):
        ACTIVE_REQUESTS.dec()
    if g.pop("has_slot", False):
        slots.release()


TASK_QUEUE = "tasks"
TASKS_ACCEPTED = Counter("app_tasks_accepted_total", "Accepted tasks", ["mode"])
for mode in ("sync", "async"):
    TASKS_ACCEPTED.labels(mode)


@app.post("/task/sync")
def task_sync():
    task_id = str(uuid4())
    TASKS_ACCEPTED.labels("sync").inc()
    run_task("sync", time.time())
    return jsonify(task_id=task_id, status="completed")


@app.post("/task/async")
def task_async():
    task_id = str(uuid4())
    message = {"task_id": task_id, "created_at": time.time()}
    try:
        parameters = pika.ConnectionParameters(
            host=os.environ.get("RABBITMQ_HOST", "rabbitmq-service"),
            credentials=pika.PlainCredentials(
                os.environ["RABBITMQ_USER"],
                os.environ["RABBITMQ_PASSWORD"],
            ),
            socket_timeout=3,
            stack_timeout=5,
            blocked_connection_timeout=5,
        )
        with pika.BlockingConnection(parameters) as connection:
            channel = connection.channel()
            channel.queue_declare(queue=TASK_QUEUE, durable=True)
            channel.confirm_delivery()
            channel.basic_publish(
                exchange="",
                routing_key=TASK_QUEUE,
                body=json.dumps(message).encode("utf-8"),
                properties=pika.BasicProperties(
                    content_type="application/json", delivery_mode=2
                ),
                mandatory=True,
            )
            TASKS_ACCEPTED.labels("async").inc()
    except (KeyError, pika.exceptions.AMQPError, OSError) as exc:
        app.logger.warning("Task publication failed: %s", type(exc).__name__)
        return jsonify(error="Task queue unavailable"), 503

    return jsonify(task_id=task_id, status="accepted"), 202


REDIS_HOST = os.environ.get("REDIS_HOST", "redis")
CACHE_TTL = int(os.environ.get("CACHE_TTL", 30))
SOURCE_LATENCY = 0.05

redis_client = redis.Redis(
    host=REDIS_HOST,
    port=6379,
    socket_timeout=1,
    socket_connect_timeout=1,
)

CACHE_HITS = Counter("cache_hits_total", "Number of cache hits")
CACHE_MISSES = Counter("cache_misses_total", "Number of cache misses")
SOURCE_REQUESTS = Counter(
    "source_requests_total", "Number of requests to the main data source"
)
HTTP_REQUESTS = Counter(
    "app_http_requests_total",
    "Total HTTP requests",
    ["mode", "status"],
)
HTTP_DURATION = Histogram(
    "app_http_request_duration_seconds",
    "HTTP request duration",
    ["mode"],
)
COMPUTE_DURATION = Histogram(
    "app_compute_duration_seconds",
    "Elapsed time spent counting equal pairs",
    buckets=(0.00001, 0.00005, 0.0001, 0.00025, 0.0005, 0.001, 0.005, 0.01,
             0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60),
)
IO_DURATION = Histogram(
    "app_io_duration_seconds",
    "Elapsed time spent waiting for simulated I/O",
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 0.51, 0.75, 1, 1.01, 1.1,
             1.5, 2, 2.01, 3, 5, 5.01, 10, 10.1, 15),
)
DB_QUERY_DURATION = Histogram(
    "app_db_query_duration_seconds",
    "Time spent executing a PostgreSQL query and fetching its rows",
    buckets=(
        0.00025, 0.0005, 0.001, 0.0025, 0.005, 0.01, 0.025,
        0.05, 0.1, 0.25, 0.5, 1, 2.5, 5,
    ),
)


SELECT_ORDERS = """
    SELECT id, customer_id, amount, status, created_at
    FROM orders
    WHERE customer_id = %s
    ORDER BY id
"""

database_url = os.environ.get("DATABASE_URL")
pool = (
    ConnectionPool(database_url, min_size=0, max_size=4, timeout=3, open=True)
    if database_url
    else None
)


@app.get("/orders")
def get_orders():
    customer_id = request.args.get("customer_id", type=int)
    if customer_id is None or not 1 <= customer_id <= 2_147_483_647:
        return jsonify(error="customer_id must be a positive 32-bit integer"), 400

    if pool is None:
        app.logger.error("DATABASE_URL is not configured")
        return jsonify(error="Database unavailable"), 503

    try:
        with pool.connection() as conn:
            with conn.cursor(row_factory=dict_row) as cursor:
                with DB_QUERY_DURATION.time():
                    cursor.execute(SELECT_ORDERS, (customer_id,))
                    rows = cursor.fetchall()
    except (Error, PoolTimeout) as exc:
        app.logger.error("Unable to read orders: %s", type(exc).__name__)
        return jsonify(error="Database unavailable"), 503

    for row in rows:
        row["created_at"] = row["created_at"].isoformat()

    return jsonify(orders=rows)


def fetch_from_source(item_id):
    SOURCE_REQUESTS.inc()
    time.sleep(SOURCE_LATENCY)
    return f"value-for-item-{item_id}"


@app.route("/data/<item_id>")
def get_data(item_id):
    mode = request.args.get("cache", "off")
    start = time.perf_counter()

    if mode == "on":
        key = f"product:{item_id}"
        try:
            cached = redis_client.get(key)
        except redis.exceptions.RedisError:
            status = 503
            HTTP_REQUESTS.labels(mode=mode, status=str(status)).inc()
            HTTP_DURATION.labels(mode=mode).observe(time.perf_counter() - start)
            return jsonify(error="Redis unavailable"), status

        if cached is not None:
            CACHE_HITS.inc()
            value = cached.decode("utf-8")
        else:
            CACHE_MISSES.inc()
            value = fetch_from_source(item_id)
            try:
                redis_client.set(key, value, ex=CACHE_TTL)
            except redis.exceptions.RedisError:
                status = 503
                HTTP_REQUESTS.labels(mode=mode, status=str(status)).inc()
                HTTP_DURATION.labels(mode=mode).observe(time.perf_counter() - start)
                return jsonify(error="Redis unavailable"), status
    else:
        value = fetch_from_source(item_id)

    status = 200
    HTTP_REQUESTS.labels(mode=mode, status=str(status)).inc()
    HTTP_DURATION.labels(mode=mode).observe(time.perf_counter() - start)
    return jsonify(id=item_id, value=value, mode=mode), status


@app.get("/recommendations")
def recommendations():
    return jsonify(resilience.get_recommendations())


@app.get("/compute")
def compute():
    try:
        size = int(request.args.get("size", "1000"))
    except ValueError:
        return jsonify(error="size must be an integer"), 400
    if not 1 <= size <= 10000:
        return jsonify(error="size must be between 1 and 10000"), 400

    numbers = [i % 100 for i in range(size)]
    with COMPUTE_DURATION.time():
        result = count_duplicates(numbers)
    return jsonify(size=size, duplicates=result)


@app.get("/io")
def io():
    try:
        delay = float(request.args.get("delay", "1"))
    except ValueError:
        return jsonify(error="delay must be a number in seconds"), 400
    if not 0 <= delay <= 10:
        return jsonify(error="delay must be between 0 and 10 seconds"), 400

    with IO_DURATION.time():
        time.sleep(delay)
    return jsonify(delay=delay, status="completed")


@app.route("/health")
def health():
    return Response("OK", status=200)


@app.route("/metrics")
def metrics():
    return generate_latest(), 200, {"Content-Type": "text/plain"}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)
