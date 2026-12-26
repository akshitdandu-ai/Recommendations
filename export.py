"""Writes the hosted copy of the page: site/index.html and site/data.json."""
import json, os, shutil, sys

import market, mf
from collect import IST
from store import open_db


def data(db):
    links = {}
    for l in db.execute("SELECT * FROM links ORDER BY date"):
        if l["link"].startswith("https://"):
            links.setdefault(l["call_id"], []).append([l["site"], l["headline"], l["link"]])
    calls = [[c["stock"], c["broker"], c["rating"], c["word"], c["target"], c["date"], links.get(c["id"], [])]
             for c in db.execute("SELECT * FROM calls ORDER BY date, id")]
    funds, note, held = {}, "No mutual fund files loaded.", mf.holdings(db)
    if held:
        note = (f"Mutual fund data: {held['month']} compared with {held['before']}; "
                f"{len(held['now'])} of {len(mf.HOUSES)} fund houses loaded"
                f" (not included: {', '.join(h for h in mf.HOUSES if h not in held['now'])}). Does not affect ranking.")
        for stock in {c[0] for c in calls}:
            f = mf.for_stock(held, stock)
            schemes = []
            for (house, scheme), s in sorted(f["schemes"].items(), key=lambda x: -x[1]["new_pct"]):
                moved = (s["new"] - s["old"]) / s["old"] * 100 if s["old"] and s["new"] else None
                change = ("new holding" if not s["old"] else "sold all" if not s["new"] else
                          "no change" if abs(moved) < 0.05 else
                          f"{'added' if moved > 0 else 'cut'} {abs(moved):.1f}%")
                schemes.append([house, scheme, round(s["new_pct"], 2), change])
            funds[stock] = [f["held"], f["added"], f["cut"], schemes]
    worked = db.execute("SELECT max(finished) FROM runs WHERE headlines>0").fetchone()[0]
    last = db.execute("SELECT error FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    return {"made": worked or "", "error": (last["error"] if last else "") or "", "calls": calls,
            "funds": funds, "fundNote": note, "market": market.load(db)}


def main(folder):
    os.makedirs(folder, exist_ok=True)
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "page.html"),
                os.path.join(folder, "index.html"))
    with open(os.path.join(folder, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data(open_db()), f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "site")
