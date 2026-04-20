import unittest
import math
import sys
import os
from datetime import datetime, timedelta
from typing import List, Dict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from analyzer import (
    InvoiceRecord, CustomerMetrics, AccountsReceivableAnalyzer,
    CreditRatingSystem, RatingResult, DEFAULT_CREDIT_TERMS
)
from data_generator import CUSTOMER_PROFILES, generate_collection_days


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
    
    def test_credit_terms_default(self):
        record = InvoiceRecord(
            customer_name="测试客户",
            invoice_date=self.base_date,
            actual_collection_date=self.base_date + timedelta(days=25),
            invoice_amount=10000.0
        )
        self.assertEqual(record.credit_terms_days, DEFAULT_CREDIT_TERMS)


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
        self.assertEqual(metrics.overdue_amount, 6000.0)
    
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
        self.analyzer = AccountsReceivableAnalyzer()
    
    def test_improving_trend(self):
        days = [40, 38, 35, 32, 30, 28]
        dates = [datetime.now() - timedelta(days=180 - i * 30) for i in range(6)]
        
        trend = self.analyzer._calculate_trend(days, dates)
        
        self.assertEqual(trend['direction'], 'improving')
        self.assertLess(trend['magnitude'], 0)
    
    def test_worsening_trend(self):
        days = [25, 28, 32, 36, 40, 45]
        dates = [datetime.now() - timedelta(days=180 - i * 30) for i in range(6)]
        
        trend = self.analyzer._calculate_trend(days, dates)
        
        self.assertEqual(trend['direction'], 'worsening')
        self.assertGreater(trend['magnitude'], 0)
    
    def test_stable_trend(self):
        days = [30, 30, 30, 30, 30, 30]
        dates = [datetime.now() - timedelta(days=180 - i * 30) for i in range(6)]
        
        trend = self.analyzer._calculate_trend(days, dates)
        
        self.assertEqual(trend['direction'], 'stable')
        self.assertEqual(trend['magnitude'], 0.0)
    
    def test_insufficient_data_trend(self):
        days = [30, 35]
        dates = [datetime.now() - timedelta(days=60), datetime.now() - timedelta(days=30)]
        
        trend = self.analyzer._calculate_trend(days, dates)
        
        self.assertEqual(trend['direction'], 'stable')
        self.assertEqual(trend['magnitude'], 0.0)


class TestCreditRatingSystem(unittest.TestCase):
    def setUp(self):
        self.rating_system = CreditRatingSystem()
    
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


