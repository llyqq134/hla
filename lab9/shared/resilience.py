import json
import os
import random
import time
from http.client import HTTPException
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from prometheus_client import Counter, Gauge, Histogram

MODE = os.getenv("RESILIENCE_MODE", "none").strip().lower()
if MODE not in {"none", "timeout", "retry", "breaker"}:
    raise ValueError("RESILIENCE_MODE must be none, timeout, retry or breaker")

URL = os.getenv(
    "RECOMMENDATION_URL",
    "http://cache-app-recommendation-service:8002/recommendations",
)
TIMEOUT = 0.2 if MODE == "timeout" else 3.0
ATTEMPTS = 3 if MODE == "retry" else 1


def counter(name, description):
    return Counter(name, description, ["resilience_mode"]).labels(MODE)


CALLS = counter("app_downstream_requests_total", "Downstream attempts including retries")
RETRIES = counter("app_downstream_retries_total", "Additional attempts")
FAILURES = counter("app_downstream_failures_total", "Failed attempts including timeouts")
TIMEOUTS = counter("app_downstream_timeouts_total", "Timed out attempts")
FALLBACKS = counter("app_fallback_total", "Responses with fallback recommendations")
DURATION = Histogram(
    "app_recommendations_duration_seconds", "API time including retries and fallback",
    ["resilience_mode", "status"],
    buckets=(.005, .01, .025, .05, .1, .2, .21, .25, .5, 1, 1.05, 2, 3, 5, 10, 30, 60),
)
STATE = Gauge(
    "app_circuit_breaker_state", "0 CLOSED, 1 OPEN, 2 HALF_OPEN", ["resilience_mode"]
).labels(MODE)
TRANSITIONS = Counter(
    "app_circuit_breaker_transitions_total", "Transitions into each breaker state", ["state"]
)


class CircuitBreaker:
    def __init__(self):
        self.lock = Lock()
        self.state = "CLOSED"
        self.failures = 0
        self.retry_at = 0
        self.generation = 0

    def transition(self, state):
        self.state = state
        self.generation += 1
        STATE.set({"CLOSED": 0, "OPEN": 1, "HALF_OPEN": 2}[state])
        TRANSITIONS.labels(state).inc()

    def admit(self):
        with self.lock:
            if self.state == "HALF_OPEN":
                return None
            if self.state == "OPEN":
                if time.monotonic() < self.retry_at:
                    return None
                self.transition("HALF_OPEN")
            return self.generation

    def finish(self, generation, success):
        with self.lock:
            # Ignore outstanding calls started before a state transition.
            if generation != self.generation:
                return
            if success:
                self.failures = 0
                if self.state == "HALF_OPEN":
                    self.transition("CLOSED")
            else:
                self.failures += 1
                if self.state == "HALF_OPEN" or self.failures >= 5:
                    self.retry_at = time.monotonic() + 5
                    self.transition("OPEN")


breaker = CircuitBreaker()


def fetch():
    for attempt in range(ATTEMPTS):
        if attempt:
            time.sleep(0.1 * 2 ** (attempt - 1) + random.uniform(0, 0.05))
            RETRIES.inc()
        CALLS.inc()
        try:
            with urlopen(URL, timeout=TIMEOUT) as response:
                data = json.load(response)
            if isinstance(data, dict) and isinstance(data.get("recommendations"), list):
                return data["recommendations"]
            retryable = False
        except HTTPError as exc:
            exc.close()
            retryable = exc.code in {408, 429, 500, 502, 503, 504}
        except (OSError, HTTPException) as exc:
            reason = exc.reason if isinstance(exc, URLError) else exc
            if isinstance(reason, TimeoutError):
                TIMEOUTS.inc()
            retryable = isinstance(reason, (TimeoutError, ConnectionError, HTTPException))
        except ValueError:
            retryable = False
        FAILURES.inc()
        if not retryable:
            break
    return None


def get_recommendations():
    if MODE != "breaker":
        result = fetch()
    else:
        generation = breaker.admit()
        result = None
        if generation is not None:
            try:
                result = fetch()
            finally:
                breaker.finish(generation, result is not None)

    if result is None:
        FALLBACKS.inc()
        return {"recommendations": [10, 20, 30], "fallback": True}
    return {"recommendations": result, "fallback": False}
