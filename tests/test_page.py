import datetime as dt, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app
from store import add_item, open_db, ranking

TODAY = dt.date(2026, 12, 26)


class Page(unittest.TestCase):
    def setUp(self):
        self.db = open_db(":memory:")
        for i, (title, date) in enumerate([
                ("Buy Coforge; target of Rs 2000: Emkay", "2026-12-20"),
                ("Buy Coforge; target of Rs 3000: Nomura", "2026-11-01"),
                ("Buy Infosys; target of Rs 1500: Emkay", "2026-12-25")]):
            add_item(self.db, {"title": title, "link": f"https://x/{i}", "site": "<b>Site</b>", "date": date})

    def test_ranking_columns_and_period(self):
        first = ranking(self.db, 90, TODAY)[0]
        self.assertEqual((first["stock"], first["Buy"], first["average_target"], first["oldest_buy"]),
                         ("Coforge", 2, 2500, "2026-11-01"))
        self.assertEqual(ranking(self.db, 7, TODAY)[0]["stock"], "Infosys")  # tie: newest Buy first

    def test_pages(self):
        home = app.home(self.db, 90, "", TODAY)
        self.assertIn(app.DISCLAIMER, home)
        self.assertNotIn("<b>Site</b>", home)  # outside text is escaped
        detail = app.stock_page(self.db, "Coforge", 90, TODAY)
        self.assertIn("6 days ago", detail)
        self.assertIn("https://x/1", detail)

    def test_money(self):
        self.assertEqual((app.money(1450), app.money(123456), app.money(None)), ("₹1,450", "₹1,23,456", "–"))


if __name__ == "__main__":
    unittest.main()
