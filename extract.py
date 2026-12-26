"""Turns one headline into stock calls using plain text rules. It never guesses."""
import csv, os, re

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(filename):
    """Return [(pattern, official_name, symbol)], longest nickname first."""
    out = []
    with open(os.path.join(HERE, filename), encoding="utf-8") as f:
        for row in csv.DictReader(f):
            names = {row["name"], *filter(None, (row.get("nicknames") or "").split("|"))}
            for n in names:
                # Short names (SAIL, REC, BEL) must match capitals exactly.
                flags = 0 if len(n) <= 4 else re.I
                pat = re.compile(r"(?<![\w&])" + re.escape(n) + r"(?:'s)?(?![\w&])", flags)
                out.append((len(n), pat, row["name"], row.get("symbol") or ""))
    out.sort(key=lambda x: -x[0])
    return [x[1:] for x in out]


BROKERS = _load("brokers.csv")
STOCKS = _load("stocks.csv")

WORDS = {
    "buy": "Buy", "accumulate": "Buy", "add": "Buy", "outperform": "Buy", "overweight": "Buy",
    "hold": "Hold", "neutral": "Hold", "equal-weight": "Hold", "equalweight": "Hold",
    "market perform": "Hold",
    "sell": "Sell", "reduce": "Sell", "underperform": "Sell", "underweight": "Sell",
}
ALT = "|".join(sorted(map(re.escape, WORDS), key=len, reverse=True))
# Where a word really is a rating. "add" and "reduce" are ordinary English otherwise.
RATING_PATTERNS = [
    rf"\b(?:upgrade[sd]?|downgrade[sd]?)\b[^;:|]*?\bto\s+['\"]?(?P<w>{ALT})\b",
    rf"['\"](?P<w>{ALT})['\"]",
    rf"\b(?P<w>{ALT})\s+(?:rating|call|tag|recommendation|stance)\b",
    rf"\b(?:with|rating of|rated|retains?|maintains?|reiterates?|assigns?|says?|gives?|initiates?)\s+(?:an?\s+)?(?P<w>{ALT})\b",
    rf"^(?P<w>Buy|Accumulate|Sell|Reduce|Hold|Neutral|Add)\s+(?=[A-Z0-9])",
]

IGNORE = re.compile(
    r"\b(intraday|today|tomorrow's trade|F&O|futures|options? (?:strategy|trade|tip)|call option|put option|"
    r"technical (?:pick|view|call)|breakout|GMP|should you subscribe|subscribe (?:to )?(?:the )?IPO|"
    r"IPO (?:review|note|opens|allotment)|stocks? to (?:buy|watch) (?:this|next) week)\b", re.I)
# "Buy" inside these phrases is a question or a teaser, not a rating.
NOT_A_RATING = re.compile(
    r"\b(?:should you|time to|stocks? to|which (?:stock )?to|what to|whether to|looking to)\s+(?:buy|sell|hold|add)\b"
    r"|\bbuy,? (?:sell )?or (?:sell|hold|avoid)\b|\bbuy\s*[/,]\s*sell\b|\bbuy the dip\b", re.I)


def find(patterns, text):
    """All non-overlapping matches as (start, end, name, symbol)."""
    hits = []
    for pat, name, sym in patterns:
        for m in pat.finditer(text):
            if not any(m.start() < e and s < m.end() for s, e, *_ in hits):
                hits.append((m.start(), m.end(), name, sym))
    return sorted(hits)


def blank(text, spans):
    for s, e, *_ in spans:
        text = text[:s] + "#" * (e - s) + text[e:]
    return text


def split_broker(title):
    """Find which broker is GIVING the call. Returns (broker, title with it removed, problem)."""
    hits = find(BROKERS, title)
    if not hits:
        return None, title, "no known broker or analyst"
    acting = []
    for h in hits:
        before, after = title[:h[0]], title[h[1]:]
        if (re.search(r"(?:[:|]\s*|\bby\s+|\bfrom\s+|\baccording to\s+)$", before, re.I)
                or re.match(r"(?:'s)?\s+(?:initiates?|says?|sees?|retains?|maintains?|upgrades?|downgrades?|"
                            r"recommends?|assigns?|gives?|reiterates?|tags?|expects?|bets?|is bullish|bullish|"
                            r"raises?|hikes?|cuts?|lowers?|picks?|adds?|predicts?|projects?|starts?|sets?)\b",
                            after, re.I)):
            acting.append(h)
    if len({h[2] for h in acting}) == 1:
        chosen = acting[0][2]
    elif len({h[2] for h in hits}) == 1:
        chosen = hits[0][2]
    else:
        return None, title, "more than one broker named"
    # Remove only the mention(s) acting as broker, so a broker's own shares can still be the stock.
    mine = [h for h in (acting or hits) if h[2] == chosen]
    return chosen, blank(title, mine), None


