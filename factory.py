import csv
import os
import json
import time
import urllib.request
import urllib.error

API_KEY = os.environ.get("GEMINI_API_KEY")
BATCH_SIZE = 5  # 5 tools x 2 runs/day = 10 new tools every 24 hours
DOMAIN = "calcbox-tools.vercel.app"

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
    models = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]

    last_err = None
    for attempt in range(4):
        model = models[attempt % len(models)]
        url = f"https://{host}/v1beta/models/{model}:generateContent"
        try:
            req = urllib.request.Request(url, data=data_bytes, headers=headers)
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return json.loads(data["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as e:
            last_err = str(e)
            print(f"Attempt {attempt + 1} on {model} failed ({last_err}), retrying in 10s...")
            time.sleep(10)
    raise RuntimeError(f"API failed after 4 attempts. Last error: {last_err}")

def replenish_topics(rows):
    existing_slugs = {r["slug"].strip().lower() for r in rows}
    sample_titles = ", ".join([r["title"] for r in rows[-20:]])
    print("Queue running low. Auto-discovering 25 new high-traffic tool ideas...")

    prompt = f"""
    Act as an SEO strategist. Generate 25 brand-new, high-search-volume, single-purpose web tools or calculators.
    Avoid duplicating any of these recent tools: {sample_titles}

    Rules:
    - Every tool MUST run 100% client-side in Vanilla HTML/JavaScript (NO backend server tools like PDF-to-Word or video downloaders).
    - Mix categories: Personal Finance & Indian/Global Tax, Student & Exam Calculators, Browser Image/PDF Converters (HTML5 Canvas / pdf-lib), Health & Fitness, Text & SEO Tools, and Developer Utilities.
    - Return strictly a JSON object with a single key "tools" containing a list of 25 objects, each with:
      "slug" (lowercase hyphens only), "title", "category", "description" (1 crisp sentence).
    """
    try:
        data = call_gemini(prompt)
        added = 0
        for item in data.get("tools", []):
            slug = item.get("slug", "").strip().lower().replace(" ", "-")
            if slug and slug not in existing_slugs:
                rows.append({
                    "slug": slug,
                    "title": item["title"].strip(),
                    "category": item["category"].strip(),
                    "description": item["description"].strip(),
                    "status": "pending"
                })
                existing_slugs.add(slug)
                added += 1
        print(f"Auto-added {added} new unique tool ideas to topics.csv!")
    except Exception as err:
        print(f"Topic auto-discovery skipped this run: {err}")

def main():
    if not API_KEY:
        raise ValueError("Missing GEMINI_API_KEY secret.")

    with open("template.html", "r", encoding="utf-8") as f:
        template = f.read()

    with open("topics.csv", "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    # Automatically refill topics.csv if fewer than 10 pending tools remain
    pending_count = sum(1 for r in rows if r["status"].strip().lower() == "pending")
    if pending_count < 10:
        replenish_topics(rows)

    generated_count = 0
    for row in rows:
        if row["status"].strip().lower() == "pending" and generated_count < BATCH_SIZE:
            print(f"Building tool: {row['title']}...")
            prompt = f"""
            Build a complete, working, self-contained HTML + inline Vanilla JavaScript tool for:
            Title: {row['title']}
            Category: {row['category']}
            Description: {row['description']}

            Rules:
            - Must work 100% client-side in the browser.
            - Do NOT include any <style> tags, inline dark backgrounds, or inline color overrides—use clean semantic HTML elements (<label>, <input>, <select>, <button>) so the page's built-in light stylesheet handles styling cleanly.
            - If the tool needs PDF manipulation, QR codes, or charts, include a reliable jsDelivr/cdnjs <script> tag directly inside tool_code.
            - Return strictly a JSON object with two keys:
              1. "tool_code": Clean HTML inputs/file upload, action button, <div class="result-box" id="result"></div>, and inline <script> with input validation. Do NOT include <html>, <head>, or <body> tags.
              2. "seo_guide": Clean HTML (<h2>, <p>, <ul>, <li>) explaining how it works, key formulas/tips, and 3 helpful FAQs (around 300 words).
            """
            try:
                result = call_gemini(prompt)
                row["status"] = "done"
                row["tool_code"] = result["tool_code"]
                row["seo_guide"] = result["seo_guide"]
                generated_count += 1
            except Exception as err:
                print(f"Skipping {row['title']} for now due to error: {err}")
                break

        done_tools = [r for r in rows if r["status"].strip().lower() == "done" and os.path.exists(f"{r['slug']}.html")]

    related_html = "\n".join(
        [f'<a href="{t["slug"]}.html">{t["title"]}</a>' for t in done_tools[-12:]]
    )

    for row in rows:
        if "tool_code" in row:
            page_html = (
                template.replace("{{TITLE}}", row["title"])
                .replace("{{DESCRIPTION}}", row["description"])
                .replace("{{TOOL_HTML_AND_JS}}", row["tool_code"])
                .replace("{{SEO_GUIDE_HTML}}", row["seo_guide"])
                .replace("{{RELATED_LINKS}}", related_html)
            )
            with open(f"{row['slug']}.html", "w", encoding="utf-8") as f:
                f.write(page_html)

    cards_html = "\n".join(
        [
            f'<div class="tool-card" style="background:#ffffff;padding:1.25rem;border-radius:10px;margin-bottom:1rem;border:1px solid #e2e8f0;box-shadow:0 2px 6px rgba(15,23,42,0.04);">'
            f'<span style="color:#2563eb;font-size:0.75rem;font-weight:700;letter-spacing:0.05em;">{t["category"].upper()}</span>'
            f'<h3 style="margin:0.35rem 0;"><a href="{t["slug"]}.html" style="color:#0f172a;text-decoration:none;">{t["title"]}</a></h3>'
            f'<p style="color:#475569;margin:0;font-size:0.95rem;">{t["description"]}</p></div>'
            for t in reversed(done_tools)
        ]
    )
    index_html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>CalcBox - Free Online Calculators & Utilities</title>
<link rel="icon" type="image/png" sizes="48x48" href="/logo.png" />
<link rel="apple-touch-icon" href="/logo.png" />
<meta property="og:title" content="CalcBox - Free Online Calculators & Utilities" />
<meta property="og:description" content="Fast, free, browser-based calculators and utilities updated daily." />
<meta property="og:image" content="https://vercel.app" />
<meta name="twitter:card" content="summary" />
<meta name="twitter:image" content="https://vercel.app" />
</head>
<title>CalcBox - Free Online Calculators & Utilities</title></head>
<body style="font-family:system-ui,-apple-system,sans-serif;background:#f8fafc;color:#0f172a;margin:0;padding:0;">
<header style="background:#ffffff;padding:1.2rem 2rem;border-bottom:1px solid #e2e8f0;">
<div style="max-width:900px;margin:auto;font-weight:800;font-size:1.3rem;color:#2563eb;">🧮 CalcBox</div></header>
<div style="max-width:900px;margin:2rem auto;padding:0 1rem;">
<h1 style="margin-bottom:0.5rem;">Free Online Calculators & Utilities</h1>
<p style="color:#475569;margin-top:0;">Fast, free, browser-based tools updated daily ({len(done_tools)} live tools).</p>
<input type="text" id="searchBox" onkeyup="filterTools()" placeholder="Search {len(done_tools)} calculators & tools..." style="width:100%;padding:0.85rem;margin:1rem 0 1.5rem;border-radius:8px;border:1px solid #cbd5e1;font-size:1rem;box-sizing:border-box;">
<div id="toolList">{cards_html}</div></div>
<script>
function filterTools() {{
  const q = document.getElementById('searchBox').value.toLowerCase();
  document.querySelectorAll('.tool-card').forEach(card => {{
    card.style.display = card.innerText.toLowerCase().includes(q) ? 'block' : 'none';
  }});
}}
</script></body></html>"""

    with open("index.html", "w", encoding="utf-8") as f:
        f.write(index_html)

    sitemap_ns = "http://www.sitemaps" + ".org/schemas/sitemap/0.9"
    sitemap_urls = "\n".join(
        [f"  <url><loc>https://{DOMAIN}/{t['slug']}.html</loc></url>" for t in done_tools]
    )
    sitemap_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="{sitemap_ns}">
  <url><loc>https://{DOMAIN}/index.html</loc></url>
{sitemap_urls}
</urlset>"""
    with open("sitemap.xml", "w", encoding="utf-8") as f:
        f.write(sitemap_xml)

    with open("topics.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["slug", "title", "category", "description", "status"])
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r[k] for k in ["slug", "title", "category", "description", "status"]})

    print(f"Done! Generated {generated_count} new tools. Total live tools: {len(done_tools)}.")

if __name__ == "__main__":
    main()
