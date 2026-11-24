"""Read JSON data files and patch the JS constants in dashboard-collective.html.

Replaces the blocks between __*_START__ / __*_END__ markers so the dashboard
shows fresh data. Designed to run in CI after the ingestion scripts.
"""
import json, os, re, sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(PROJECT, "data")
HTML = os.path.join(PROJECT, "dashboard-collective.html")

try:
    TZ = ZoneInfo("America/Mexico_City")
except Exception:
    TZ = timezone(datetime.timedelta(hours=-6))

QUARTERS = ("q1", "q2", "q3", "q4")


def load(name):
    path = os.path.join(DATA, name)
    if not os.path.exists(path):
        print(f"  SKIP: {name} not found")
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def js_val(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "[" + ",".join(js_val(i) for i in v) + "]"
    if isinstance(v, dict):
        pairs = ",".join(f"{k}:{js_val(val)}" for k, val in v.items())
        return "{" + pairs + "}"
    return json.dumps(v, ensure_ascii=False)


def js_campaign_array(camps):
    lines = []
    for c in camps:
        parts = []
        for k, v in c.items():
            parts.append(f"{k}:{js_val(v)}")
        lines.append("    {" + ",".join(parts) + "}")
    return ",\n".join(lines)


def replace_block(html, marker, content):
    pattern = re.compile(
        rf"// __{marker}_START__\n.*?// __{marker}_END__",
        re.DOTALL
    )
    replacement = f"// __{marker}_START__\n{content}\n// __{marker}_END__"
    new_html, count = pattern.subn(replacement, html)
    if count == 0:
        print(f"  WARNING: marker {marker} not found in HTML")
    else:
        print(f"  Replaced {marker}")
    return new_html


def build_meta_campaigns(meta_data):
    if not meta_data:
        return None
    campaigns = meta_data.get("campaigns", {})
    parts = []
    for q in QUARTERS:
        camps = campaigns.get(q, [])
        if camps:
            entries = js_campaign_array(camps)
            parts.append(f"  {q}:[\n{entries}\n  ]")
        else:
            parts.append(f"  {q}:[]")
    return "const metaCampaigns={\n" + ",\n".join(parts) + "\n};"


def build_google_campaigns(google_data):
    if not google_data:
        return None
    campaigns = google_data.get("campaigns", {})
    parts = []
    for q in QUARTERS:
        camps = campaigns.get(q, [])
        if camps:
            entries = js_campaign_array(camps)
            parts.append(f"  {q}:[\n{entries}\n  ]")
        else:
            parts.append(f"  {q}:[]")
    return "const googleCampaigns={\n" + ",\n".join(parts) + "\n};"


def build_google_keywords(google_data):
    if not google_data:
        return None
    keywords = google_data.get("keywords", {})
    parts = []
    for q in QUARTERS:
        kws = keywords.get(q, [])
        if kws:
            entries = js_campaign_array(kws)
            parts.append(f"  {q}:[\n{entries}\n  ]")
        else:
            parts.append(f"  {q}:[]")
    return "const googleKeywords={\n" + ",\n".join(parts) + "\n};"


def build_timestamps(note):
    now = datetime.now(TZ).strftime("%Y-%m-%dT%H:%M:%SZ")
    dash = f"const DASH_UPDATE={{date:'{now}',by:'CI'}};"
    snap = f"const SNAPSHOT_META={{date:'{now}',by:'CI',note:'{note}'}};"
    return dash, snap


def main():
    print("build_html.py — Collective Academy dashboard", flush=True)
    if not os.path.exists(HTML):
        sys.exit(f"HTML not found: {HTML}")

    with open(HTML, encoding="utf-8") as fh:
        html = fh.read()

    meta_data = load("meta_ads_data.json")
    google_data = load("google_ads_data.json")

    changed = False
    parts = []

    # Meta campaigns
    block = build_meta_campaigns(meta_data)
    if block:
        html = replace_block(html, "META_CAMPAIGNS", block)
        # Tras una extracción Q4 correcta, mostrar por defecto los datos actualizados.
        # El reporte CSV fijo sigue disponible explícitamente como opción histórica.
        if meta_data.get("campaigns", {}).get("q4"):
            html = html.replace(
                '<option value="snapshot" selected>Reporte Meta · 1–24 nov 2026</option>\n            <option value="all">Todo el Q</option>',
                '<option value="snapshot">Reporte Meta · 1–24 nov 2026</option>\n            <option value="all" selected>Todo el Q</option>',
            )
        n_meta = sum(len(meta_data["campaigns"].get(q, [])) for q in QUARTERS)
        parts.append(f"Meta {n_meta} camps")
        changed = True

    # Google campaigns
    block = build_google_campaigns(google_data)
    if block:
        html = replace_block(html, "GOOGLE_CAMPAIGNS", block)
        n_goog = sum(len(google_data["campaigns"].get(q, [])) for q in QUARTERS)
        parts.append(f"Google {n_goog} camps")
        changed = True

    # Google keywords
    block = build_google_keywords(google_data)
    if block:
        html = replace_block(html, "GOOGLE_KEYWORDS", block)
        n_kw = sum(len(google_data["keywords"].get(q, [])) for q in QUARTERS)
        parts.append(f"{n_kw} keywords")
        changed = True

    if not changed:
        print("No data files found — nothing to update", flush=True)
        return

    # Timestamps
    today = datetime.now(TZ).strftime("%d-%b").lower()
    note = f"Actualización automática {today} — " + ", ".join(parts)
    dash_ts, snap_ts = build_timestamps(note)
    html = replace_block(html, "DASH_UPDATE", dash_ts)
    html = replace_block(html, "SNAPSHOT_META", snap_ts)

    with open(HTML, "w", encoding="utf-8") as fh:
        fh.write(html)

    print(f"\nHTML updated: {HTML}", flush=True)
    print(f"  {note}", flush=True)


if __name__ == "__main__":
    main()
