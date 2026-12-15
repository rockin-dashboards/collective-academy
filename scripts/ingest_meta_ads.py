"""Fetch Meta Ads campaign data for Collective Academy.

Outputs data/meta_ads_data.json with per-quarter campaign arrays,
matching the shape of the hardcoded metaCampaigns object in the dashboard.
"""
import os, sys, json, datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
import entorno
entorno.exigir("META_CA_ACCESS_TOKEN")

import requests

ACCOUNT_ID = "act_10100128746698390"
API_VER = "v21.0"
BASE = f"https://graph.facebook.com/{API_VER}"
TOKEN = os.environ["META_CA_ACCESS_TOKEN"]

try:
    TZ = ZoneInfo("America/Mexico_City")
except Exception:
    TZ = datetime.timezone(datetime.timedelta(hours=-6))

YEAR = 2026
QUARTERS = {
    "q1": ("2026-01-01", "2026-03-31"),
    "q2": ("2026-04-01", "2026-06-30"),
    "q3": ("2026-07-01", "2026-09-30"),
    "q4": ("2026-10-01", "2026-12-31"),
}

OBJ_MAP = {
    "OUTCOME_LEADS": "Leads",
    "OUTCOME_SALES": "Ventas",
    "OUTCOME_ENGAGEMENT": "Engagement",
    "OUTCOME_TRAFFIC": "Tráfico",
}

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(PROJECT, "data", "meta_ads_data.json")

# Esta cuenta reporta las conversiones con nombres propios del dataset
# (offsite_submit_application_add_meta_leads, offsite_complete_registration_add_meta_leads…),
# no solo con los action_type estándar de Meta. Por eso cada categoría lista
# todos sus alias: si solo se busca el nombre estándar, campañas como
# Resolutions quedan con 0 conversiones aunque sí estén convirtiendo.
# El orden define la prioridad cuando una campaña tiene varias categorías.
CONV_RULES = [
    ("registros", (
        "offsite_conversion.fb_pixel_complete_registration",
        "complete_registration",
        "omni_complete_registration",
    )),
    ("compras", (
        "offsite_conversion.fb_pixel_purchase",
        "purchase",
        "omni_purchase",
        "web_in_store_purchase",
        "onsite_web_purchase",
    )),
    ("aplicaciones", (
        "submit_application",
        "offsite_submit_application_add_meta_leads",
        "offsite_submit_application_add_20_s_calls",
    )),
    ("leads", (
        "offsite_conversion.fb_pixel_lead",
        "lead",
        "leadgen.other",
        "onsite_conversion.lead_grouped",
    )),
]


def pick_conversion(actions):
    """Devuelve (conversiones, etiqueta) para la primera categoría con datos.

    Dentro de una categoría los alias cuentan lo mismo medido de distintas
    formas, así que se toma el valor más alto (nunca se suman).
    """
    by_type = {}
    for a in actions or []:
        try:
            by_type[a.get("action_type")] = int(float(a.get("value", 0)))
        except (TypeError, ValueError):
            continue
    for label, aliases in CONV_RULES:
        values = [by_type[a] for a in aliases if by_type.get(a)]
        if values:
            return max(values), label
    return 0, ""


def meta_get(endpoint, params=None):
    p = params or {}
    p["access_token"] = TOKEN
    r = requests.get(f"{BASE}/{endpoint}", params=p, timeout=60)
    r.raise_for_status()
    return r.json()


def fetch_campaigns(since, until):
    fields = (
        "name,objective,effective_status,"
        f"insights.time_range({{\"since\":\"{since}\",\"until\":\"{until}\"}})"
        "{spend,impressions,reach,clicks,ctr,cpc,actions,cost_per_action_type}"
    )
    data = meta_get(f"{ACCOUNT_ID}/campaigns", {"fields": fields, "limit": "100"})
    camps = []
    for c in data.get("data", []):
        ins = (c.get("insights", {}).get("data") or [None])[0]
        if not ins:
            continue
        spent = round(float(ins.get("spend", 0)), 2)
        if spent < 50:
            continue

        name = c.get("name", "")
        for prefix in ("RO_MX_SAL_PRO_", "RO_MX_SAL_BA_"):
            name = name.replace(prefix, "")

        imps = int(ins.get("impressions", 0))
        reach = int(ins.get("reach", 0))
        clicks = int(ins.get("clicks", 0))
        ctr = round(float(ins.get("ctr", 0)), 2)
        cpc = round(float(ins.get("cpc", 0)), 2)

        conv, conv_type = pick_conversion(ins.get("actions", []))

        cpa = round(spent / conv, 2) if conv > 0 else None
        camps.append({
            "name": name,
            "obj": OBJ_MAP.get(c.get("objective"), c.get("objective", "")),
            "st": "active" if c.get("effective_status") == "ACTIVE" else "paused",
            "spend": spent, "imp": imps, "reach": reach, "clicks": clicks,
            "ctr": ctr, "cpc": cpc, "conv": conv, "convType": conv_type, "cpa": cpa,
        })

    camps.sort(key=lambda x: x["spend"], reverse=True)
    return camps


def main():
    today = datetime.datetime.now(TZ).date()
    result = {}
    for qkey, (since, until) in QUARTERS.items():
        if datetime.date.fromisoformat(since) > today:
            continue
        effective_until = min(until, today.isoformat())
        print(f"  {qkey}: {since} → {effective_until}", flush=True)
        try:
            camps = fetch_campaigns(since, effective_until)
            result[qkey] = camps
            total = sum(c["spend"] for c in camps)
            print(f"    {len(camps)} campaigns, ${total:,.2f} total", flush=True)
        except Exception as e:
            print(f"    ERROR: {e}", flush=True)
            result[qkey] = []

    out = {
        "account": ACCOUNT_ID,
        "extracted": datetime.datetime.now(TZ).isoformat(),
        "campaigns": result,
    }
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(f"\nSAVED: {OUT_PATH}", flush=True)


if __name__ == "__main__":
    main()
