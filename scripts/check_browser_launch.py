#!/usr/bin/env python3
"""Check that the widget can keep its dedicated Falkon process open."""

import json
import time
import urllib.request
from pathlib import Path


config = json.loads((Path.home() / ".config/limity-ai-widget/config.json").read_text())
base = f"http://127.0.0.1:{config['port']}"


def call(path, method="GET"):
    request = urllib.request.Request(
        base + path, method=method, headers={"X-Limity-Token": config["token"]}
    )
    with urllib.request.urlopen(request, timeout=4) as response:
        return json.load(response)


if call("/status")["browserOpen"]:
    print("SKIP: dedykowany Falkon jest już otwarty")
    raise SystemExit(2)

call("/open?service=claude", "POST")
time.sleep(4)
if not call("/status")["browserOpen"]:
    print("RED: Falkon zakończył się w ciągu 4 sekund od otwarcia przez widget")
    raise SystemExit(1)

print("GREEN: Falkon pozostał otwarty przez 4 sekundy")
call("/finish", "POST")
deadline = time.monotonic() + 8
while time.monotonic() < deadline:
    if not call("/status")["browserOpen"]:
        print("GREEN: widget zamknął Falkona i może wznowić odczyt")
        break
    time.sleep(0.25)
else:
    print("RED: Falkon nie zamknął się po poleceniu widgetu")
    raise SystemExit(1)
