"""
Connection Check Scripts
Runs Internet and WAN link checks and returns structured results.
"""

import platform
import socket
import subprocess
import time
from datetime import datetime, timezone

import requests

# ─── Configurable targets ─────────────────────────────────────────────────────

INTERNET_PING_HOSTS = [
    {"name": "Google DNS", "host": "8.8.8.8"},
    {"name": "Cloudflare DNS", "host": "1.1.1.1"},
    {"name": "OpenDNS", "host": "208.67.222.222"},
]

HTTP_CHECK_URLS = [
    {"name": "Google", "url": "https://www.google.com"},
    {"name": "Cloudflare", "url": "https://www.cloudflare.com"},
]

DNS_LOOKUP_HOSTS = [
    {"name": "google.com", "host": "google.com"},
    {"name": "cloudflare.com", "host": "cloudflare.com"},
]

# WAN gateway — auto-detected or set manually here (None = auto-detect)
WAN_GATEWAY_IP = None


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _ping(host: str, count: int = 3, timeout: int = 3) -> dict:
    """Ping a host and return latency stats (ms) and packet loss %."""
    system = platform.system().lower()
    if system == "windows":
        cmd = ["ping", "-n", str(count), "-w", str(timeout * 1000), host]
    else:
        cmd = ["ping", "-c", str(count), "-W", str(timeout), host]

    try:
        start = time.monotonic()
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout * count + 5
        )
        elapsed = (time.monotonic() - start) * 1000  # ms

        output = result.stdout + result.stderr
        success = result.returncode == 0

        # Parse average RTT
        avg_ms = None
        for line in output.splitlines():
            line_l = line.lower()
            # Linux/macOS: "rtt min/avg/max/mdev = 1.234/2.345/3.456/0.111 ms"
            if "avg" in line_l and "/" in line:
                try:
                    parts = line.split("=")[1].strip().split("/")
                    avg_ms = round(float(parts[1]), 2)
                    break
                except (IndexError, ValueError):
                    pass
            # Windows: "Average = 2ms"
            if "average" in line_l and "=" in line:
                try:
                    avg_ms = float(line.split("=")[1].strip().replace("ms", ""))
                    break
                except ValueError:
                    pass

        if avg_ms is None and success:
            avg_ms = round(elapsed / count, 2)

        # Parse packet loss
        packet_loss = 100
        for line in output.splitlines():
            if "%" in line:
                for token in line.split():
                    if "%" in token:
                        try:
                            packet_loss = float(token.replace("%", "").replace(",", ""))
                            break
                        except ValueError:
                            continue
                break

        return {
            "success": success,
            "avg_ms": avg_ms,
            "packet_loss_pct": packet_loss if not success else packet_loss,
        }

    except subprocess.TimeoutExpired:
        return {"success": False, "avg_ms": None, "packet_loss_pct": 100}
    except Exception as exc:
        return {"success": False, "avg_ms": None, "packet_loss_pct": 100, "error": str(exc)}


def _http_check(url: str, timeout: int = 5) -> dict:
    """Perform an HTTP GET and return status code and latency."""
    try:
        start = time.monotonic()
        resp = requests.get(url, timeout=timeout, allow_redirects=True)
        elapsed_ms = round((time.monotonic() - start) * 1000, 2)
        return {
            "success": resp.status_code < 400,
            "status_code": resp.status_code,
            "latency_ms": elapsed_ms,
        }
    except requests.exceptions.ConnectionError:
        return {"success": False, "status_code": None, "latency_ms": None, "error": "Connection error"}
    except requests.exceptions.Timeout:
        return {"success": False, "status_code": None, "latency_ms": None, "error": "Timeout"}
    except Exception as exc:
        return {"success": False, "status_code": None, "latency_ms": None, "error": str(exc)}


def _dns_lookup(host: str, timeout: int = 3) -> dict:
    """Resolve a hostname and return the IP and latency."""
    try:
        start = time.monotonic()
        ip = socket.gethostbyname(host)
        elapsed_ms = round((time.monotonic() - start) * 1000, 2)
        return {"success": True, "ip": ip, "latency_ms": elapsed_ms}
    except socket.gaierror as exc:
        return {"success": False, "ip": None, "latency_ms": None, "error": str(exc)}


def _get_default_gateway() -> str | None:
    """Return the default gateway IP on Linux/macOS or Windows."""
    try:
        system = platform.system().lower()
        if system == "windows":
            result = subprocess.run(
                ["ipconfig"], capture_output=True, text=True, timeout=5
            )
            for line in result.stdout.splitlines():
                if "Default Gateway" in line and ":" in line:
                    gw = line.split(":")[-1].strip()
                    if gw:
                        return gw
        else:
            result = subprocess.run(
                ["ip", "route", "show", "default"],
                capture_output=True, text=True, timeout=5,
            )
            for line in result.stdout.splitlines():
                parts = line.split()
                if len(parts) >= 3 and parts[0] == "default":
                    return parts[2]  # via <gateway>
    except Exception:
        pass
    return None


# ─── Main check function ──────────────────────────────────────────────────────

def run_all_checks() -> dict:
    """Run all connection checks and return a structured result dict."""
    timestamp = datetime.now(timezone.utc).isoformat()

    # 1. Ping checks (Internet reachability)
    ping_results = []
    for target in INTERNET_PING_HOSTS:
        result = _ping(target["host"])
        ping_results.append({"name": target["name"], "host": target["host"], **result})

    # 2. HTTP checks
    http_results = []
    for target in HTTP_CHECK_URLS:
        result = _http_check(target["url"])
        http_results.append({"name": target["name"], "url": target["url"], **result})

    # 3. DNS checks
    dns_results = []
    for target in DNS_LOOKUP_HOSTS:
        result = _dns_lookup(target["host"])
        dns_results.append({"name": target["name"], "host": target["host"], **result})

    # 4. WAN gateway check
    gateway_ip = WAN_GATEWAY_IP or _get_default_gateway()
    if gateway_ip:
        gw_result = _ping(gateway_ip, count=2, timeout=2)
        wan_result = {"gateway_ip": gateway_ip, **gw_result}
    else:
        wan_result = {"gateway_ip": None, "success": False, "avg_ms": None,
                      "packet_loss_pct": 100, "error": "Gateway not found"}

    # ─── Overall status ───────────────────────────────────────────────────
    internet_ok = any(r["success"] for r in ping_results)
    http_ok = any(r["success"] for r in http_results)
    dns_ok = any(r["success"] for r in dns_results)
    wan_ok = wan_result.get("success", False)

    if internet_ok and http_ok and dns_ok and wan_ok:
        overall = "ok"
    elif internet_ok or http_ok:
        overall = "degraded"
    else:
        overall = "down"

    return {
        "timestamp": timestamp,
        "overall": overall,
        "internet": {
            "status": "ok" if internet_ok else "down",
            "ping": ping_results,
            "http": http_results,
            "dns": dns_results,
        },
        "wan": {
            "status": "ok" if wan_ok else "down",
            "gateway": wan_result,
        },
    }


if __name__ == "__main__":
    import json
    print(json.dumps(run_all_checks(), indent=2))
