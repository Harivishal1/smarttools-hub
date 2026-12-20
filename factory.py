import csv
import os
import json
import random
import time
import urllib.request

API_KEY = os.environ.get("GEMINI_API_KEY")
BATCH_SIZE = 5
DOMAIN = "calcbox-tools.vercel.app"

NICHES = [
    "Indian Personal Finance, Income Tax, GST, EPF, PPF and Banking Calculators",
    "US and Global Mortgage, 401k, Credit Card Payoff and Investment Calculators",
    "Engineering, Physics, Chemistry and Electrical Formula Calculators",
    "University and Competitive Exam CGPA, GPA, Cutoff and Percentile Converters",
    "Client-Side Image Resizers, Croppers, Format Converters and Color Pickers using HTML5 Canvas",
    "Client-Side PDF Merge, Split, Page Counter and Watermark Tools using pdf-lib CDN",
    "Social Media Creator Calculators for YouTube RPM, Engagement Rate and Video Bitrate",
    "Health, Pregnancy, Fitness Macros, Sleep Cycle and Hydration Calculators",
    "Developer Utilities like Regex Tester, JWT Decoder, Base64, Cron Parser and CSS Generators",
    "Small Business, E-Commerce Profit Margin, Break-Even, Land Area and Paint Calculators"
]

def call_gemini(prompt):
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"}
    }
    data_bytes = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json", "x-goog-api-key": API_KEY}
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
    existing_slugs = {r["slug"].strip().lower().replace(" ", "-") for r in rows}
    chosen_niche = random.choice(NICHES)
    recent_titles = ", ".join([r["title"] for r in rows[-30:]])
    print(f"Auto-discovering 25 new tools in niche: {chosen_niche}...")

    prompt = f"""
    Generate 25 unique, high-search-volume, single-purpose web tools or calculators in this niche: {chosen_niche}.
    Avoid duplicating: {recent_titles}.
    Rules: Must run 100% client-side in Vanilla HTML/JS (no backend server tools).
    Return strictly JSON: {{"tools": [{{"slug": "lowercase-hyphens", "title": "...", "category": "...", "description": "..."}}]}}
    """
    try:
        data = call_gemini(prompt)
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
    except Exception as err:
        print(f"Topic auto-discovery skipped: {err}")

