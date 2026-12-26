import os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import openpyxl
import mf
from store import open_db


def book(path, scheme, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["SCHEME NAME :", scheme])
    ws.append(["Name of the Instrument", "ISIN", "Quantity", "Market value", "% to AUM"])
    for r in rows:
        ws.append(r)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb.save(path)


class Funds(unittest.TestCase):
    def setUp(self):
        self.real, mf.FILES = mf.FILES, tempfile.mkdtemp()
        def put(house, month, scheme, infy, hdfc):
            book(os.path.join(mf.FILES, house, month, scheme + ".xlsx"), scheme,
                 [["Infosys Ltd.", "INE009A01021", *infy], ["HDFC Bank Limited", "INE040A01034", *hdfc]])
        put("SBI", "2026-10", "SBI Flexi Fund", (100, 100, 40), (100, 200, 50))
        put("SBI", "2026-11", "SBI Flexi Fund", (150, 150, 40), (200, 200, 50))  # HDFC Bank: 1:1 bonus
        put("HDFC", "2026-10", "HDFC Flexi Fund", (100, 100, 40), (100, 200, 50))
        put("HDFC", "2026-11", "HDFC Flexi Fund", (60, 60, 40), (200, 200, 50))
        put("Axis", "2026-11", "Axis Nifty 50 Index Fund", (999, 999, 40), (999, 999, 50))
        self.db = open_db(":memory:")
        mf.load(self.db)

    def tearDown(self):
        shutil.rmtree(mf.FILES)
        mf.FILES = self.real

    def test_added_and_cut_by_shares(self):
        info = mf.for_stock(mf.holdings(self.db), "Infosys")
        self.assertEqual((info["held"], info["added"], info["cut"]), (2, 1, 1))  # index fund left out

    def test_bonus_is_not_buying(self):
        info = mf.for_stock(mf.holdings(self.db), "HDFC Bank")
        self.assertEqual((info["split"], info["added"], info["cut"]), (2, 0, 0))

    def test_sheet_with_several_schemes(self):
        rows = [["SCHEME: UTI - One Fund"], ["a"], ["SCHEME: UTI - Two Fund"], ["b"]]
        self.assertEqual([mf.scheme_name(x) for x in mf.split_schemes(rows)], ["UTI - One Fund", "UTI - Two Fund"])

    def test_only_monthly_files_for_the_month(self):
        end = next(mf.month_ends(__import__("datetime").date(2026, 12, 26)))
        self.assertTrue(mf.is_monthly_file("https://x/NIMF-MONTHLY-PORTFOLIO-30-Nov-26.xls", end))
        self.assertTrue(mf.is_monthly_file("https://x/30112026_abslmf_monthlydisclosure.zip", end))
        self.assertTrue(mf.is_monthly_file("https://x/all-schemes-monthly-portfolio---as-on-30th-november-2026178a56e5.xlsx", end))
        self.assertFalse(mf.is_monthly_file("https://x/NIMF-FORTNIGHTLY-PORTFOLIO-30-Nov-26.xls", end))


if __name__ == "__main__":
    unittest.main()