class TestPresetBehaviorValidation(unittest.TestCase):
    def setUp(self):
        self.analyzer = AccountsReceivableAnalyzer()
        csv_path = os.path.join(os.path.dirname(__file__), "accounts_receivable.csv")
        if os.path.exists(csv_path):
            self.analyzer.load_data_from_csv(csv_path)
            self.analyzer.calculate_all_metrics()
        self.rating_system = CreditRatingSystem()
        
        self.profile_to_expected_rating_range = {
            'excellent': {'min': 85, 'ratings': ['优质']},
            'normal': {'min': 60, 'max': 85, 'ratings': ['正常', '优质']},
            'watch': {'min': 35, 'max': 60, 'ratings': ['关注', '正常']},
            'risk': {'max': 35, 'ratings': ['风险', '关注']},
            'mixed': {'ratings': ['关注', '正常', '风险']}
        }
    
    def test_all_profiles_have_expected_behavior(self):
        if not self.analyzer.customer_metrics:
            self.skipTest("数据文件不存在，请先运行数据生成脚本")
        
        profile_stats = {}
        
        for customer_name, metrics in self.analyzer.customer_metrics.items():
            profile = None
            for name, p in CUSTOMER_PROFILES:
                if name == customer_name:
                    profile = p
                    break
            
            if profile is None:
                continue
            
            rating = self.rating_system.rate_customer(metrics)
            
            if profile not in profile_stats:
                profile_stats[profile] = {
                    'customers': [],
                    'avg_days': [],
                    'std_days': [],
                    'overdue_ratios': [],
                    'ratings': []
                }
            
            profile_stats[profile]['customers'].append(customer_name)
            profile_stats[profile]['avg_days'].append(metrics.avg_collection_days)
            profile_stats[profile]['std_days'].append(metrics.collection_days_std)
            profile_stats[profile]['overdue_ratios'].append(metrics.overdue_ratio)
            profile_stats[profile]['ratings'].append(rating.rating)
        
        print("\n" + "=" * 70)
        print("预设行为模式验证结果")
        print("=" * 70)
        
        for profile in ['excellent', 'normal', 'watch', 'risk', 'mixed']:
            if profile not in profile_stats:
                continue
            
            stats = profile_stats[profile]
            n = len(stats['customers'])
            
            avg_days_mean = sum(stats['avg_days']) / n
            std_days_mean = sum(stats['std_days']) / n
            overdue_ratio_mean = sum(stats['overdue_ratios']) / n
            
            rating_counts = {}
            for r in stats['ratings']:
                rating_counts[r] = rating_counts.get(r, 0) + 1
            
            print(f"\n【{profile.upper()} 模式 - {n}个客户】")
            print(f"  平均回款天数: {avg_days_mean:.1f}天")
            print(f"  平均标准差: {std_days_mean:.1f}天")
            print(f"  平均逾期率: {overdue_ratio_mean*100:.1f}%")
            print(f"  评级分布: {rating_counts}")
            
            if profile == 'excellent':
                self.assertLess(avg_days_mean, 30, f"优秀客户平均回款天数应低于30天，实际为{avg_days_mean:.1f}")
                self.assertLess(std_days_mean, 10, f"优秀客户标准差应较低，实际为{std_days_mean:.1f}")
                self.assertLess(overdue_ratio_mean, 0.2, f"优秀客户逾期率应较低，实际为{overdue_ratio_mean*100:.1f}%")
            
            elif profile == 'normal':
                self.assertLess(avg_days_mean, 45, f"正常客户平均回款天数应低于45天，实际为{avg_days_mean:.1f}")
                self.assertLess(overdue_ratio_mean, 0.5, f"正常客户逾期率应低于50%，实际为{overdue_ratio_mean*100:.1f}%")
            
            elif profile == 'watch':
                self.assertGreater(avg_days_mean, 30, f"关注客户平均回款天数应高于30天，实际为{avg_days_mean:.1f}")
                self.assertGreater(overdue_ratio_mean, 0.2, f"关注客户逾期率应较高，实际为{overdue_ratio_mean*100:.1f}%")
            
            elif profile == 'risk':
                self.assertGreater(avg_days_mean, 45, f"风险客户平均回款天数应高于45天，实际为{avg_days_mean:.1f}")
                self.assertGreater(overdue_ratio_mean, 0.5, f"风险客户逾期率应高于50%，实际为{overdue_ratio_mean*100:.1f}%")
        
        print("\n" + "=" * 70)
        print("验证完成！")
        print("=" * 70)


class TestDataGeneratorLogic(unittest.TestCase):
    def test_excellent_profile_no_overdue(self):
        import random
        random.seed(42)
        
        overdue_count = 0
        for i in range(100):
            days, is_overdue = generate_collection_days('excellent', i, 100)
            if is_overdue:
                overdue_count += 1
        
        self.assertEqual(overdue_count, 0, "优秀客户不应有逾期")
        self.assertGreater(days, 10)
        self.assertLess(days, 30)
    
    def test_risk_profile_worsening(self):
        import random
        random.seed(42)
        
        early_days = []
        late_days = []
        
        for i in range(20):
            days, _ = generate_collection_days('risk', i, 20)
            if i < 10:
                early_days.append(days)
            else:
                late_days.append(days)
        
        avg_early = sum(early_days) / len(early_days)
        avg_late = sum(late_days) / len(late_days)
        
        self.assertGreater(avg_late, avg_early, "风险客户后期回款天数应增加")
    
    def test_mixed_profile_transition(self):
        import random
        random.seed(42)
        
        early_days = []
        late_days = []
        
        for i in range(20):
            days, _ = generate_collection_days('mixed', i, 20)
            if i < 10:
                early_days.append(days)
            else:
                late_days.append(days)
        
        avg_early = sum(early_days) / len(early_days)
        avg_late = sum(late_days) / len(late_days)
        
        self.assertGreater(avg_late, avg_early, "混合模式客户后期应恶化")


