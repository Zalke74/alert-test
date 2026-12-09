#!/usr/bin/env python3
"""
Yen -> Baht rate alert, cloud version for GitHub Actions.
Each run checks the JPY/THB rate once. If 1 JPY <= TARGET baht, it sends a push
to your phone via ntfy, then remembers (state.json) so it doesn't ping every run.
It re-arms once the rate rises back above TARGET + 1%.

Settings come from environment variables (set in the workflow file / repo secrets):
    NTFY_TOPIC  (secret) your ntfy topic name
    TARGET      alert when 1 JPY <= this many THB   (default 0.230)
    OFFSET      Fujiking rate minus market rate     (default 0)
"""

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

TARGET = float(os.environ.get("TARGET", "0.230"))
OFFSET = float(os.environ.get("OFFSET", "0"))
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
STATE_FILE = Path("state.json")

SOURCES = [
    ("open.er-api.com", "https://open.er-api.com/v6/latest/JPY", lambda d: d["rates"]["THB"]),
    ("frankfurter.app", "https://api.frankfurter.app/latest?from=JPY&to=THB", lambda d: d["rates"]["THB"]),
]


def http_get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "yen-alert/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def get_rate():
    last_err = None
    for name, url, pick in SOURCES:
        try:
            return float(pick(http_get_json(url))), name
        except Exception as e:  # noqa: BLE001
            last_err = e
    raise RuntimeError(f"all rate sources failed: {last_err}")


def notify(title, message):
    req = urllib.request.Request(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=message.encode("utf-8"),
        headers={"Title": title, "Priority": "high", "Tags": "yen,moneybag"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        r.read()


def load_armed():
    try:
        return bool(json.loads(STATE_FILE.read_text())["armed"])
    except Exception:  # noqa: BLE001
        return True


def save_armed(armed):
    STATE_FILE.write_text(json.dumps({"armed": armed}) + "\n")


def main():
    if not NTFY_TOPIC:
        print("NTFY_TOPIC secret is not set. Add it in the repo's Settings > Secrets and variables > Actions.")
        sys.exit(1)

    if "--test" in sys.argv:
        notify("Yen alert test", "If you see this, phone notifications are working.")
        print("Test notification sent.")
        return

    try:
        rate, src = get_rate()
    except Exception as e:  # noqa: BLE001
        print(f"Could not get the rate this time: {e}")
        return

    adj = rate + OFFSET
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    print(f"[{stamp}] 1 JPY = {adj:.6f} THB (source: {src}, target <= {TARGET})")

    armed = load_armed()
    if adj <= TARGET and armed:
        notify(
            "Yen is cheap now!",
            f"1 JPY = {adj:.4f} THB (target {TARGET}). 1,000 JPY = {adj * 1000:.1f} THB.",
        )
        print("Notification sent.")
        save_armed(False)
    elif adj > TARGET * 1.01 and not armed:
        print("Rate is back above target, re-arming.")
        save_armed(True)


if __name__ == "__main__":
    main()
