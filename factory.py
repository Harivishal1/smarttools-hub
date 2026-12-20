import csv
import os
import json
import time
import urllib.request
import urllib.error

API_KEY = os.environ.get("GEMINI_API_KEY")
BATCH_SIZE = 5  # 5 tools x 2 runs/day = 10 tools per day

def call_gemini(prompt):
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"}
    }
    data_bytes = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": API_KEY
    }

    host = "generativelanguage" + ".googleapis.com"
    models = ["gemini-3.8-flash", "gemini-3.5-flash-lite"]

    for attempt in range(4):
        model = models[attempt % len(models)]
        url = f"https://{host}/v1beta/models/{model}:generateContent"
        try:
            req = urllib.request.Request(url, data=data_bytes, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return json.loads(data["candidates"][0]["content"]["parts"][0]["text"])
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 503) and attempt < 3:
                print(f"Model {model} busy ({e.code}), retrying in 10s...")
                time.sleep(10)
                continue
            raise RuntimeError(f"API Error {e.code}: {e.read().decode('utf-8')}")
