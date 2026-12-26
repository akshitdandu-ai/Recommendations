import datetime as dt, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from extract import parse
from store import add_item, open_db, ranking


def item(title, link, date="2026-12-01", site="Site"):
    return {"title": title, "link": link, "date": date, "site": site}


class Calls(unittest.TestCase):
    def test_same_call_on_two_sites(self):
        db = open_db(":memory:")
        add_item(db, item("Buy Coforge; target of Rs 2860: Motilal Oswal", "a"))
        add_item(db, item("Coforge: MOFSL retains 'Buy' with target price of Rs 2,860", "b", "2026-12-02"))
        self.assertEqual(db.execute("SELECT count(*) FROM calls").fetchone()[0], 1)
        self.assertEqual(db.execute("SELECT count(*) FROM links").fetchone()[0], 2)

    def test_buy_to_sell_no_longer_counts(self):
        db = open_db(":memory:")
        add_item(db, item("Jefferies says Buy Infosys", "a", "2026-11-01"))
        add_item(db, item("Jefferies downgrades Infosys to Sell from Buy", "b", "2026-12-01"))
        self.assertEqual(ranking(db, 90, dt.date(2026, 12, 26)), [])

    def test_raised_target(self):
        calls, _ = parse("Nomura retains Buy on Infosys, raises target to ₹1,326 from ₹1,024")
        self.assertEqual(calls[0]["target"], 1326)

    def test_several_stocks(self):
        calls, _ = parse("Nomura says Buy HAL, BEL and Bharat Dynamics")
        self.assertEqual(len(calls), 3)

    def test_brokers_own_stock(self):
        calls, _ = parse("ICICI Securities says Buy Motilal Oswal")
        self.assertEqual((calls[0]["broker"], calls[0]["stock"]),
                         ("ICICI Securities", "Motilal Oswal Financial Services"))

    def test_mistakes_found_in_real_headlines(self):
        def stocks(t):
            return [c["stock"] for c in parse(t)[0]]
        self.assertEqual(stocks("Buy PNB Housing Finance; target of Rs 1500: Motilal Oswal"), ["PNB Housing Finance"])
        self.assertEqual(stocks("Buy Motherson Widgets; target of Rs 45: Motilal Oswal"), [])
        self.assertEqual(stocks("Nomura upgrades Chalet Hotels to 'Buy', raises targets for Indian Hotels"), ["Chalet Hotels"])
        self.assertEqual(stocks("GAIL downgrade: JPMorgan sees no reason to 'Sell'"), [])
        for title in ("HFCL shares jump ahead of Reliance Jio IPO; Nuvama says buy rating",
                      "JM Financial upgrades Oil & Gas to overweight, says ONGC not pricing in crude",
                      "Swiggy shares downgraded by CLSA; 70% analysts still say 'buy'",
                      "Buzzing Stocks: Welspun up as Jefferies initiates Buy; Inox Wind gains",
                      "Jio Platforms: Seven of eight brokerages initiate 'Buy'. Why is UBS sitting out?"):
            self.assertEqual(stocks(title), [], title)
        self.assertEqual(stocks("IndiGo: Why Jefferies, Motilal, Nuvama retain 'Buy' call"), [])

    def test_no_guessing(self):
        for title in ("Motilal Oswal sees 17% upside in Infosys. Should you buy?",
                      "Stocks to buy today: Sharekhan's intraday picks"):
            self.assertEqual(parse(title)[0], [])


if __name__ == "__main__":
    unittest.main()
