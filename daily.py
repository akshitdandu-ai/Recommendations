"""Run once a day by GitHub: collect new calls, then rewrite the hosted page."""
import app, export

app.refresh()
export.main("site")
