# Most-recommended Indian stocks

Counts of published broker calls, not investment advice.

So far this collects and reads headlines. The web page is not built yet.

## Run it
1. Install Python 3.9 or newer from python.org.
2. Download this folder to your computer.
3. Open a terminal in the folder and run `python3 run.py` (on Windows: `py run.py`).

`python3 rebuild.py` re-reads saved headlines after you edit `stocks.csv` or `brokers.csv`.

## What it reads
Google News search results (headlines only), one request every 3 seconds. Article pages are not opened.
The robots.txt and terms-of-use check was dropped at the owner's request. If Google blocks a search,
the tool stops and does not try to get around it.
