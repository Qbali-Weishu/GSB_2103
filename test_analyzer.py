import unittest
import math
import sys
import os
import tempfile
import csv
from datetime import datetime, timedelta
from typing import List, Dict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from analyzer import (
    InvoiceRecord, CustomerMetrics, AccountsReceivableAnalyzer,
    CreditRatingSystem, RatingResult, DataValidationError,
    load_config, get_default_config, CONFIG
)


class TestInvoiceRecord(unittest.TestCase):
    def setUp(self):
        self.base_date = datetime(2024, 1, 1)
    
    def test_collection_days_calculation(self):
        record = InvoiceRecord(
            customer_name="测试客户",
            invoice_date=self.base_date,
            actual_collection_date=self.base_date + timedelta(days=25),
            invoice_amount=10000.0
        )
        self.assertEqual(record.collection_days, 25)
    
    def test_is_overdue_true(self):
        record = InvoiceRecord(
            customer_name="测试客户",
            invoice_date=self.base_date,
            actual_collection_date=self.base_date + timedelta(days=35),
            invoice_amount=10000.0,
            credit_terms_days=30
        )
        self.assertTrue(record.is_overdue)
        self.assertEqual(record.overdue_days, 5)
    
    def test_is_overdue_false(self):
        record = InvoiceRecord(
            customer_name="测试客户",
            invoice_date=self.base_date,
            actual_collection_date=self.base_date + timedelta(days=25),
            invoice_amount=10000.0,
            credit_terms_days=30
        )
        self.assertFalse(record.is_overdue)
        self.assertEqual(record.overdue_days, 0)


class TestMetricsCalculation(unittest.TestCase):
    def setUp(self):
        self.analyzer = AccountsReceivableAnalyzer()
        self.base_date = datetime(2024, 1, 1)
    
    def test_average_collection_days(self):
        records = [
            InvoiceRecord("客户A", self.base_date, self.base_date + timedelta(days=20), 1000),
            InvoiceRecord("客户A", self.base_date + timedelta(days=30), self.base_date + timedelta(days=60), 2000),
            InvoiceRecord("客户A", self.base_date + timedelta(days=60), self.base_date + timedelta(days=100), 3000),
        ]
        
        days = [r.collection_days for r in records]
        expected_avg = sum(days) / len(days)
        
        metrics = self.analyzer._calculate_customer_metrics("客户A", records)
        
        self.assertAlmostEqual(metrics.avg_collection_days, expected_avg, places=2)
        self.assertEqual(metrics.total_invoices, 3)
        self.assertEqual(metrics.total_amount, 6000.0)
    
    def test_standard_deviation(self):
        records = [
            InvoiceRecord("客户A", self.base_date, self.base_date + timedelta(days=10), 1000),
            InvoiceRecord("客户A", self.base_date + timedelta(days=30), self.base_date + timedelta(days=60), 2000),
            InvoiceRecord("客户A", self.base_date + timedelta(days=60), self.base_date + timedelta(days=110), 3000),
        ]
        
        days = [r.collection_days for r in records]
        mean = sum(days) / len(days)
        variance = sum((d - mean) ** 2 for d in days) / len(days)
        expected_std = math.sqrt(variance)
        
        metrics = self.analyzer._calculate_customer_metrics("客户A", records)
        
        self.assertAlmostEqual(metrics.collection_days_std, expected_std, places=2)
    
    def test_overdue_ratio(self):
        records = [
            InvoiceRecord("客户A", self.base_date, self.base_date + timedelta(days=25), 1000, credit_terms_days=30),
            InvoiceRecord("客户A", self.base_date + timedelta(days=30), self.base_date + timedelta(days=65), 2000, credit_terms_days=30),
            InvoiceRecord("客户A", self.base_date + timedelta(days=60), self.base_date + timedelta(days=90), 3000, credit_terms_days=30),
            InvoiceRecord("客户A", self.base_date + timedelta(days=90), self.base_date + timedelta(days=130), 4000, credit_terms_days=30),
        ]
        
        metrics = self.analyzer._calculate_customer_metrics("客户A", records)
        
        self.assertEqual(metrics.overdue_invoices, 2)
        self.assertEqual(metrics.overdue_ratio, 0.5)
    
    def test_single_record_metrics(self):
        records = [
            InvoiceRecord("客户A", self.base_date, self.base_date + timedelta(days=30), 1000),
        ]
        
        metrics = self.analyzer._calculate_customer_metrics("客户A", records)
        
        self.assertEqual(metrics.avg_collection_days, 30.0)
        self.assertEqual(metrics.collection_days_std, 0.0)
        self.assertEqual(metrics.total_invoices, 1)


