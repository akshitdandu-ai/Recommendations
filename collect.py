"""Reads Google News RSS search results. Headlines only; no article pages are opened."""
import datetime as dt, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
GAP_SECONDS = 12  # Google refuses faster runs from shared servers
PAUSES = (300, 600)  # when told "too many requests", wait this long and try again
SKIP_PUBLISHERS = ("trendlyne", "stockedge", "motilal oswal", "nseindia", "nse india")
GENERAL = ["buy target price brokerage", "brokerage initiates coverage buy rating",
           "brokerage upgrades to buy target", "brokerage downgrades to sell target",
           "brokerage maintains hold target price", "buy target of Rs"]
BROKERS = ["Motilal Oswal", "ICICI Securities", "ICICI Direct", "HDFC Securities", "Kotak Securities",
           "Axis Securities", "JM Financial", "Emkay", "Nuvama", "Prabhudas Lilladher", "Anand Rathi",
           "Sharekhan", "Geojit", "Nirmal Bang", "Jefferies", "Nomura", "CLSA", "Morgan Stanley",
           "Goldman Sachs", "JPMorgan"]


def searches(days):
    """One calendar month at a time, newest first: each search returns at most 100 results."""
    today = dt.datetime.now(IST).date()
    start = today.replace(day=1)
    end = today + dt.timedelta(days=1)
    while end > today - dt.timedelta(days=days):
        queries = GENERAL + [f"{b} buy target" for b in BROKERS]
        first = today.toordinal() * 9 % len(queries)  # a different start each day, if cut short
        for q in queries[first:] + queries[:first]:
            yield f"{q} after:{start} before:{end}", end <= today  # True: month is over
        end, start = start, (start - dt.timedelta(days=1)).replace(day=1)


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


def collect(days=180, done=frozenset(), log=print):
    items, errors, finished = {}, [], []
    queries = [x for x in searches(days) if x[0] not in done]
    pauses = list(PAUSES)
    for i, (q, month_over) in enumerate(queries, 1):
        while True:
            try:
                for it in fetch(q):
                    items.setdefault(it["link"], it)
                if month_over:
                    finished.append(q)
            except urllib.error.HTTPError as e:
                if e.code in (429, 503) and pauses:
                    log(f"  Google asked us to slow down; waiting {pauses[0] // 60} minutes")
                    time.sleep(pauses.pop(0))
                    continue
                errors.append(f"HTTP {e.code} on search {i}")
                if e.code in (403, 429, 503):
                    errors.append("blocked: stopped searching")
                    return list(items.values()), errors, finished
            except Exception as e:
                errors.append(f"search {i}: {e}")
            break
        if i % 25 == 0:
            log(f"  {i}/{len(queries)} searches, {len(items)} headlines")
        time.sleep(GAP_SECONDS)
    return list(items.values()), errors, finished
