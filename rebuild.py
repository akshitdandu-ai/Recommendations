"""Re-reads saved headlines after you edit stocks.csv or brokers.csv. No internet needed."""
from store import add_item, open_db

db = open_db()
items = db.execute("SELECT link, headline AS title, site, date FROM links "
                   "UNION SELECT link, headline, site, date FROM needs_checking ORDER BY date, link").fetchall()
for table in ("calls", "links", "needs_checking"):
    db.execute(f"DELETE FROM {table}")
for it in items:
    add_item(db, dict(it))
db.commit()
for t in ("calls", "links", "needs_checking"):
    print(t, db.execute(f"SELECT count(*) FROM {t}").fetchone()[0])