class TestTrendCalculation(unittest.TestCase):
    def setUp(self):
        self.config = get_default_config()
        self.analyzer = AccountsReceivableAnalyzer(config=self.config)
    
    def test_improving_trend(self):
        days = [40, 38, 35, 32, 30, 28]
        dates = [datetime(2024, 1, 1) + timedelta(days=i*30) for i in range(6)]
        
        self.analyzer._latest_invoice_date = dates[-1]
        
        trend = self.analyzer._calculate_trend(days, dates)
        
        self.assertEqual(trend['direction'], 'improving')
        self.assertLess(trend['magnitude'], 0)
    
    def test_worsening_trend(self):
        days = [25, 28, 32, 36, 40, 45]
        dates = [datetime(2024, 1, 1) + timedelta(days=i*30) for i in range(6)]
        
        self.analyzer._latest_invoice_date = dates[-1]
        
        trend = self.analyzer._calculate_trend(days, dates)
        
        self.assertEqual(trend['direction'], 'worsening')
        self.assertGreater(trend['magnitude'], 0)
    
    def test_stable_trend(self):
        days = [30, 30, 30, 30, 30, 30]
        dates = [datetime(2024, 1, 1) + timedelta(days=i*30) for i in range(6)]
        
        self.analyzer._latest_invoice_date = dates[-1]
        
        trend = self.analyzer._calculate_trend(days, dates)
        
        self.assertEqual(trend['direction'], 'stable')
        self.assertEqual(trend['magnitude'], 0.0)
    
    def test_insufficient_data_trend(self):
        days = [30, 35]
        dates = [datetime(2024, 1, 1), datetime(2024, 2, 1)]
        
        trend = self.analyzer._calculate_trend(days, dates)
        
        self.assertEqual(trend['direction'], 'stable')
        self.assertEqual(trend['magnitude'], 0.0)
    
    def test_trend_uses_latest_invoice_date(self):
        days = [25, 25, 25, 25, 25, 25]
        dates = [datetime(2023, 1, 1) + timedelta(days=i*30) for i in range(6)]
        
        self.analyzer._latest_invoice_date = dates[-1]
        
        trend = self.analyzer._calculate_trend(days, dates)
        
        self.assertEqual(trend['direction'], 'stable')


