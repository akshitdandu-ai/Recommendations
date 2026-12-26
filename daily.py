"""Run once a day by GitHub: collect new calls and prices, then rewrite the hosted page."""
import app, export, market
from store import open_db

app.refresh()
problems = market.update(open_db())
if problems:
    print("prices not updated:", problems[:20], f"({len(problems)} in all)")
export.main("site")
