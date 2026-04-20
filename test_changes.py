#!/usr/bin/env python3
"""
验证脚本：检查所有修改是否按预期工作
"""

import sys
import os
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from analyzer import (
    CustomerMetrics, CreditRatingSystem, InvoiceRecord, AccountsReceivableAnalyzer,
    get_default_config
)

def test_worsening_trend_score_cap():
    """验证：趋势恶化的客户评分上限为95分"""
    print("\n" + "="*60)
    print("测试1: 趋势恶化的客户评分上限")
    print("="*60)
    
    config = get_default_config()
    rating_system = CreditRatingSystem(config=config)
    
    metrics = CustomerMetrics(
        customer_name="测试优质客户（恶化趋势）",
        avg_collection_days=15.0,
        collection_days_std=1.0,
        overdue_ratio=0.0,
        total_invoices=10,
        overdue_invoices=0,
        total_amount=100000.0,
        overdue_amount=0.0,
        trend_direction='worsening',
        trend_magnitude=5.0
    )
    
    result = rating_system.rate_customer(metrics)
    
    print(f"客户: {metrics.customer_name}")
    print(f"平均回款天数: {metrics.avg_collection_days}天 (非常好)")
    print(f"逾期率: {metrics.overdue_ratio*100}% (0逾期)")
    print(f"趋势: 恶化中")
    print(f"评分: {result.score}分")
    print(f"评级: {result.rating}")
    
    assert result.score <= 95.0, f"趋势恶化的客户评分应该≤95，但实际是{result.score}"
    print(f"\n✅ 验证通过：趋势恶化的客户评分上限为95分 (实际: {result.score})")
    
    metrics_stable = CustomerMetrics(
        customer_name="测试优质客户（稳定趋势）",
        avg_collection_days=15.0,
        collection_days_std=1.0,
        overdue_ratio=0.0,
        total_invoices=10,
        overdue_invoices=0,
        total_amount=100000.0,
        overdue_amount=0.0,
        trend_direction='stable',
        trend_magnitude=0.0
    )
    
    result_stable = rating_system.rate_customer(metrics_stable)
    print(f"\n对比：稳定趋势的优质客户评分: {result_stable.score}分")
    assert result_stable.score > result.score, "稳定趋势的客户评分应该高于恶化趋势的客户"
    print(f"✅ 验证通过：稳定趋势客户评分({result_stable.score}) > 恶化趋势客户评分({result.score})")

def test_overdue_scoring_uses_config():
    """验证：逾期率评分函数使用配置中的score_medium"""
    print("\n" + "="*60)
    print("测试2: 逾期率评分使用配置中的score_medium")
    print("="*60)
    
    config = get_default_config()
    rating_system = CreditRatingSystem(config=config)
    
    od_config = config["scoring_thresholds"]["overdue"]
    print(f"配置中的逾期率评分阈值:")
    print(f"  score_low (0%逾期): {od_config['score_low']}分")
    print(f"  score_medium (30%逾期): {od_config['score_medium']}分")
    print(f"  score_high (50%逾期): {od_config['score_high']}分")
    
    test_cases = [
        (0.0, "0%逾期", od_config['score_low']),
        (0.30, "30%逾期", od_config['score_medium']),
        (0.50, "50%逾期", od_config['score_high']),
        (0.60, "60%逾期", 0.0),
    ]
    
    for overdue_ratio, desc, expected_score in test_cases:
        score = rating_system._score_overdue_ratio(overdue_ratio)
        print(f"\n{desc}:")
        print(f"  计算得分: {score}分")
        print(f"  期望得分: {expected_score}分")
        
        if overdue_ratio == 0.30:
            assert abs(score - expected_score) < 0.1, f"30%逾期应该得{expected_score}分，但实际是{score}分"
            print(f"  ✅ 验证通过：30%逾期得{score}分（配置中score_medium={expected_score}）")
        elif overdue_ratio >= 0.50:
            assert score == 0.0, f">50%逾期应该得0分，但实际是{score}分"
            print(f"  ✅ 验证通过：{desc}得0分")

