"""Reads Google News RSS search results. Headlines only; no article pages are opened."""
import datetime as dt, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
GAP_SECONDS = 3
SKIP_PUBLISHERS = ("trendlyne", "stockedge", "motilal oswal", "nseindia", "nse india")
GENERAL = ["buy target price brokerage", "brokerage initiates coverage buy rating",
           "brokerage upgrades to buy target", "brokerage downgrades to sell target",
           "brokerage maintains hold target price", "buy target of Rs"]
BROKERS = ["Motilal Oswal", "ICICI Securities", "ICICI Direct", "HDFC Securities", "Kotak Securities",
           "Axis Securities", "JM Financial", "Emkay", "Nuvama", "Prabhudas Lilladher", "Anand Rathi",
           "Sharekhan", "Geojit", "Nirmal Bang", "Jefferies", "Nomura", "CLSA", "Morgan Stanley",
           "Goldman Sachs", "JPMorgan"]


def searches(days):
    """Search in 30-day slices: each search returns at most 100 results."""
    end = dt.datetime.now(IST).date() + dt.timedelta(days=1)
    for back in range(0, days, 30):
        before = end - dt.timedelta(days=back)
        after = end - dt.timedelta(days=min(back + 30, days))
        for q in GENERAL + [f"{b} buy target" for b in BROKERS]:
            yield f"{q} after:{after} before:{before}"


def fetch(query):
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": query, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
    req = urllib.request.Request(url, headers={"User-Agent": "personal-news-reader"})
    with urllib.request.urlopen(req, timeout=30) as r:
        root = ET.fromstring(r.read())
    for item in root.iter("item"):
        title = item.findtext("title") or ""
        site = item.findtext("source") or ""
        if site and title.endswith(" - " + site):
            title = title[: -len(site) - 3]
        if any(s in site.lower() for s in SKIP_PUBLISHERS):
            continue
        day = parsedate_to_datetime(item.findtext("pubDate")).astimezone(IST).date()
        yield {"title": title, "site": site, "link": item.findtext("link"), "date": day.isoformat()}


def collect(days=180, log=print):
    items, errors, queries = {}, [], list(searches(days))
    for i, q in enumerate(queries, 1):
        try:
            for it in fetch(q):
                items.setdefault(it["link"], it)
        except urllib.error.HTTPError as e:
            errors.append(f"HTTP {e.code} on search {i}")
            if e.code in (403, 429, 503):
                errors.append("blocked: stopped searching")
                break
        except Exception as e:
            errors.append(f"search {i}: {e}")
        if i % 25 == 0:
            log(f"  {i}/{len(queries)} searches, {len(items)} headlines")
        time.sleep(GAP_SECONDS)
    return list(items.values()), errors
