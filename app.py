"""
Connection Monitoring Website
Flask backend that runs network checks automatically and serves the dashboard.
"""

import json
import os
import threading
from datetime import datetime
from flask import Flask, jsonify, render_template, request
from apscheduler.schedulers.background import BackgroundScheduler
from check_connections import run_all_checks

app = Flask(__name__)

# In-memory store for check results (last 100 entries)
MAX_HISTORY = 100
check_history = []
latest_result = None
lock = threading.Lock()

# Default check interval in seconds (configurable via API)
check_interval = 60  # 1 minute
scheduler = BackgroundScheduler()
scheduler_started = False


def scheduled_check():
    """Run connection checks and store the result."""
    global latest_result
    result = run_all_checks()
    with lock:
        check_history.insert(0, result)
        if len(check_history) > MAX_HISTORY:
            check_history.pop()
        latest_result = result


def start_scheduler(interval_seconds=60):
    """Start or restart the background scheduler."""
    global scheduler, scheduler_started, check_interval
    check_interval = interval_seconds

    if scheduler.running:
        scheduler.remove_all_jobs()
        scheduler.add_job(
            scheduled_check,
            "interval",
            seconds=interval_seconds,
            id="connection_check",
        )
    else:
        scheduler.add_job(
            scheduled_check,
            "interval",
            seconds=interval_seconds,
            id="connection_check",
        )
        scheduler.start()
        scheduler_started = True


# ─── Routes ──────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/status")
def api_status():
    """Return the most recent check result."""
    with lock:
        result = latest_result
    if result is None:
        return jsonify({"message": "No checks run yet. Click 'Check Now' or wait for the scheduler."}), 202
    return jsonify(result)


@app.route("/api/history")
def api_history():
    """Return the last N check results."""
    limit = int(request.args.get("limit", 20))
    with lock:
        data = check_history[:limit]
    return jsonify(data)


@app.route("/api/check", methods=["POST"])
def api_check():
    """Manually trigger a connection check (runs in background thread)."""
    thread = threading.Thread(target=scheduled_check, daemon=True)
    thread.start()
    return jsonify({"message": "Check started"}), 202


@app.route("/api/settings", methods=["GET"])
def api_settings_get():
    return jsonify({"interval_seconds": check_interval})


@app.route("/api/settings", methods=["POST"])
def api_settings_post():
    """Update the auto-check interval."""
    data = request.get_json(silent=True) or {}
    interval = int(data.get("interval_seconds", check_interval))
    if interval < 10:
        return jsonify({"error": "Minimum interval is 10 seconds"}), 400
    start_scheduler(interval)
    return jsonify({"message": "Interval updated", "interval_seconds": interval})


# ─── Startup ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Run an immediate check on startup
    thread = threading.Thread(target=scheduled_check, daemon=True)
    thread.start()

    # Start the auto-check scheduler (every 60 s by default)
    start_scheduler(check_interval)

    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
