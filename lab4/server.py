import hashlib
import os
import random
import time

from flask import Flask, Response, jsonify, request
from prometheus_client import Counter, Histogram, generate_latest

app = Flask(__name__)
REQUESTS = Counter('http_requests_total', 'Total requests', ['method', 'endpoint', 'status'])
LATENCY = Histogram('http_request_duration_seconds', 'Request latency', ['endpoint'])

WORK_REQUESTS = Counter(
    "work_requests_total",
    "Number of completed work requests",
    ["pod"]
)
WORK_DURATION = Histogram(
    "work_duration_seconds",
    "Duration of CPU-bound work",
    ["pod"]
)
POD_NAME = os.environ.get("HOSTNAME", "unknown")

@app.route('/')
def index():
    with LATENCY.labels(endpoint='/').time():
        resp = Response("Hello from app!")
        REQUESTS.labels(method='GET', endpoint='/', status=str(resp.status_code)).inc()
        return resp

@app.route('/fail')
def fail():
    with LATENCY.labels(endpoint='/fail').time():
        if random.random() < 0.3:
            resp = Response("Internal error", status=500)
        else:
            resp = Response("OK")
        REQUESTS.labels(method='GET', endpoint='/fail', status=str(resp.status_code)).inc()
        return resp

@app.route("/work")
@app.route("/compute")
def work():
    iterations = request.args.get(
        "iterations", default=20000, type=int
    )
    if iterations is None or not 1000 <= iterations <= 100000:
        return jsonify(error="Invalid iterations"), 400
    start = time.perf_counter()
    data = b"highload"
    for _ in range(iterations):
        data = hashlib.sha256(data).digest()
    duration = time.perf_counter() - start
    WORK_REQUESTS.labels(pod=POD_NAME).inc()
    WORK_DURATION.labels(pod=POD_NAME).observe(duration)
    return jsonify(
        pod=POD_NAME,
        duration=duration,
        result=data.hex()
    )

@app.route('/metrics')
def metrics():
      return generate_latest(), 200, {'Content-Type': 'text/plain'}
