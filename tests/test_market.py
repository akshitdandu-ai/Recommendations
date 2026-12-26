import json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import market


class MarketTest(unittest.TestCase):
    def test_page(self):
        page = ('<div data-company-id="7"></div><li><span>High / Low </span><span>₹ <span class="number">1,006</span> / '
                '<span class="number">669</span></span></li><div id="quarterly-shp"><table><tr><th></th><th>Jun 2026</th>'
                '<th>Sep 2026</th></tr><tr><td><button>FIIs&nbsp;+</button></td><td>41.82%</td><td>39.39%</td></tr></table>')
        got = market.read_page(page)
        self.assertEqual((got["id"], got["high"], got["low"]), ("7", 1006, 669))
        self.assertEqual((got["fii"], got["fii_change"], got["quarter"]), (39.39, -2.43, "Sep 2026"))

    def test_symbol_needs_the_exact_name(self):
        body = json.dumps([{"name": "Dixon Technologies (India) Ltd", "url": "/company/DIXON/consolidated/"}])
        self.assertEqual(market.find_symbol("Dixon Technologies", body), "DIXON")
        self.assertEqual(market.find_symbol("Dixon", body), "")

    def test_chart(self):
        days = [f"2026-12-{d:02}" for d in (7, 8, 9, 10, 11, 14, 15, 16, 17, 18)]
        body = json.dumps({"datasets": [
            {"metric": "Price", "values": [[d, str(100 + i)] for i, d in enumerate(days)]},
            {"metric": "Volume", "values": [[d, 100 if i < 5 else 150] for i, d in enumerate(days)]}]})
        got = market.read_chart(body)
        self.assertEqual((got["price"], got["week"], got["volume_change"]), (109, 4.81, 50.0))


if __name__ == "__main__":
    unittest.main()