class TestCreditRatingSystem(unittest.TestCase):
    def setUp(self):
        self.config = get_default_config()
        self.rating_system = CreditRatingSystem(config=self.config)
    
    def create_metrics(self, avg_days: float, std_days: float, 
                       overdue_ratio: float, total_invoices: int = 10,
                       trend_direction: str = 'stable', trend_magnitude: float = 0.0):
        return CustomerMetrics(
            customer_name="测试客户",
            avg_collection_days=avg_days,
            collection_days_std=std_days,
            overdue_ratio=overdue_ratio,
            total_invoices=total_invoices,
            overdue_invoices=int(total_invoices * overdue_ratio),
            total_amount=100000.0,
            overdue_amount=overdue_ratio * 100000.0,
            trend_direction=trend_direction,
            trend_magnitude=trend_magnitude
        )
    
    def test_excellent_customer_rating(self):
        metrics = self.create_metrics(
            avg_days=20.0,
            std_days=3.0,
            overdue_ratio=0.0
        )
        
        rating = self.rating_system.rate_customer(metrics)
        
        self.assertEqual(rating.rating, '优质')
        self.assertGreaterEqual(rating.score, 85)
        self.assertLessEqual(rating.score, 100)
    
    def test_good_customer_rating(self):
        metrics = self.create_metrics(
            avg_days=33.0,
            std_days=8.0,
            overdue_ratio=0.25
        )
        
        rating = self.rating_system.rate_customer(metrics)
        
        self.assertEqual(rating.rating, '正常')
        self.assertGreaterEqual(rating.score, 60)
        self.assertLess(rating.score, 85)
    
    def test_watch_customer_rating(self):
        metrics = self.create_metrics(
            avg_days=45.0,
            std_days=10.0,
            overdue_ratio=0.35
        )
        
        rating = self.rating_system.rate_customer(metrics)
        
        self.assertEqual(rating.rating, '关注')
        self.assertGreaterEqual(rating.score, 35)
        self.assertLess(rating.score, 60)
    
    def test_risk_customer_rating(self):
        metrics = self.create_metrics(
            avg_days=60.0,
            std_days=15.0,
            overdue_ratio=0.80
        )
        
        rating = self.rating_system.rate_customer(metrics)
        
        self.assertEqual(rating.rating, '风险')
        self.assertLess(rating.score, 35)
    
    def test_score_not_exceed_100(self):
        metrics = self.create_metrics(
            avg_days=15.0,
            std_days=1.0,
            overdue_ratio=0.0,
            trend_direction='improving',
            trend_magnitude=-5.0
        )
        
        rating = self.rating_system.rate_customer(metrics)
        
        self.assertLessEqual(rating.score, 100.0)
    
    def test_trend_improving_bonus(self):
        metrics_stable = self.create_metrics(
            avg_days=30.0, std_days=5.0, overdue_ratio=0.10,
            trend_direction='stable', trend_magnitude=0.0
        )
        
        metrics_improving = self.create_metrics(
            avg_days=30.0, std_days=5.0, overdue_ratio=0.10,
            trend_direction='improving', trend_magnitude=-2.0
        )
        
        rating_stable = self.rating_system.rate_customer(metrics_stable)
        rating_improving = self.rating_system.rate_customer(metrics_improving)
        
        self.assertGreater(rating_improving.score, rating_stable.score)
    
    def test_trend_worsening_penalty(self):
        metrics_stable = self.create_metrics(
            avg_days=30.0, std_days=5.0, overdue_ratio=0.10,
            trend_direction='stable', trend_magnitude=0.0
        )
        
        metrics_worsening = self.create_metrics(
            avg_days=30.0, std_days=5.0, overdue_ratio=0.10,
            trend_direction='worsening', trend_magnitude=2.0
        )
        
        rating_stable = self.rating_system.rate_customer(metrics_stable)
        rating_worsening = self.rating_system.rate_customer(metrics_worsening)
        
        self.assertLess(rating_worsening.score, rating_stable.score)


class TestOverdueScoring(unittest.TestCase):
    def setUp(self):
        self.config = get_default_config()
        self.rating_system = CreditRatingSystem(config=self.config)
    
    def test_overdue_0_percent_score(self):
        score = self.rating_system._score_overdue_ratio(0.0)
        self.assertEqual(score, 100.0)
    
    def test_overdue_10_percent_score(self):
        score = self.rating_system._score_overdue_ratio(0.10)
        self.assertLess(score, 100.0)
        self.assertGreaterEqual(score, 80.0)
    
    def test_overdue_30_percent_score(self):
        score = self.rating_system._score_overdue_ratio(0.30)
        self.assertLess(score, 80.0)
        self.assertGreaterEqual(score, 30.0)
    
    def test_overdue_50_percent_score(self):
        score = self.rating_system._score_overdue_ratio(0.50)
        self.assertEqual(score, 0.0)
    
    def test_overdue_60_percent_score(self):
        score = self.rating_system._score_overdue_ratio(0.60)
        self.assertEqual(score, 0.0)
    
    def test_overdue_100_percent_score(self):
        score = self.rating_system._score_overdue_ratio(1.0)
        self.assertEqual(score, 0.0)
    
    def test_overdue_negative_ratio(self):
        score = self.rating_system._score_overdue_ratio(-0.1)
        self.assertEqual(score, 100.0)
    
    def test_overdue_over_100_ratio(self):
        score = self.rating_system._score_overdue_ratio(1.5)
        self.assertEqual(score, 0.0)


