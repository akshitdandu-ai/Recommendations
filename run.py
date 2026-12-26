"""Start here:  python3 run.py   (collects, then prints a sample of 20 calls to check)"""
import datetime as dt, random

from collect import collect, IST
from store import add_item, open_db


def main():
    print("Collecting from Google News. The first run takes about 10 minutes.")
    db = open_db()
    done = {r[0] for r in db.execute("SELECT query FROM done")}
    items, errors, finished = collect(180, done)
    for it in sorted(items, key=lambda x: x["date"]):
        add_item(db, it)
    db.executemany("INSERT OR IGNORE INTO done VALUES(?)", [(q,) for q in finished])
    db.commit()
    today = dt.datetime.now(IST).date()
    n = lambda q: db.execute(q).fetchone()[0]
    print(f"\nHeadlines read: {len(items)}")
    print(f"Calls saved: {n('SELECT count(*) FROM calls')}, from {n('SELECT count(*) FROM links')} links")
    print(f"Needs checking: {n('SELECT count(*) FROM needs_checking')}")
    print(f"Oldest call: {n('SELECT min(date) FROM calls')}")
    print("Errors:", errors or "none")
    rows = db.execute("SELECT * FROM calls ORDER BY id").fetchall()
    print("\nRandom sample to check:")
    for c in random.Random(1).sample(rows, min(20, len(rows))):
        l = db.execute("SELECT * FROM links WHERE call_id=? ORDER BY date", (c["id"],)).fetchone()
        ago = (today - dt.date.fromisoformat(c["date"])).days
        print(f"- {c['stock']} | {c['broker']} | {c['rating']} ('{c['word']}') | target {c['target']} | "
              f"{c['date']} article date, {ago} days ago | {l['site']}\n  {l['headline']}\n  {l['link']}")


if __name__ == "__main__":
    main()
