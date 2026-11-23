"""Fetch Google Ads data for Collective Academy.

Outputs data/google_ads_data.json with per-quarter campaign and keyword arrays,
matching the shape of googleCampaigns and googleKeywords in the dashboard.
"""
import os, sys, json, time, datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
import entorno
entorno.exigir("GOOGLE_ADS_DEVELOPER_TOKEN", "GOOGLE_ADS_CLIENT_ID",
               "GOOGLE_ADS_CLIENT_SECRET", "GOOGLE_ADS_REFRESH_TOKEN",
               "GOOGLE_ADS_MCC_ID")

from google.ads.googleads.client import GoogleAdsClient

API_VERSION = "v18"
CUSTOMER_ID = "7150556785"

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

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(PROJECT, "data", "google_ads_data.json")


def make_client():
    cfg = {
        "developer_token": os.environ["GOOGLE_ADS_DEVELOPER_TOKEN"],
        "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
        "login_customer_id": os.environ["GOOGLE_ADS_MCC_ID"],
        "use_proto_plus": True,
    }
    return GoogleAdsClient.load_from_dict(cfg, version=API_VERSION)


def fetch(svc, query, intentos=4):
    from google.api_core import exceptions as gexc
    for i in range(intentos):
        try:
            return list(svc.search(customer_id=CUSTOMER_ID, query=query))
        except (gexc.InternalServerError, gexc.ServiceUnavailable,
                gexc.DeadlineExceeded, gexc.TooManyRequests) as e:
            if i == intentos - 1:
                raise
            espera = 2 ** i * 3
            print(f"  Google error {type(e).__name__}; retry in {espera}s", flush=True)
            time.sleep(espera)


def fetch_campaigns(svc, date_from, date_to):
    rows = fetch(svc, f"""
        SELECT campaign.name, campaign.status,
               metrics.cost_micros, metrics.clicks,
               metrics.impressions, metrics.conversions
        FROM campaign
        WHERE segments.date BETWEEN '{date_from}' AND '{date_to}'
    """)
    camps = []
    for row in rows:
        spend = round(row.metrics.cost_micros / 1_000_000, 2)
        if spend == 0 and row.metrics.impressions == 0:
            continue
        imps = row.metrics.impressions
        clicks = row.metrics.clicks
        camps.append({
            "name": row.campaign.name,
            "st": "active" if row.campaign.status.name == "ENABLED" else "paused",
            "imp": imps,
            "clicks": clicks,
            "ctr": round(clicks / max(imps, 1) * 100, 2),
            "cost": spend,
            "cpc": round(spend / max(clicks, 1), 2),
            "conv": round(row.metrics.conversions, 2),
            "cpa": round(spend / max(row.metrics.conversions, 0.01), 2) if row.metrics.conversions > 0 else None,
        })
    camps.sort(key=lambda c: c["cost"], reverse=True)
    return camps


def fetch_keywords(svc, date_from, date_to, limit=20):
    rows = fetch(svc, f"""
        SELECT search_term_view.search_term,
               metrics.cost_micros, metrics.impressions, metrics.clicks,
               metrics.conversions
        FROM search_term_view
        WHERE segments.date BETWEEN '{date_from}' AND '{date_to}'
    """)
    terms = []
    for row in rows:
        spend = round(row.metrics.cost_micros / 1_000_000, 2)
        clicks = row.metrics.clicks
        imps = row.metrics.impressions
        terms.append({
            "term": row.search_term_view.search_term,
            "clicks": clicks,
            "ctr": round(clicks / max(imps, 1) * 100, 1),
            "cost": spend,
            "cpc": round(spend / max(clicks, 1), 2),
        })
    terms.sort(key=lambda t: t["cost"], reverse=True)
    return terms[:limit]


def main():
    today = datetime.datetime.now(TZ).date()
    print(f"Google Ads {CUSTOMER_ID}", flush=True)
    ga = make_client().get_service("GoogleAdsService")

    campaigns = {}
    keywords = {}
    for qkey, (since, until) in QUARTERS.items():
        if datetime.date.fromisoformat(since) > today:
            continue
        effective_until = min(until, today.isoformat())
        print(f"\n  {qkey}: {since} → {effective_until}", flush=True)
        try:
            camps = fetch_campaigns(ga, since, effective_until)
            campaigns[qkey] = camps
            total = sum(c["cost"] for c in camps)
            print(f"    {len(camps)} campaigns, ${total:,.2f}", flush=True)
        except Exception as e:
            print(f"    CAMPAIGNS ERROR: {e}", flush=True)
            campaigns[qkey] = []
        try:
            kws = fetch_keywords(ga, since, effective_until)
            keywords[qkey] = kws
            print(f"    {len(kws)} search terms", flush=True)
        except Exception as e:
            print(f"    KEYWORDS ERROR: {e}", flush=True)
            keywords[qkey] = []

    out = {
        "account": CUSTOMER_ID,
        "extracted": datetime.datetime.now(TZ).isoformat(),
        "campaigns": campaigns,
        "keywords": keywords,
    }
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(f"\nSAVED: {OUT_PATH}", flush=True)


if __name__ == "__main__":
    main()
