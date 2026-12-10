#!/usr/bin/env python3
"""
Daily yen -> baht rate report, for GitHub Actions.

Each run fetches the JPY/THB rate once and sends ONE push notification (via ntfy)
showing the rate both before the offset (market rate) and after the offset
(the Fujiking-style rate). The notification is sent at high priority if the
rate with offset is at or below TARGET.

Settings come from environment variables (set in the workflow file / repo secrets):
    NTFY_TOPIC  (secret) your ntfy topic name
    TARGET      "reached" when 1 JPY <= this many THB, compared on the with-offset rate (default 0.230)
    OFFSET      Fujiking rate minus market rate (default 0)
    CLICK_URL   page opened when you tap the notification (default Fujiking home)
"""

import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

TARGET = float(os.environ.get("TARGET", "0.230"))
OFFSET = float(os.environ.get("OFFSET", "0"))
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
CLICK_URL = os.environ.get("CLICK_URL", "https://app.fujiking.co/home").strip()

BANGKOK = timezone(timedelta(hours=7))

SOURCES = [
    ("open.er-api.com", "https://open.er-api.com/v6/latest/JPY", lambda d: d["rates"]["THB"]),
    ("frankfurter.app", "https://api.frankfurter.app/latest?from=JPY&to=THB", lambda d: d["rates"]["THB"]),
]


def http_get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "yen-alert/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def get_rate():
    """Return (market_rate, source_name). Tries each source until one works."""
    last_err = None
    for name, url, pick in SOURCES:
        try:
            return float(pick(http_get_json(url))), name
        except Exception as e:  # noqa: BLE001
            last_err = e
    raise RuntimeError(f"all rate sources failed: {last_err}")


def notify(title, message, priority="default", click=None):
    headers = {"Title": title, "Priority": priority, "Tags": "yen,moneybag"}
    if click:
        headers["Click"] = click
    req = urllib.request.Request(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=message.encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        r.read()


def build_report(market, source):
    adjusted = market + OFFSET
    reached = adjusted <= TARGET
    stamp = datetime.now(BANGKOK).strftime("%d %b %Y, %H:%M")

    lines = [
        f"Before offset (market): 1 JPY = {market:.4f} THB",
        f"After offset ({OFFSET:+.4f}):   1 JPY = {adjusted:.4f} THB",
        f"1,000 JPY = {market * 1000:.1f} THB before, {adjusted * 1000:.1f} THB after",
        "",
        f"Target {TARGET:.3f}: " + ("REACHED, the yen is cheap" if reached else f"not reached yet ({adjusted - TARGET:+.4f} away)"),
    ]
    if OFFSET == 0:
        lines.append("(Offset is 0, so both rates are the same.)")
    lines.append(f"Source: {source} | {stamp} Bangkok")

    title = f"Yen today: {adjusted:.4f} THB" + (" - target reached!" if reached else "")
    return title, "\n".join(lines), ("high" if reached else "default")


def main():
    if not NTFY_TOPIC:
        print("NTFY_TOPIC secret is not set. Add it in the repo's Settings > Secrets and variables > Actions.")
        sys.exit(1)

    if "--test" in sys.argv:
        notify("Yen alert test", "If you see this, phone notifications are working.")
        print("Test notification sent.")
        return

    try:
        market, source = get_rate()
    except Exception as e:  # noqa: BLE001
        print(f"Could not get the rate: {e}")
        notify("Yen rate check failed", f"Could not get today's rate.\n{e}")
        return

    print(f"market={market:.6f} offset={OFFSET:+.6f} adjusted={market + OFFSET:.6f} source={source}")
    title, body, priority = build_report(market, source)
    print(body)
    notify(title, body, priority=priority, click=CLICK_URL)
    print("Notification sent.")


if __name__ == "__main__":
    main()