def run_comprehensive_validation():
    print("\n" + "=" * 70)
    print("综合验证测试")
    print("=" * 70)
    
    analyzer = AccountsReceivableAnalyzer()
    csv_path = os.path.join(os.path.dirname(__file__), "accounts_receivable.csv")
    
    if not os.path.exists(csv_path):
        print("错误: 数据文件不存在，请先运行 data_generator.py")
        return False
    
    record_count = analyzer.load_data_from_csv(csv_path)
    print(f"\n加载记录数: {record_count}")
    
    metrics = analyzer.calculate_all_metrics()
    print(f"分析客户数: {len(metrics)}")
    
    rating_system = CreditRatingSystem()
    
    print("\n" + "-" * 70)
    print("各客户详细验证:")
    print("-" * 70)
    
    all_valid = True
    
    for customer_name, customer_metrics in sorted(metrics.items()):
        profile = None
        for name, p in CUSTOMER_PROFILES:
            if name == customer_name:
                profile = p
                break
        
        rating = rating_system.rate_customer(customer_metrics)
        
        expected_profile_behavior = {
            'excellent': '平均回款<30天, 低逾期, 低波动',
            'normal': '平均回款30-45天, 中度逾期',
            'watch': '平均回款40-55天, 较高逾期',
            'risk': '平均回款>50天, 高逾期, 恶化趋势',
            'mixed': '前期良好, 后期恶化'
        }
        
        status = "✓"
        issues = []
        
        if profile == 'excellent':
            if customer_metrics.avg_collection_days > 30:
                status = "✗"
                issues.append(f"平均回款天数过高: {customer_metrics.avg_collection_days:.1f}")
            if customer_metrics.overdue_ratio > 0.10:
                status = "✗"
                issues.append(f"逾期率过高: {customer_metrics.overdue_ratio*100:.1f}%")
        
        elif profile == 'risk':
            if customer_metrics.avg_collection_days < 45:
                status = "✗"
                issues.append(f"平均回款天数过低: {customer_metrics.avg_collection_days:.1f}")
            if customer_metrics.overdue_ratio < 0.5:
                status = "✗"
                issues.append(f"逾期率过低: {customer_metrics.overdue_ratio*100:.1f}%")
        
        if issues:
            all_valid = False
        
        print(f"\n{status} {customer_name}")
        print(f"   预设模式: {profile} ({expected_profile_behavior.get(profile, '未知')})")
        print(f"   实际指标: 平均{customer_metrics.avg_collection_days:.1f}天, "
              f"标准差{customer_metrics.collection_days_std:.1f}, "
              f"逾期率{customer_metrics.overdue_ratio*100:.1f}%")
        print(f"   信用评级: {rating.rating} ({rating.score:.1f}分)")
        print(f"   回款趋势: {customer_metrics.trend_direction} (强度: {customer_metrics.trend_magnitude:.2f})")
        
        if issues:
            print(f"   ⚠ 问题: {', '.join(issues)}")
    
    print("\n" + "=" * 70)
    if all_valid:
        print("✓ 所有验证通过！")
    else:
        print("✗ 部分验证存在问题，请检查")
    print("=" * 70)
    
    return all_valid


if __name__ == "__main__":
    print("\n" + "#" * 70)
    print("# 运行单元测试")
    print("#" * 70)
    
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestInvoiceRecord)
    suite.addTests(loader.loadTestsFromTestCase(TestMetricsCalculation))
    suite.addTests(loader.loadTestsFromTestCase(TestTrendCalculation))
    suite.addTests(loader.loadTestsFromTestCase(TestCreditRatingSystem))
    suite.addTests(loader.loadTestsFromTestCase(TestDataGeneratorLogic))
    
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    print("\n" + "#" * 70)
    print("# 运行综合验证")
    print("#" * 70)
    
    validation_result = run_comprehensive_validation()
    
    if result.wasSuccessful() and validation_result:
        print("\n" + "=" * 70)
        print("🎉 所有测试通过！系统验证完成。")
        print("=" * 70)
        exit(0)
    else:
        print("\n" + "=" * 70)
        print("⚠ 部分测试失败，请检查代码。")
        print("=" * 70)
        exit(1)