class TestDataLoadingAndValidation(unittest.TestCase):
    def setUp(self):
        self.config = get_default_config()
        self.analyzer = AccountsReceivableAnalyzer(config=self.config)
        self.temp_dir = tempfile.mkdtemp()
    
    def create_test_csv(self, rows: List[Dict], filename: str = None) -> str:
        if filename is None:
            filename = os.path.join(self.temp_dir, f"test_{datetime.now().timestamp()}.csv")
        
        if not rows:
            return filename
        
        fieldnames = list(rows[0].keys())
        
        with open(filename, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        
        return filename
    
    def test_load_valid_data(self):
        rows = [
            {
                '客户名称': '测试客户A',
                '发票日期': '2024-01-01',
                '实际回款日期': '2024-01-25',
                '发票金额': '10000',
                '信用期限天数': '30'
            },
            {
                '客户名称': '测试客户A',
                '发票日期': '2024-02-01',
                '实际回款日期': '2024-03-05',
                '发票金额': '15000',
                '信用期限天数': '30'
            }
        ]
        
        filepath = self.create_test_csv(rows)
        count = self.analyzer.load_data_from_csv(filepath)
        
        self.assertEqual(count, 2)
        self.assertEqual(len(self.analyzer.records), 2)
    
    def test_missing_column_raises_error(self):
        rows = [
            {
                '客户名称': '测试客户A',
                '发票日期': '2024-01-01',
                '发票金额': '10000'
            }
        ]
        
        filepath = self.create_test_csv(rows)
        
        with self.assertRaises(DataValidationError):
            self.analyzer.load_data_from_csv(filepath)
    
    def test_file_not_found_raises_error(self):
        with self.assertRaises(FileNotFoundError):
            self.analyzer.load_data_from_csv("/nonexistent/path/file.csv")
    
    def test_invalid_date_format(self):
        rows = [
            {
                '客户名称': '测试客户A',
                '发票日期': 'invalid-date',
                '实际回款日期': '2024-01-25',
                '发票金额': '10000',
                '信用期限天数': '30'
            }
        ]
        
        filepath = self.create_test_csv(rows)
        
        self.analyzer.load_data_from_csv(filepath)
        self.assertEqual(len(self.analyzer.records), 0)
    
    def test_invalid_amount(self):
        rows = [
            {
                '客户名称': '测试客户A',
                '发票日期': '2024-01-01',
                '实际回款日期': '2024-01-25',
                '发票金额': 'not-a-number',
                '信用期限天数': '30'
            }
        ]
        
        filepath = self.create_test_csv(rows)
        
        self.analyzer.load_data_from_csv(filepath)
        self.assertEqual(len(self.analyzer.records), 0)
    
    def test_negative_amount(self):
        rows = [
            {
                '客户名称': '测试客户A',
                '发票日期': '2024-01-01',
                '实际回款日期': '2024-01-25',
                '发票金额': '-10000',
                '信用期限天数': '30'
            }
        ]
        
        filepath = self.create_test_csv(rows)
        
        self.analyzer.load_data_from_csv(filepath)
        self.assertEqual(len(self.analyzer.records), 0)
    
    def test_collection_date_before_invoice_date(self):
        rows = [
            {
                '客户名称': '测试客户A',
                '发票日期': '2024-01-25',
                '实际回款日期': '2024-01-01',
                '发票金额': '10000',
                '信用期限天数': '30'
            }
        ]
        
        filepath = self.create_test_csv(rows)
        
        self.analyzer.load_data_from_csv(filepath)
        self.assertEqual(len(self.analyzer.records), 0)
    
    def test_empty_customer_name(self):
        rows = [
            {
                '客户名称': '',
                '发票日期': '2024-01-01',
                '实际回款日期': '2024-01-25',
                '发票金额': '10000',
                '信用期限天数': '30'
            }
        ]
        
        filepath = self.create_test_csv(rows)
        count = self.analyzer.load_data_from_csv(filepath)
        
        self.assertEqual(count, 1)
        self.assertEqual(self.analyzer.records[0].customer_name, 
                        self.config["error_handling"]["missing_customer_name"])
    
    def test_mixed_credit_terms_same_customer(self):
        rows = [
            {
                '客户名称': '混合信用期限客户',
                '发票日期': '2024-01-01',
                '实际回款日期': '2024-02-05',
                '发票金额': '10000',
                '信用期限天数': '30'
            },
            {
                '客户名称': '混合信用期限客户',
                '发票日期': '2024-02-01',
                '实际回款日期': '2024-03-10',
                '发票金额': '15000',
                '信用期限天数': '45'
            },
            {
                '客户名称': '混合信用期限客户',
                '发票日期': '2024-03-01',
                '实际回款日期': '2024-04-01',
                '发票金额': '20000',
                '信用期限天数': '60'
            }
        ]
        
        filepath = self.create_test_csv(rows)
        count = self.analyzer.load_data_from_csv(filepath)
        
        self.assertEqual(count, 3)
        self.assertEqual(len(self.analyzer.records), 3)
        
        record1 = self.analyzer.records[0]
        record2 = self.analyzer.records[1]
        record3 = self.analyzer.records[2]
        
        self.assertEqual(record1.credit_terms_days, 30)
        self.assertEqual(record2.credit_terms_days, 45)
        self.assertEqual(record3.credit_terms_days, 60)
        
        self.assertEqual(record1.collection_days, 35)
        self.assertEqual(record2.collection_days, 38)
        self.assertEqual(record3.collection_days, 31)
        
        self.assertTrue(record1.is_overdue)
        self.assertFalse(record2.is_overdue)
        self.assertFalse(record3.is_overdue)
        
        metrics = self.analyzer._calculate_customer_metrics("混合信用期限客户", self.analyzer.records)
        
        expected_avg = (35 + 38 + 31) / 3
        self.assertAlmostEqual(metrics.avg_collection_days, expected_avg, places=2)
        
        self.assertEqual(metrics.overdue_invoices, 1)
        self.assertAlmostEqual(metrics.overdue_ratio, 1/3, places=2)
    
    def test_mixed_credit_terms_different_customers(self):
        rows = [
            {
                '客户名称': '客户A',
                '发票日期': '2024-01-01',
                '实际回款日期': '2024-02-05',
                '发票金额': '10000',
                '信用期限天数': '30'
            },
            {
                '客户名称': '客户B',
                '发票日期': '2024-01-01',
                '实际回款日期': '2024-02-20',
                '发票金额': '15000',
                '信用期限天数': '45'
            }
        ]
        
        filepath = self.create_test_csv(rows)
        count = self.analyzer.load_data_from_csv(filepath)
        
        self.assertEqual(count, 2)
        
        all_metrics = self.analyzer.calculate_all_metrics()
        
        self.assertEqual(len(all_metrics), 2)
        
        customer_names = list(all_metrics.keys())
        self.assertIn('客户A', customer_names)
        self.assertIn('客户B', customer_names)


class TestEdgeCases(unittest.TestCase):
    def setUp(self):
        self.config = get_default_config()
        self.analyzer = AccountsReceivableAnalyzer(config=self.config)
        self.rating_system = CreditRatingSystem(config=self.config)
        self.base_date = datetime(2024, 1, 1)
    
    def test_zero_invoices_metrics(self):
        metrics = CustomerMetrics(customer_name="测试客户")
        
        with self.assertRaises(ValueError):
            self.rating_system.rate_customer(metrics)
    
    def test_one_invoice_metrics(self):
        records = [
            InvoiceRecord("客户A", self.base_date, self.base_date + timedelta(days=30), 1000),
        ]
        
        metrics = self.analyzer._calculate_customer_metrics("客户A", records)
        
        self.assertEqual(metrics.avg_collection_days, 30.0)
        self.assertEqual(metrics.collection_days_std, 0.0)
        self.assertEqual(metrics.total_invoices, 1)
        
        rating = self.rating_system.rate_customer(metrics)
        self.assertIsNotNone(rating)
    
    def test_very_high_collection_days(self):
        metrics = CustomerMetrics(
            customer_name="测试客户",
            avg_collection_days=1000.0,
            collection_days_std=100.0,
            overdue_ratio=1.0,
            total_invoices=10,
            overdue_invoices=10,
            total_amount=100000.0,
            overdue_amount=100000.0
        )
        
        rating = self.rating_system.rate_customer(metrics)
        
        self.assertEqual(rating.rating, '风险')
        self.assertGreaterEqual(rating.score, 0.0)
    
    def test_extremely_volatile_std(self):
        metrics = CustomerMetrics(
            customer_name="测试客户",
            avg_collection_days=30.0,
            collection_days_std=1000.0,
            overdue_ratio=0.0,
            total_invoices=10
        )
        
        rating = self.rating_system.rate_customer(metrics)
        
        self.assertLessEqual(rating.score, 100.0)
        self.assertGreaterEqual(rating.score, 0.0)
    
    def test_all_boundary_scores(self):
        for score in [0.0, 34.99, 35.0, 59.99, 60.0, 84.99, 85.0, 100.0]:
            tier_rating = self.rating_system._determine_rating(score)
            self.assertIsNotNone(tier_rating)
            self.assertIn(tier_rating, ['优质', '正常', '关注', '风险'])
    
    def test_empty_records_calculate_metrics(self):
        with self.assertRaises(DataValidationError):
            self.analyzer.calculate_all_metrics()


class TestConfigLoading(unittest.TestCase):
    def test_default_config_complete(self):
        config = get_default_config()
        
        required_keys = ['general', 'rating_weights', 'rating_tiers', 
                        'scoring_thresholds', 'error_handling']
        
        for key in required_keys:
            self.assertIn(key, config)
        
        self.assertIn('max_score', config['general'])
        self.assertIn('credit_terms_days', config['general'])
    
    def test_rating_tiers_structure(self):
        config = get_default_config()
        
        for tier in config['rating_tiers']:
            self.assertIn('rating', tier)
            self.assertIn('min_score', tier)
            self.assertIn('max_score', tier)
    
    def test_scoring_thresholds_complete(self):
        config = get_default_config()
        
        thresholds = config['scoring_thresholds']
        required_categories = ['avg_days', 'stability', 'overdue', 'trend']
        
        for cat in required_categories:
            self.assertIn(cat, thresholds)


def run_comprehensive_tests():
    loader = unittest.TestLoader()
    
    suite = unittest.TestSuite()
    
    suite.addTests(loader.loadTestsFromTestCase(TestInvoiceRecord))
    suite.addTests(loader.loadTestsFromTestCase(TestMetricsCalculation))
    suite.addTests(loader.loadTestsFromTestCase(TestTrendCalculation))
    suite.addTests(loader.loadTestsFromTestCase(TestCreditRatingSystem))
    suite.addTests(loader.loadTestsFromTestCase(TestOverdueScoring))
    suite.addTests(loader.loadTestsFromTestCase(TestDataLoadingAndValidation))
    suite.addTests(loader.loadTestsFromTestCase(TestEdgeCases))
    suite.addTests(loader.loadTestsFromTestCase(TestConfigLoading))
    
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    return result.wasSuccessful()


if __name__ == "__main__":
    print("\n" + "#" * 70)
    print("# 运行完整测试套件（包含边界情况）")
    print("#" * 70)
    
    success = run_comprehensive_tests()
    
    if success:
        print("\n" + "=" * 70)
        print("🎉 所有测试通过！")
        print("=" * 70)
        exit(0)
    else:
        print("\n" + "=" * 70)
        print("⚠ 部分测试失败")
        print("=" * 70)
        exit(1)
