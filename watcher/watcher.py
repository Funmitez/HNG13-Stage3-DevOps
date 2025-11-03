import time
import os
from collections import deque

# Configuration from environment
SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL")
ERROR_RATE_THRESHOLD = float(os.getenv("ERROR_RATE_THRESHOLD", 2))
WINDOW_SIZE = int(os.getenv("WINDOW_SIZE", 200))
ALERT_COOLDOWN_SEC = int(os.getenv("ALERT_COOLDOWN_SEC", 300))
ACTIVE_POOL = os.getenv("ACTIVE_POOL", "blue")

# Log file location inside container
LOG_FILE = "/var/log/nginx/access.log"

# Rolling window for 5xx errors
error_window = deque(maxlen=WINDOW_SIZE)
last_alert_time = 0
last_pool = ACTIVE_POOL

def parse_log_line(line):
    """
    Parse nginx log line (assumes custom format: pool release status ...)
    Example log: blue stage2-blue 200 0.005 0.004 127.0.0.1
    """
    parts = line.strip().split()
    if len(parts) < 6:
        return None
    return {
        "pool": parts[0],
        "release": parts[1],
        "status": int(parts[2]),
        "request_time": float(parts[3]),
        "upstream_time": float(parts[4]),
        "upstream": parts[5]
    }

def send_alert(message):
    """
    Dummy alert function: prints to console instead of posting to Slack
    """
    global last_alert_time
    now = time.time()
    if now - last_alert_time < ALERT_COOLDOWN_SEC:
        return
    last_alert_time = now
    print(f"[ALERT] {message}")

def monitor_logs():
    global last_pool
    print("Watcher started, monitoring Nginx logs...")
    while True:
        if not os.path.exists(LOG_FILE):
            time.sleep(1)
            continue
        with open(LOG_FILE) as f:
            # Seek to the end to monitor new lines
            f.seek(0,2)
            while True:
                line = f.readline()
                if not line:
                    time.sleep(0.5)
                    continue
                log = parse_log_line(line)
                if not log:
                    continue

                # Check pool change
                current_pool = log["pool"]
                if current_pool != last_pool:
                    send_alert(f"Failover detected: {last_pool} → {current_pool}")
                    last_pool = current_pool

                # Check error rate
                status = log["status"]
                error_window.append(1 if 500 <= status < 600 else 0)
                if len(error_window) == WINDOW_SIZE:
                    error_rate = sum(error_window)/WINDOW_SIZE*100
                    if error_rate > ERROR_RATE_THRESHOLD:
                        send_alert(f"High error rate detected: {error_rate:.2f}% over last {WINDOW_SIZE} requests")
                        error_window.clear()

if __name__ == "__main__":
    monitor_logs()
