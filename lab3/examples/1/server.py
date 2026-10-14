import random

from flask import Flask, Response
from prometheus_client import Counter, Histogram, generate_latest

app = Flask(__name__)
REQUESTS = Counter('http_requests_total', 'Total requests', ['method', 'endpoint', 'status'])
LATENCY = Histogram('http_request_duration_seconds', 'Request latency', ['endpoint'])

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

@app.route('/metrics')
def metrics():
    return generate_latest(), 200, {'Content-Type': 'text/plain'}
