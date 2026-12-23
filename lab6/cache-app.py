import os
import time

import redis
from flask import Flask, Response, jsonify, request
from prometheus_client import Counter, Histogram, generate_latest
from psycopg import Error
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

app = Flask(__name__)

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


@app.route("/health")
def health():
    return Response("OK", status=200)


@app.route("/metrics")
def metrics():
    return generate_latest(), 200, {"Content-Type": "text/plain"}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)

@app.route('/fail')
def fail():
    with LATENCY.labels(endpoint='/fail').time():
        if random.random() < 0.3:
            resp = Response("Internal error", status=500)
        else:
            resp = Response("OK")
        REQUESTS.labels(method='GET', endpoint='/fail', status=str(resp.status_code)).inc()
        return resp

@app.route('/')
def index():
    with LATENCY.labels(endpoint='/').time():
        resp = Response("Hello from app!")
        REQUESTS.labels(method='GET', endpoint='/', status=str(resp.status_code)).inc()
        return resp