def main():
    if not API_KEY:
        raise ValueError("Missing GEMINI_API_KEY secret.")

    with open("template.html", "r", encoding="utf-8") as f:
        template = f.read()

    with open("topics.csv", "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    for r in rows:
        r["slug"] = r["slug"].strip().lower().replace(" ", "-")

    if sum(1 for r in rows if r["status"].strip().lower() == "pending") < 10:
        replenish_topics(rows)

    generated_count = 0
    for row in rows:
        if row["status"].strip().lower() == "pending" and generated_count < BATCH_SIZE:
            print(f"Building tool: {row['title']}...")
            prompt = f"""
            Build a complete, working, client-side HTML + Vanilla JS tool for:
            Title: {row['title']} | Category: {row['category']} | Description: {row['description']}
            Rules: No <style> tags or dark colors. Use semantic <label>, <input>, <select>, <button>, and <div class="result-box" id="result"></div>.
            Include jsDelivr/cdnjs <script> if PDF/QR/chart libraries are needed.
            Return JSON with keys: "tool_code" (HTML + inline JS only) and "seo_guide" (HTML h2/p/ul/li guide + 3 FAQs, ~300 words).
            """
            try:
                result = call_gemini(prompt)
                row["status"] = "done"
                row["tool_code"] = result["tool_code"]
                row["seo_guide"] = result["seo_guide"]
                generated_count += 1
            except Exception as err:
                print(f"Skipping {row['title']}: {err}")
                break

    done_tools = [r for r in rows if r["status"].strip().lower() == "done" and os.path.exists(f"{r['slug']}.html")]
    logo_url = f"https://{DOMAIN}/logo.png"
    related_html = "\n".join([f'<a href="{t["slug"]}.html">{t["title"]}</a>' for t in done_tools[-12:]])

    for row in rows:
        if "tool_code" in row:
            page_html = (
                template.replace("{{TITLE}}", row["title"])
                .replace("{{SLUG}}", row["slug"])
                .replace("{{DESCRIPTION}}", row["description"])
                .replace("{{LOGO_URL}}", logo_url)
                .replace("{{TOOL_HTML_AND_JS}}", row["tool_code"])
                .replace("{{SEO_GUIDE_HTML}}", row["seo_guide"])
                .replace("{{RELATED_LINKS}}", related_html)
            )
            with open(f"{row['slug']}.html", "w", encoding="utf-8") as f:
                f.write(page_html)

    cards_html = "\n".join([
        f'<div class="card"><span>{t["category"].upper()}</span>'
        f'<h3><a href="{t["slug"]}.html">{t["title"]}</a></h3>'
        f'<p>{t["description"]}</p></div>'
        for t in reversed(done_tools)
    ])

    vignette_script = "<script>(function(s){s.dataset.zone='12531175',s.src='https://n6wxm.com'})([document.documentElement, document.body].filter(Boolean).pop().appendChild(document.createElement('script')))</script>"

    index_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
  <title>CalcBox - Free Online Calculators & Utilities</title>
  <meta name="description" content="Fast, free, browser-based calculators, converters, and utilities updated daily.">
  <link rel="canonical" href="https://{DOMAIN}/">
  <link rel="icon" type="image/png" sizes="48x48" href="/logo.png">
  <link rel="apple-touch-icon" href="/logo.png">
  <meta property="og:title" content="CalcBox - Free Online Calculators & Utilities">
  <meta property="og:image" content="{logo_url}">
  <meta name="twitter:card" content="summary"><meta name="twitter:image" content="{logo_url}">
  <style>
    body{{font-family:system-ui,-apple-system,sans-serif;background:#f8fafc;color:#0f172a;margin:0}}
    header{{background:#fff;padding:1.1rem 2rem;border-bottom:1px solid #e2e8f0}}
    .nav{{max-width:900px;margin:auto;display:flex;align-items:center;gap:.65rem;font-weight:800;font-size:1.35rem}}
    .nav img{{width:34px;height:34px;border-radius:8px;object-fit:cover}}
    .wrap{{max-width:900px;margin:2rem auto;padding:0 1rem}}
    input{{width:100%;padding:.85rem;margin:1rem 0 1.5rem;border-radius:8px;border:1px solid #cbd5e1;font-size:1rem;box-sizing:border-box}}
    .card{{background:#fff;padding:1.25rem;border-radius:10px;margin-bottom:1rem;border:1px solid #e2e8f0}}
    .card span{{color:#d9530f;font-size:.75rem;font-weight:700}}
    .card h3{{margin:.35rem 0}} .card a{{color:#0f172a;text-decoration:none}} .card p{{color:#475569;margin:0;font-size:.95rem}}
    footer{{text-align:center;padding:2rem;color:#64748b;font-size:.9rem;border-top:1px solid #e2e8f0;margin-top:3rem;background:#fff}}
    footer a{{color:#475569;text-decoration:none}}
  </style>
  {vignette_script}
</head>
<body>
  <header><div class="nav"><img src="/logo.png" alt="CalcBox"><span>Calc<span style="color:#d9530f">Box</span></span></div></header>
  <div class="wrap">
    <h1>Free Online Calculators & Utilities</h1>
    <p style="color:#475569">Fast, free, browser-based tools updated daily ({len(done_tools)} live tools).</p>
    <input type="text" id="q" onkeyup="f()" placeholder="Search {len(done_tools)} calculators & tools...">
    <div id="list">{cards_html}</div>
  </div>
  <footer>&copy; 2026 CalcBox &bull; <a href="about.html">About</a> &bull; <a href="contact.html">Contact</a> &bull; <a href="privacy.html">Privacy Policy</a></footer>
  <script>function f(){{const v=document.getElementById("q").value.toLowerCase();document.querySelectorAll(".card").forEach(c=>c.style.display=c.innerText.toLowerCase().includes(v)?"block":"none")}}</script>
</body>
</html>"""

    with open("index.html", "w", encoding="utf-8") as f:
        f.write(index_html)

    tools_json = json.dumps([{"slug": t["slug"], "title": t["title"]} for t in done_tools[-12:]])
    with open("tools.js", "w", encoding="utf-8") as f:
        f.write(f'const el=document.getElementById("related-box");if(el)el.innerHTML={tools_json}.map(t=>`<a href="${{t.slug}}.html">${{t.title}}</a>`).join("");')

    lt = chr(60)
    ns = "http://www.sitemaps" + ".org/schemas/sitemap/0.9"
    urls = "\n".join([f"  {lt}url>{lt}loc>https://{DOMAIN}/{t['slug']}.html{lt}/loc>{lt}/url>" for t in done_tools])
    with open("sitemap.xml", "w", encoding="utf-8") as f:
        f.write(f'{lt}?xml version="1.0" encoding="UTF-8"?>\n{lt}urlset xmlns="{ns}">\n  {lt}url>{lt}loc>https://{DOMAIN}/index.html{lt}/loc>{lt}/url>\n{urls}\n{lt}/urlset>')

    with open("topics.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["slug", "title", "category", "description", "status"])
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r[k] for k in ["slug", "title", "category", "description", "status"]})

    print(f"Done! Generated {generated_count} new tools. Total live tools: {len(done_tools)}.")

if __name__ == "__main__":
    main()
