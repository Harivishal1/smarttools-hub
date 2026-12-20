import csv
import os
import json
import random
import time
import urllib.request
import urllib.error

API_KEY = os.environ.get("GEMINI_API_KEY")
BATCH_SIZE = 5
DOMAIN = "calcbox-tools.vercel.app"

NICHES = [
    "Indian Personal Finance, Income Tax, GST, EPF, PPF & Banking Calculators",
    "US & Global Mortgage, 401k, Credit Card Payoff & Investment Calculators",
    "Engineering, Physics, Chemistry & Electrical Formula Calculators",
    "University & Competitive Exam CGPA, GPA, Cutoff & Percentile Converters",
    "Client-Side Image Resizers, Croppers, Format Converters & Color Pickers (HTML5 Canvas)",
    "Client-Side PDF Merge, Split, Page Counter & Watermark Tools (using pdf-lib CDN)",
    "Social Media Creator Calculators (YouTube RPM, Engagement Rate, Video Bitrate & Aspect Ratio)",
    "Health, Pregnancy, Fitness Macros, Sleep Cycle & Hydration Calculators",
    "Developer Utilities (Regex Tester, JWT Decoder, Base64, Cron Parser, CSS Box-Shadow Generator)",
    "Small Business & E-Commerce Calculators (Shopify Profit Margin, Break-Even, Discount & Markup)",
    "Construction, Real Estate, Land Area (Square Feet/Ground/Cent/Acre) & Paint Calculators",
    "Date, Timezone, Countdown, Work Hours & Age Milestone Calculators"
]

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
    existing_slugs = {r["slug"].strip().lower().replace(" ", "-") for r in rows}
    chosen_niche = random.choice(NICHES)
    recent_titles = ", ".join([r["title"] for r in rows[-30:]])
    print(f"Queue low. Auto-discovering 25 new tools in niche: {chosen_niche}...")

    prompt = f"""
    Act as an SEO keyword researcher. Generate 25 unique, high-search-volume, single-purpose web tools or calculators specifically within this niche:
    Niche: {chosen_niche}

    Strictly avoid duplicating any of these existing tools: {recent_titles}

    Rules:
    - Every tool MUST run 100% client-side in Vanilla HTML/JavaScript (NO backend server tools like PDF-to-Word, OCR, or video downloaders).
    - Target specific long-tail search queries people actually type into Google.
    - Return strictly a JSON object with a single key "tools" containing 25 objects, each with:
      "slug" (lowercase letters and hyphens only, no spaces), "title", "category", "description" (1 crisp sentence).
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
        print(f"Auto-added {added} new unique tools in {chosen_niche}!")
    except Exception as err:
        print(f"Topic auto-discovery skipped this run: {err}")

def main():
    if not API_KEY:
        raise ValueError("Missing GEMINI_API_KEY secret.")

    with open("template.html", "r", encoding="utf-8") as f:
        template = f.read()

    with open("topics.csv", "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    for r in rows:
        r["slug"] = r["slug"].strip().lower().replace(" ", "-")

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
            - Do NOT include any style tags, inline dark backgrounds, or inline color overrides—use clean semantic HTML elements (label, input, select, button) so the page's built-in light stylesheet handles styling cleanly.
            - If the tool needs PDF manipulation, QR codes, or charts, include a reliable jsDelivr/cdnjs script tag directly inside tool_code.
            - Return strictly a JSON object with two keys:
              1. "tool_code": Clean HTML inputs/file upload, action button, div with class="result-box" id="result", and inline script with input validation. Do NOT include html, head, or body tags.
              2. "seo_guide": Clean HTML (h2, p, ul, li) explaining how it works, key formulas/tips, and 3 helpful FAQs (around 300 words).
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

    LT = "\x3c"
    related_html = "\n".join(
        [f'{LT}a href="{t["slug"]}.html">{t["title"]}{LT}/a>' for t in done_tools[-12:]]
    )

    logo_url = "https://" + DOMAIN + "/logo.png"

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

    cards_html = "\n".join(
        [
            f'{LT}div class="tool-card" style="background:#ffffff;padding:1.25rem;border-radius:10px;margin-bottom:1rem;border:1px solid #e2e8f0;box-shadow:0 2px 6px rgba(15,23,42,0.04);">'
            f'{LT}span style="color:#d9530f;font-size:0.75rem;font-weight:700;letter-spacing:0.05em;">{t["category"].upper()}{LT}/span>'
            f'{LT}h3 style="margin:0.35rem 0;">{LT}a href="{t["slug"]}.html" style="color:#0f172a;text-decoration:none;">{t["title"]}{LT}/a>{LT}/h3>'
            f'{LT}p style="color:#475569;margin:0;font-size:0.95rem;">{t["description"]}{LT}/p>{LT}/div>'
            for t in reversed(done_tools)
        ]
    )

    index_lines = [
        f'{LT}!DOCTYPE html>',
        f'{LT}html lang="en">',
        f'{LT}head>',
        f'  {LT}meta charset="UTF-8" />',
        f'  {LT}meta name="viewport" content="width=device-width,initial-scale=1.0" />',
        f'  {LT}title>CalcBox - Free Online Calculators & Utilities{LT}/title>',
        f'  {LT}meta name="description" content="Fast, free, browser-based calculators, converters, and utilities updated daily." />',
        f'  {LT}link rel="canonical" href="https://{DOMAIN}/" />',
        f'  {LT}link rel="icon" type="image/png" sizes="48x48" href="/logo.png" />',
        f'  {LT}link rel="apple-touch-icon" href="/logo.png" />',
        f'  {LT}meta property="og:title" content="CalcBox - Free Online Calculators & Utilities" />',
        f'  {LT}meta property="og:description" content="Fast, free, browser-based calculators and utilities updated daily." />',
        f'  {LT}meta property="og:image" content="{logo_url}" />',
        f'  {LT}meta name="twitter:card" content="summary" />',
        f'  {LT}meta name="twitter:image" content="{logo_url}" />',
        f'{LT}/head>',
        f'{LT}body style="font-family:system-ui,-apple-system,sans-serif;background:#f8fafc;color:#0f172a;margin:0;padding:0;">',
        f'  {LT}header style="background:#ffffff;padding:1.1rem 2rem;border-bottom:1px solid #e2e8f0;">',
        f'    {LT}div style="max-width:900px;margin:auto;display:flex;align-items:center;gap:0.65rem;font-weight:800;font-size:1.35rem;color:#0f172a;">',
        f'      {LT}img src="/logo.png" alt="CalcBox Logo" style="width:34px;height:34px;border-radius:8px;object-fit:cover;box-shadow:0 2px 5px rgba(0,0,0,0.12);" />',
        f'      {LT}span>Calc{LT}span style="color:#d9530f;">Box{LT}/span>{LT}/span>',
        f'    {LT}/div>',
        f'  {LT}/header>',
        f'  {LT}div style="max-width:900px;margin:2rem auto;padding:0 1rem;">',
f'    {LT}h1 style="margin-bottom:0.5rem;">Free Online Calculators & Utilities{LT}/h1>',
f'    {LT}p style="color:#475569;margin-top:0;">Fast, free, browser-based tools updated daily ({len(done_tools)} live tools).{LT}/p>',
f'    {LT}input type="text" id="searchBox" onkeyup="filterTools()" placeholder="Search {len(done_tools)} calculators & tools..." style="width:100%;padding:0.85rem;margin:1rem 0 1.5rem;border-radius:8px;border:1px solid #cbd5e1;font-size:1rem;box-sizing:border-box;" />',
f'    {LT}div id="toolList">{cards_html}{LT}/div>',
f'  {LT}/div>',
f'  {LT}footer style="text-align:center;padding:2rem;color:#64748b;font-size:0.9rem;border-top:1px solid #e2e8f0;margin-top:3rem;background:#ffffff;">',
f'    © 2026 CalcBox • {LT}a href="about.html" style="color:#475569;text-decoration:none;">About{LT}/a> • {LT}a href="contact.html" style="color:#475569;text-decoration:none;">Contact{LT}/a> • {LT}a href="privacy.html" style="color:#475569;text-decoration:none;">Privacy Policy{LT}/a>',
f'  {LT}/footer>',
f'  {LT}script>',
f'    function filterTools() {{',
f'      const q = document.getElementById("searchBox").value.toLowerCase();',
f'      document.querySelectorAll(".tool-card").forEach(card => {{',
f'        card.style.display = card.innerText.toLowerCase().includes(q) ? "block" : "none";',
f'      }});',
f'    }}',
f'  {LT}/script>',
f'{LT}/body>',
f'{LT}/html>'
]
with open("index.html", "w", encoding="utf-8") as f:
f.write("\n".join(index_lines))
sitemap_ns = "http://www.sitemaps" + ".org/schemas/sitemap/0.9"
sitemap_lines = [
f'{LT}?xml version="1.0" encoding="UTF-8"?>',
f'{LT}urlset xmlns="{sitemap_ns}">',
f'  {LT}url>{LT}loc>https://{DOMAIN}/index.html{LT}/loc>{LT}/url>'
]
for t in done_tools:
sitemap_lines.append(f'  {LT}url>{LT}loc>https://{DOMAIN}/{t["slug"]}.html{LT}/loc>{LT}/url>')
sitemap_lines.append(f'{LT}/urlset>')
with open("sitemap.xml", "w", encoding="utf-8") as f:
f.write("\n".join(sitemap_lines))
with open("topics.csv", "w", newline="", encoding="utf-8") as f:
writer = csv.DictWriter(f, fieldnames=["slug", "title", "category", "description", "status"])
writer.writeheader()
for r in rows:
writer.writerow({k: r[k] for k in ["slug", "title", "category", "description", "status"]})
print(f"Done! Generated {generated_count} new tools. Total live tools: {len(done_tools)}.")
if name == "main":
main()
