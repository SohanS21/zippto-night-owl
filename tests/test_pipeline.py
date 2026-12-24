"""Run with python -m unittest discover -s tests after installing requirements."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pipeline import connect

class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db=connect()

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def scalar(self,sql):
        return self.db.execute(sql).fetchone()[0]

    def test_population_reconciliation(self):
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM raw_orders"),340249)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM dedup_orders"),336547)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM clean_orders"),316981)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM order_fact"),316981)

    def test_refunds_and_keys(self):
        self.assertEqual(self.scalar("""SELECT COUNT(*) FROM refunds r LEFT JOIN clean_orders o
          ON r.parent_id=o.order_id WHERE o.order_id IS NULL"""),0)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM order_fact WHERE net_gmv<0"),0)
        self.assertEqual(self.scalar("""SELECT COUNT(*) FROM clean_orders o LEFT JOIN customers c USING(customer_id)
          WHERE c.customer_id IS NULL"""),0)
        self.assertEqual(self.scalar("""SELECT COUNT(*) FROM clean_orders o LEFT JOIN riders r USING(rider_id)
          WHERE r.rider_id IS NULL"""),0)

    def test_timezone_and_launch(self):
        self.assertEqual(self.scalar("""SELECT COUNT(*) FROM raw_orders WHERE
          (source_system='legacy_pos')<>(substr(created_at,-1)='Z')"""),0)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM clean_orders WHERE created_ist IS NULL"),0)
        self.assertEqual(self.scalar("""SELECT COUNT(*) FROM clean_orders WHERE
          since_launch<>(created_ist>='2026-09-28 00:00:00') OR
          (period='Night')<>(hour<4)"""),0)

    def test_cost_reconciliation(self):
        self.assertEqual(self.scalar("""SELECT COUNT(*) FROM clean_orders o JOIN stores s USING(store_id)
          WHERE since_launch=1 AND period='Night' AND night_enabled='False'"""),0)
        fixed=self.scalar("SELECT SUM(cost) FROM store_nights")
        allocated=self.scalar("SELECT SUM(store_cost) FROM order_fact")
        unallocated=self.scalar("SELECT COALESCE(SUM(cost),0) FROM unallocated_store_cost")
        self.assertAlmostEqual(fixed,allocated+unallocated,places=5)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM store_nights"),896)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM store_nights WHERE night_orders=0"),0)
        self.assertLess(abs(self.scalar("""SELECT SUM(contribution_margin-net_revenue+rider_cost+
          packaging_cost+store_cost) FROM order_fact""")),0.00001)

    def test_experiment_denominator(self):
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM assignments"),42000)
        self.assertEqual(self.scalar("""SELECT COUNT(*) FROM order_fact WHERE since_launch=1
          AND experiment_group='Unassigned'"""),0)

if __name__=="__main__":
    unittest.main()
