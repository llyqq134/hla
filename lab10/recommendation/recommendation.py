import os
import time

from flask import Flask, jsonify

app = Flask(__name__)
MODE = os.getenv("RECOMMENDATION_MODE", "normal").strip().lower()
if MODE not in {"normal", "slow", "error"}:
    raise ValueError("RECOMMENDATION_MODE must be normal, slow or error")


@app.get("/recommendations")
def recommendations():
    if MODE == "error":
        return jsonify(error="Recommendations unavailable"), 503
    if MODE == "slow":
        time.sleep(1)
    return jsonify(recommendations=[1, 2, 3])


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8002)
