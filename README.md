# Most-recommended Indian stocks

Counts of published broker calls, not investment advice.

## Run it
1. Install Python 3.9 or newer from python.org.
2. Download this folder to your computer.
3. Open a terminal in the folder and run `python3 app.py` (on Windows: `py app.py`).

Your browser opens at http://127.0.0.1:8000. The first collection takes about 10 minutes.
It refreshes once a day while running; "Refresh now" does it on demand. Press Ctrl+C to stop.

`python3 rebuild.py` re-reads saved headlines after you edit `stocks.csv` or `brokers.csv`.

"Price at call" shows "–" because it is not read yet.

## Hosted page
https://stock-picks-nine.vercel.app is updated each morning by `.github/workflows/daily.yml`.
For one-click "Refresh now", add a `GITHUB_TOKEN` environment variable to the Vercel project
(a fine-grained GitHub token for this repository only, with Actions: read and write).

## Mutual fund column
Before the first run, install the three extra pieces:

    pip3 install -r requirements.txt
    python3 -m playwright install chromium

On Windows, use `py -m pip install -r requirements.txt` and `py -m playwright install chromium`.

SBI, HDFC, Nippon India, Aditya Birla Sun Life, UTI and Mirae are downloaded automatically. For the other four,
download the monthly equity portfolio spreadsheet in your browser and save it as
`mf_files/<fund house>/<year-month>/`, for example `mf_files/HDFC/2026-11/`. Use these folder
names: ICICI Prudential, Kotak, Axis, Tata. Save both the latest month and the
one before, then press "Refresh now".

## What it reads
Google News search results (headlines only), one request every 12 seconds. Article pages are not opened.
The robots.txt and terms-of-use check was dropped at the owner's request. If Google blocks a search,
the tool stops and does not try to get around it.