def find_rating(text):
    text = NOT_A_RATING.sub(lambda m: "#" * len(m.group()), text)
    found = []
    for p in RATING_PATTERNS:
        for m in re.finditer(p, text, 0 if p.startswith("^") else re.I):
            found.append(m.group("w"))
        if found and "grade" in p:
            break  # "upgrades to Buy from Neutral": the new rating wins
    kinds = {WORDS[w.lower()] for w in found}
    if len(kinds) != 1:
        return None, None, "no clear rating" if not kinds else "more than one rating"
    return kinds.pop(), found[0], None


NUM = r"(?:Rs\.?\s*|₹\s*|INR\s*)([\d,]+(?:\.\d+)?)"


def find_target(title):
    for p in (rf"target(?: price)?[^;:|]*?\bto\s+{NUM}",            # raises target to X from Y
              rf"target(?: price)?\s*(?:of|at|:)?\s*{NUM}",
              rf"{NUM}\s+(?:price\s+)?target",
              rf"for target\s+{NUM}"):
        m = re.search(p, title, re.I)
        if m:
            return float(m.group(1).replace(",", ""))
    return None


# "Buy X; target of Rs N: Broker" names the company outright, so X must match one stock exactly.
REPORT = re.compile(r"^(?:Buy|Accumulate|Sell|Reduce|Hold|Neutral|Add)\s+(?P<name>.+?)"
                    r"(?:\s*[;:]\s*(?:for )?target|\s+for\s+(?:the )?target)", re.I)
UPGRADE = re.compile(r"\b(?:upgrade[sd]?|downgrade[sd]?)\b(?P<who>[^;:|,]*?)\bto\b", re.I)
UNCLEAR = re.compile(r"\bno reason to\b|\bnot (?:a )?(?:buy|sell)\b|\bdrops\b|"
                     r"\b(?:upgrade[sd]?|downgrade[sd]?) (?:India|Oil & Gas|\w+ sector)\b|"
                     r"% (?:of )?analysts|\bsitting out\b|\bof \w+ brokerages\b|^(?:Buzzing Stocks|Price Action|Stocks in news)\b|"
                     r"\bahead of [\w ]+ IPO\b", re.I)
FOREIGN = re.compile(r"\$\s?\d|€|£|\(\w+\.US\)")


def several_brokers(title):
    """True for lists such as "Jefferies, Motilal, Nuvama retain Buy"."""
    hits = find(BROKERS, title)
    return any(a[2] != b[2] and re.fullmatch(r"\s*(?:,|&|and|,\s*and)\s*", title[a[1]:b[0]])
               for a, b in zip(hits, hits[1:]))


def parse(title):
    """Return (calls, problem). calls is a list of dicts; problem is set if it needs checking."""
    title = title.replace("‘", "'").replace("’", "'").replace("“", '"').replace("”", '"').strip()
    if IGNORE.search(title) or FOREIGN.search(title):
        return [], None
    broker, rest, broker_problem = split_broker(title)
    kind, word, rating_problem = find_rating(rest)
    if broker_problem and rating_problem:
        return [], None  # not a recommendation headline at all
    stocks = list({h[2]: h for h in find(STOCKS, rest)}.values())
    upgraded = UPGRADE.search(rest)
    if upgraded:  # "upgrades X to Buy, raises targets for Y": the rating is for X only
        inside = [h for h in stocks if upgraded.start("who") <= h[0] < upgraded.end("who")]
        stocks = inside or stocks
    report = REPORT.match(title)
    if report:
        name = re.sub(r"\s+(?:Ltd\.?|Limited)$", "", report["name"].strip(), flags=re.I)
        hits = find(STOCKS, name)
        exact = len(hits) == 1 and hits[0][0] == 0 and hits[0][1] == len(name)
        stocks = [hits[0]] if exact else []
    problem = broker_problem or rating_problem or (None if stocks else "stock not in stocks.csv")
    if not problem and (UNCLEAR.search(title) or several_brokers(title)):
        problem = "unclear who rates what"
    if not problem and len(stocks) > 1:
        # Only accept several stocks when they are written as one list: "Buy HAL, BEL and BDL".
        ordered = sorted(stocks)
        gaps = [rest[a[1]:b[0]] for a, b in zip(ordered, ordered[1:])]
        if not all(re.fullmatch(r"\s*(?:,|&|and|,\s*and)\s*", g) for g in gaps):
            problem = "several stocks, unclear which has the rating"
    if problem:
        return [], problem
    target = find_target(title) if len(stocks) == 1 else None
    return [{"stock": h[2], "symbol": h[3], "broker": broker, "rating": kind,
             "word": word, "target": target} for h in stocks], None
