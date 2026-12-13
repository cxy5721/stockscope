import unittest
from datetime import date, timedelta
from unittest.mock import patch

from app import market


class MarketTests(unittest.TestCase):
    def setUp(self):
        self.bars = [dict(time=str(date(2026, 1, 1) + timedelta(days=i - 1)), open=i,
                          close=i, low=i - .5, high=i + 1, volume=100) for i in range(1, 33)]

    def test_rolling(self):
        self.bars[20]["volume"] = 200
        rows = market.indicators(self.bars, "day")
        self.assertIsNone(rows[18]["upper"])
        self.assertEqual(rows[19]["ma20"], 10.5)
        self.assertEqual(rows[19]["ma5"], 18)
        self.assertAlmostEqual(rows[19]["lower"], 10.5 - 2 * 33.25**.5, places=4)
        self.assertEqual(rows[20]["spike"], 2)
        self.assertNotIn("spike", rows[19])
        self.assertAlmostEqual(rows[1]["macd"], (2/13 - 2/27) * 1.6, places=4)
        self.assertNotIn("ma5", self.bars[19])

    def test_periods(self):
        jan, feb = market.aggregate(self.bars, "month")
        self.assertEqual((jan["open"], jan["close"], jan["low"], jan["high"], jan["volume"]),
                         (1, 31, .5, 32, 3100))
        self.assertEqual(feb["volume"], 100)
        self.assertEqual(market.aggregate(self.bars, "week")[0]["close"], 4)

    def test_minute(self):
        rows = [{"day": day, "close": "15.2", "volume": "100"}
                for day in ("2026-01-06 09:32", "2026-01-05 15:00", "2026-01-06 09:31", "2026-01-06 09:32")]
        self.assertEqual([x["time"] for x in market.normalize(rows, True)],
                         ["2026-01-06 09:31", "2026-01-06 09:32"])

    def test_code(self):
        self.assertEqual(market.symbol_for("000001"), "sz000001")
        self.assertEqual(market.symbol_for("600519"), "sh600519")
        with self.assertRaises(ValueError):
            market.symbol_for("999999")

    @patch.object(market, "company", return_value="测试")
    @patch.object(market, "primary", side_effect=TimeoutError)
    @patch.object(market, "alternate", side_effect=TimeoutError)
    def test_outage(self, alternate, primary, company):
        with patch.object(market, "_cache", market.OrderedDict()):
            with self.assertRaises(market.Unavailable):
                market.load("sh600519", False)
            hit = {"bars": self.bars, "fetched_at": "2026-02-01", "stale": False}
            market._cache["sh600519", False] = (0, hit)
            self.assertTrue(market.load("sh600519", False)["stale"])
