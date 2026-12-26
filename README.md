# Most-recommended Indian stocks

Counts of published broker calls, not investment advice.

## Run it
1. Install Python 3.9 or newer from python.org.
2. Download this folder to your computer.
3. Open a terminal in the folder and run `python3 app.py` (on Windows: `py app.py`).

Your browser opens at http://127.0.0.1:8000. The first collection takes about 10 minutes.
It refreshes once a day while running; "Refresh now" does it on demand. Press Ctrl+C to stop.

`python3 rebuild.py` re-reads saved headlines after you edit `stocks.csv` or `brokers.csv`.

Not built yet: the mutual fund column. "Price at call" shows "–" because it is not read yet.

## What it reads
Google News search results (headlines only), one request every 3 seconds. Article pages are not opened.
The robots.txt and terms-of-use check was dropped at the owner's request. If Google blocks a search,
the tool stops and does not try to get around it.