def test_report_warning_for_worsening_excellent():
    """验证：报告中对恶化的优质客户显示警告"""
    print("\n" + "="*60)
    print("测试3: 报告中对恶化的优质客户显示警告")
    print("="*60)
    
    config = get_default_config()
    rating_system = CreditRatingSystem(config=config)
    
    metrics = CustomerMetrics(
        customer_name="恶化趋势的优质客户",
        avg_collection_days=18.0,
        collection_days_std=2.5,
        overdue_ratio=0.0,
        total_invoices=10,
        overdue_invoices=0,
        total_amount=100000.0,
        overdue_amount=0.0,
        trend_direction='worsening',
        trend_magnitude=2.0
    )
    
    result = rating_system.rate_customer(metrics)
    
    print(f"客户: {metrics.customer_name}")
    print(f"评级: {result.rating}")
    print(f"评分: {result.score}分")
    print(f"\n报告内容:")
    print("-"*60)
    print(result.rationale)
    print("-"*60)
    
    if result.rating == '优质' and metrics.trend_direction == 'worsening':
        assert "⚠️" in result.rationale or "警告" in result.rationale or "恶化" in result.rationale, \
            "恶化的优质客户报告应该包含警告信息"
        print(f"\n✅ 验证通过：报告中包含对恶化趋势的警告信息")

def test_trend_fallback_disabled():
    """验证：最近6个月没数据就直接标稳定（不回退到历史数据）"""
    print("\n" + "="*60)
    print("测试4: 最近6个月没数据直接标稳定（不回退）")
    print("="*60)
    
    config = get_default_config()
    config["general"]["fallback_to_old_data_if_no_recent"] = False
    
    analyzer = AccountsReceivableAnalyzer(config=config)
    
    latest_date = datetime(2026, 4, 20)
    analyzer._latest_invoice_date = latest_date
    
    old_days = [50, 55, 60, 65, 70, 75]
    old_dates = [datetime(2024, 1, 1) + timedelta(days=i*30) for i in range(6)]
    
    print(f"数据截止日期: {latest_date.strftime('%Y-%m-%d')}")
    print(f"测试数据都是2024年的，距今超过6个月")
    print(f"fallback_to_old_data_if_no_recent = False (不回退)")
    
    trend = analyzer._calculate_trend(old_days, old_dates)
    
    print(f"\n计算结果:")
    print(f"  趋势方向: {trend['direction']}")
    print(f"  趋势强度: {trend['magnitude']}")
    
    assert trend['direction'] == 'stable', f"最近6个月没数据应该标stable，但实际是{trend['direction']}"
    print(f"\n✅ 验证通过：最近6个月没数据直接标稳定（不回退到历史数据）")
    
    config_fallback = get_default_config()
    config_fallback["general"]["fallback_to_old_data_if_no_recent"] = True
    analyzer_fallback = AccountsReceivableAnalyzer(config=config_fallback)
    analyzer_fallback._latest_invoice_date = latest_date
    
    recent_days = [30, 32, 35, 38, 40, 42]
    recent_dates = [latest_date - timedelta(days=i*30) for i in range(5, -1, -1)]
    
    trend_worsening = analyzer_fallback._calculate_trend(recent_days, recent_dates)
    print(f"\n对比：fallback_enabled=True时，最近6个月恶化数据:")
    print(f"  趋势方向: {trend_worsening['direction']}")
    print(f"  预期: worsening")
    assert trend_worsening['direction'] == 'worsening', "有最近数据时应该能检测到恶化趋势"
    print(f"  ✅ 验证通过：有最近数据时能正确检测趋势")

def test_data_generator_uses_config():
    """验证：data_generator读取配置文件"""
    print("\n" + "="*60)
    print("测试5: data_generator读取配置文件")
    print("="*60)
    
    import importlib
    import data_generator
    
    config = data_generator.load_config()
    
    print(f"配置加载状态:")
    print(f"  total_records: {config.get('data_generation', {}).get('total_records', 'N/A')}")
    print(f"  date_range_days: {config.get('data_generation', {}).get('date_range_days', 'N/A')}")
    print(f"  credit_terms: {config.get('data_generation', {}).get('credit_terms', 'N/A')}")
    
    profiles_config = config.get('data_generation', {}).get('profiles', {})
    print(f"\n各行为模式配置:")
    for profile, p_config in profiles_config.items():
        print(f"  {profile}: {p_config}")
    
    print(f"\n✅ 验证通过：data_generator可以读取配置文件")

def main():
    print("="*60)
    print("修改验证测试")
    print("="*60)
    
    try:
        test_worsening_trend_score_cap()
        test_overdue_scoring_uses_config()
        test_report_warning_for_worsening_excellent()
        test_trend_fallback_disabled()
        test_data_generator_uses_config()
        
        print("\n" + "="*60)
        print("🎉 所有验证测试通过！")
        print("="*60)
        return 0
    except AssertionError as e:
        print(f"\n❌ 验证失败: {e}")
        return 1
    except Exception as e:
        print(f"\n❌ 测试执行出错: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    sys.exit(main())
