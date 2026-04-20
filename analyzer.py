import csv
import math
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from collections import defaultdict


DEFAULT_CREDIT_TERMS = 30


@dataclass
class InvoiceRecord:
    customer_name: str
    invoice_date: datetime
    actual_collection_date: datetime
    invoice_amount: float
    credit_terms_days: int = DEFAULT_CREDIT_TERMS
    
    @property
    def collection_days(self) -> int:
        return (self.actual_collection_date - self.invoice_date).days
    
    @property
    def is_overdue(self) -> bool:
        return self.collection_days > self.credit_terms_days
    
    @property
    def overdue_days(self) -> int:
        return max(0, self.collection_days - self.credit_terms_days)


@dataclass
class CustomerMetrics:
    customer_name: str
    avg_collection_days: float = 0.0
    collection_days_std: float = 0.0
    overdue_ratio: float = 0.0
    total_invoices: int = 0
    overdue_invoices: int = 0
    total_amount: float = 0.0
    overdue_amount: float = 0.0
    trend_direction: str = "stable"
    trend_magnitude: float = 0.0
    latest_collection_days: Optional[float] = None
    raw_collection_days: List[int] = field(default_factory=list)
    invoice_dates: List[datetime] = field(default_factory=list)


class AccountsReceivableAnalyzer:
    def __init__(self, credit_terms_days: int = DEFAULT_CREDIT_TERMS):
        self.credit_terms_days = credit_terms_days
        self.records: List[InvoiceRecord] = []
        self.customer_metrics: Dict[str, CustomerMetrics] = {}
    
    def load_data_from_csv(self, filepath: str) -> int:
        records = []
        with open(filepath, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                credit_days = int(row.get('信用期限天数', self.credit_terms_days))
                record = InvoiceRecord(
                    customer_name=row['客户名称'],
                    invoice_date=datetime.strptime(row['发票日期'], '%Y-%m-%d'),
                    actual_collection_date=datetime.strptime(row['实际回款日期'], '%Y-%m-%d'),
                    invoice_amount=float(row['发票金额']),
                    credit_terms_days=credit_days
                )
                records.append(record)
        
        self.records = sorted(records, key=lambda r: r.invoice_date)
        return len(self.records)
    
    def calculate_all_metrics(self) -> Dict[str, CustomerMetrics]:
        customer_records = defaultdict(list)
        for record in self.records:
            customer_records[record.customer_name].append(record)
        
        self.customer_metrics = {}
        for customer_name, records in customer_records.items():
            metrics = self._calculate_customer_metrics(customer_name, records)
            self.customer_metrics[customer_name] = metrics
        
        return self.customer_metrics
    
    def _calculate_customer_metrics(self, customer_name: str, 
                                     records: List[InvoiceRecord]) -> CustomerMetrics:
        sorted_records = sorted(records, key=lambda r: r.invoice_date)
        
        collection_days = [r.collection_days for r in sorted_records]
        invoice_dates = [r.invoice_date for r in sorted_records]
        
        total_invoices = len(sorted_records)
        overdue_invoices = sum(1 for r in sorted_records if r.is_overdue)
        total_amount = sum(r.invoice_amount for r in sorted_records)
        overdue_amount = sum(r.invoice_amount for r in sorted_records if r.is_overdue)
        
        avg_days = sum(collection_days) / total_invoices if total_invoices > 0 else 0.0
        
        if total_invoices > 1:
            variance = sum((d - avg_days) ** 2 for d in collection_days) / total_invoices
            std_days = math.sqrt(variance)
        else:
            std_days = 0.0
        
        overdue_ratio = overdue_invoices / total_invoices if total_invoices > 0 else 0.0
        
        latest_days = collection_days[-1] if collection_days else None
        
        trend = self._calculate_trend(collection_days, invoice_dates)
        
        return CustomerMetrics(
            customer_name=customer_name,
            avg_collection_days=avg_days,
            collection_days_std=std_days,
            overdue_ratio=overdue_ratio,
            total_invoices=total_invoices,
            overdue_invoices=overdue_invoices,
            total_amount=total_amount,
            overdue_amount=overdue_amount,
            trend_direction=trend['direction'],
            trend_magnitude=trend['magnitude'],
            latest_collection_days=latest_days,
            raw_collection_days=collection_days,
            invoice_dates=invoice_dates
        )
    
    def _calculate_trend(self, collection_days: List[int], 
                         invoice_dates: List[datetime]) -> Dict[str, Any]:
        if len(collection_days) < 3:
            return {'direction': 'stable', 'magnitude': 0.0}
        
        six_months_ago = datetime.now() - timedelta(days=180)
        
        recent_data = []
        for days, inv_date in zip(collection_days, invoice_dates):
            if inv_date >= six_months_ago:
                recent_data.append((days, inv_date))
        
        if len(recent_data) < 3:
            recent_data = list(zip(collection_days, invoice_dates))[-6:]
        
        if len(recent_data) < 2:
            return {'direction': 'stable', 'magnitude': 0.0}
        
        days_list = [d for d, _ in recent_data]
        
        n = len(days_list)
        if n < 2:
            return {'direction': 'stable', 'magnitude': 0.0}
        
        x = list(range(n))
        y = days_list
        
        x_mean = sum(x) / n
        y_mean = sum(y) / n
        
        numerator = sum((x[i] - x_mean) * (y[i] - y_mean) for i in range(n))
        denominator = sum((x[i] - x_mean) ** 2 for i in range(n))
        
        if denominator == 0:
            slope = 0.0
        else:
            slope = numerator / denominator
        
        if slope > 0.5:
            direction = 'worsening'
        elif slope < -0.5:
            direction = 'improving'
        else:
            direction = 'stable'
        
        return {
            'direction': direction,
            'magnitude': slope,
            'recent_days': days_list
        }


@dataclass
class RatingResult:
    customer_name: str
    rating: str
    score: float
    score_breakdown: Dict[str, Dict[str, float]]
    metrics: CustomerMetrics
    rationale: str


RATING_TIERS = [
    ('优质', 85, float('inf')),
    ('正常', 60, 85),
    ('关注', 35, 60),
    ('风险', float('-inf'), 35),
]


class CreditRatingSystem:
    def __init__(self):
        self.rating_weights = {
            'avg_collection_days': 0.35,
            'collection_stability': 0.25,
            'overdue_ratio': 0.30,
            'trend': 0.10,
        }
        
        self.thresholds = {
            'avg_days_excellent': 25,
            'avg_days_good': 35,
            'avg_days_concern': 50,
            'std_stable': 5,
            'std_moderate': 10,
            'std_volatile': 15,
            'overdue_low': 0.10,
            'overdue_medium': 0.30,
            'overdue_high': 0.50,
        }
    
    def rate_customer(self, metrics: CustomerMetrics) -> RatingResult:
        score_breakdown = {}
        
        avg_score = self._score_average_days(metrics.avg_collection_days)
        score_breakdown['avg_collection_days'] = {
            'score': avg_score,
            'weight': self.rating_weights['avg_collection_days'],
            'weighted': avg_score * self.rating_weights['avg_collection_days']
        }
        
        stability_score = self._score_stability(metrics.collection_days_std)
        score_breakdown['collection_stability'] = {
            'score': stability_score,
            'weight': self.rating_weights['collection_stability'],
            'weighted': stability_score * self.rating_weights['collection_stability']
        }
        
        overdue_score = self._score_overdue_ratio(metrics.overdue_ratio)
        score_breakdown['overdue_ratio'] = {
            'score': overdue_score,
            'weight': self.rating_weights['overdue_ratio'],
            'weighted': overdue_score * self.rating_weights['overdue_ratio']
        }
        
        trend_score = self._score_trend(metrics.trend_direction, metrics.trend_magnitude)
        score_breakdown['trend'] = {
            'score': trend_score,
            'weight': self.rating_weights['trend'],
            'weighted': trend_score * self.rating_weights['trend']
        }
        
        total_score = sum(item['weighted'] for item in score_breakdown.values())
        
        rating = self._determine_rating(total_score)
        
        rationale = self._generate_rationale(metrics, score_breakdown, rating, total_score)
        
        return RatingResult(
            customer_name=metrics.customer_name,
            rating=rating,
            score=round(total_score, 2),
            score_breakdown=score_breakdown,
            metrics=metrics,
            rationale=rationale
        )
    
    def _score_average_days(self, avg_days: float) -> float:
        if avg_days <= self.thresholds['avg_days_excellent']:
            return 100.0
        elif avg_days <= self.thresholds['avg_days_good']:
            ratio = (avg_days - self.thresholds['avg_days_excellent']) / \
                    (self.thresholds['avg_days_good'] - self.thresholds['avg_days_excellent'])
            return 100.0 - ratio * 30.0
        elif avg_days <= self.thresholds['avg_days_concern']:
            ratio = (avg_days - self.thresholds['avg_days_good']) / \
                    (self.thresholds['avg_days_concern'] - self.thresholds['avg_days_good'])
            return 70.0 - ratio * 35.0
        else:
            ratio = min((avg_days - self.thresholds['avg_days_concern']) / 30.0, 1.0)
            return 35.0 - ratio * 35.0
    
    def _score_stability(self, std_days: float) -> float:
        if std_days <= self.thresholds['std_stable']:
            return 100.0
        elif std_days <= self.thresholds['std_moderate']:
            ratio = (std_days - self.thresholds['std_stable']) / \
                    (self.thresholds['std_moderate'] - self.thresholds['std_stable'])
            return 100.0 - ratio * 40.0
        elif std_days <= self.thresholds['std_volatile']:
            ratio = (std_days - self.thresholds['std_moderate']) / \
                    (self.thresholds['std_volatile'] - self.thresholds['std_moderate'])
            return 60.0 - ratio * 30.0
        else:
            ratio = min((std_days - self.thresholds['std_volatile']) / 20.0, 1.0)
            return 30.0 - ratio * 30.0
    
    def _score_overdue_ratio(self, overdue_ratio: float) -> float:
        if overdue_ratio <= self.thresholds['overdue_low']:
            ratio = overdue_ratio / self.thresholds['overdue_low']
            return 100.0 - ratio * 20.0
        elif overdue_ratio <= self.thresholds['overdue_medium']:
            ratio = (overdue_ratio - self.thresholds['overdue_low']) / \
                    (self.thresholds['overdue_medium'] - self.thresholds['overdue_low'])
            return 80.0 - ratio * 30.0
        elif overdue_ratio <= self.thresholds['overdue_high']:
            ratio = (overdue_ratio - self.thresholds['overdue_medium']) / \
                    (self.thresholds['overdue_high'] - self.thresholds['overdue_medium'])
            return 50.0 - ratio * 25.0
        else:
            ratio = min((overdue_ratio - self.thresholds['overdue_high']) / 0.5, 1.0)
            return 25.0 - ratio * 25.0
    
    def _score_trend(self, direction: str, magnitude: float) -> float:
        if direction == 'improving':
            bonus = min(abs(magnitude) * 10, 20)
            return 100.0 + bonus
        elif direction == 'stable':
            return 90.0
        else:
            penalty = min(abs(magnitude) * 10, 30)
            return max(50.0, 90.0 - penalty)
    
    def _determine_rating(self, score: float) -> str:
        for rating, lower, upper in RATING_TIERS:
            if lower <= score < upper:
                return rating
        return '风险'
    
    def _generate_rationale(self, metrics: CustomerMetrics, 
                             score_breakdown: Dict, rating: str, score: float) -> str:
        parts = []
        
        parts.append(f"客户: {metrics.customer_name}")
        parts.append(f"信用等级: {rating} (综合评分: {score:.1f}分)")
        parts.append(f"基础数据: 共{metrics.total_invoices}张发票，涉及金额¥{metrics.total_amount:,.2f}")
        parts.append("")
        
        parts.append("=== 详细评分依据 ===")
        
        avg_info = score_breakdown['avg_collection_days']
        parts.append(f"1. 平均回款天数: {metrics.avg_collection_days:.1f}天")
        parts.append(f"   得分: {avg_info['score']:.1f}分 (权重35%)")
        if metrics.avg_collection_days <= 25:
            parts.append("   评价: 回款速度非常优秀，远低于信用期限")
        elif metrics.avg_collection_days <= 35:
            parts.append("   评价: 回款速度良好，基本符合信用期限")
        elif metrics.avg_collection_days <= 50:
            parts.append("   评价: 回款速度偏慢，需要关注")
        else:
            parts.append("   评价: 回款速度严重滞后，风险较高")
        
        parts.append("")
        stability_info = score_breakdown['collection_stability']
        parts.append(f"2. 回款稳定性 (标准差): {metrics.collection_days_std:.1f}天")
        parts.append(f"   得分: {stability_info['score']:.1f}分 (权重25%)")
        if metrics.collection_days_std <= 5:
            parts.append("   评价: 回款非常稳定，可预测性强")
        elif metrics.collection_days_std <= 10:
            parts.append("   评价: 回款基本稳定，小幅波动")
        elif metrics.collection_days_std <= 15:
            parts.append("   评价: 回款波动较大，需要关注")
        else:
            parts.append("   评价: 回款非常不稳定，风险较高")
        
        parts.append("")
        overdue_info = score_breakdown['overdue_ratio']
        parts.append(f"3. 逾期情况:")
        parts.append(f"   逾期发票数: {metrics.overdue_invoices}/{metrics.total_invoices}")
        parts.append(f"   逾期率: {metrics.overdue_ratio*100:.1f}%")
        parts.append(f"   得分: {overdue_info['score']:.1f}分 (权重30%)")
        if metrics.overdue_ratio <= 0.10:
            parts.append("   评价: 逾期情况非常少，信用良好")
        elif metrics.overdue_ratio <= 0.30:
            parts.append("   评价: 有一定逾期，但在可控范围")
        elif metrics.overdue_ratio <= 0.50:
            parts.append("   评价: 逾期情况较多，需要重点关注")
        else:
            parts.append("   评价: 逾期情况严重，信用风险高")
        
        parts.append("")
        trend_info = score_breakdown['trend']
        parts.append(f"4. 回款趋势:")
        trend_desc = {
            'improving': '回款速度正在改善',
            'stable': '回款速度保持稳定',
            'worsening': '回款速度正在恶化'
        }
        parts.append(f"   趋势方向: {trend_desc.get(metrics.trend_direction, '未知')}")
        parts.append(f"   趋势强度: {metrics.trend_magnitude:.2f}")
        parts.append(f"   得分: {trend_info['score']:.1f}分 (权重10%)")
        
        parts.append("")
        parts.append("=== 综合评价 ===")
        
        if rating == '优质':
            parts.append("该客户信用状况优秀，回款及时且稳定，逾期极少。")
            parts.append("建议: 可给予优惠信用政策，优先维护客户关系。")
        elif rating == '正常':
            parts.append("该客户信用状况良好，回款基本正常，偶有小幅逾期。")
            parts.append("建议: 保持常规信用政策，定期跟踪回款情况。")
        elif rating == '关注':
            parts.append("该客户信用状况需关注，回款偏慢或有一定波动，逾期情况值得警惕。")
            parts.append("建议: 收紧信用政策，加强催收力度，增加跟踪频率。")
        else:
            parts.append("该客户信用风险较高，回款严重滞后且不稳定，逾期情况严重。")
            parts.append("建议: 采取严格信用政策，考虑停止新业务，全力催收欠款。")
        
        return "\n".join(parts)


class RatingReportGenerator:
    def __init__(self):
        pass
    
    def generate_summary_report(self, all_ratings: List[RatingResult]) -> str:
        report_parts = []
        
        report_parts.append("=" * 70)
        report_parts.append("                    应收账款客户信用评级汇总报告")
        report_parts.append("=" * 70)
        report_parts.append(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report_parts.append("")
        
        rating_counts = defaultdict(int)
        total_amount = 0.0
        overdue_amount = 0.0
        
        for rating in all_ratings:
            rating_counts[rating.rating] += 1
            total_amount += rating.metrics.total_amount
            overdue_amount += rating.metrics.overdue_amount
        
        report_parts.append("一、评级分布概览")
        report_parts.append("-" * 70)
        report_parts.append(f"总客户数: {len(all_ratings)}")
        report_parts.append(f"应收账款总额: ¥{total_amount:,.2f}")
        report_parts.append(f"逾期账款总额: ¥{overdue_amount:,.2f}")
        report_parts.append(f"整体逾期率: {(overdue_amount/total_amount*100) if total_amount > 0 else 0:.1f}%")
        report_parts.append("")
        
        for tier_name, _, _ in RATING_TIERS:
            count = rating_counts.get(tier_name, 0)
            percentage = (count / len(all_ratings) * 100) if all_ratings else 0
            report_parts.append(f"  {tier_name}客户: {count}家 ({percentage:.1f}%)")
        
        report_parts.append("")
        report_parts.append("二、客户评级详情")
        report_parts.append("-" * 70)
        
        sorted_ratings = sorted(all_ratings, key=lambda r: r.score, reverse=True)
        
        for rating in sorted_ratings:
            m = rating.metrics
            report_parts.append(f"\n客户: {rating.customer_name}")
            report_parts.append(f"  信用等级: {rating.rating}  |  综合评分: {rating.score:.1f}分")
            report_parts.append(f"  平均回款天数: {m.avg_collection_days:.1f}天  |  标准差: {m.collection_days_std:.1f}天")
            report_parts.append(f"  逾期情况: {m.overdue_invoices}/{m.total_invoices}张 ({m.overdue_ratio*100:.1f}%)")
            trend_desc = {'improving': '改善中', 'stable': '稳定', 'worsening': '恶化中'}
            report_parts.append(f"  回款趋势: {trend_desc.get(m.trend_direction, '未知')}")
        
        return "\n".join(report_parts)
    
    def generate_detailed_report(self, rating: RatingResult) -> str:
        report_parts = []
        
        report_parts.append("=" * 70)
        report_parts.append("                    客户信用评级详细报告")
        report_parts.append("=" * 70)
        report_parts.append(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report_parts.append("")
        
        report_parts.append(rating.rationale)
        
        report_parts.append("")
        report_parts.append("=" * 70)
        report_parts.append("                              报告结束")
        report_parts.append("=" * 70)
        
        return "\n".join(report_parts)


def main():
    print("=" * 70)
    print("                应收账款分析与信用评级系统")
    print("=" * 70)
    print()
    
    analyzer = AccountsReceivableAnalyzer()
    csv_path = "accounts_receivable.csv"
    
    print(f"正在加载数据: {csv_path}")
    record_count = analyzer.load_data_from_csv(csv_path)
    print(f"成功加载 {record_count} 条记录")
    print()
    
    print("正在计算客户指标...")
    metrics = analyzer.calculate_all_metrics()
    print(f"完成 {len(metrics)} 个客户的指标计算")
    print()
    
    print("正在进行信用评级...")
    rating_system = CreditRatingSystem()
    all_ratings = []
    
    for customer_name, customer_metrics in metrics.items():
        rating = rating_system.rate_customer(customer_metrics)
        all_ratings.append(rating)
    print("评级完成")
    print()
    
    report_generator = RatingReportGenerator()
    
    summary_report = report_generator.generate_summary_report(all_ratings)
    with open("rating_summary_report.txt", "w", encoding="utf-8") as f:
        f.write(summary_report)
    print("汇总报告已保存至: rating_summary_report.txt")
    
    for rating in all_ratings:
        detailed_report = report_generator.generate_detailed_report(rating)
        safe_filename = "".join(c if c.isalnum() or c in "._-" else "_" 
                                for c in f"detail_{rating.customer_name}.txt")
        with open(safe_filename, "w", encoding="utf-8") as f:
            f.write(detailed_report)
    
    print("各客户详细报告已生成")
    print()
    print("=" * 70)
    print("分析完成！")
    print("=" * 70)
    
    print("\n" + "=" * 70)
    print("汇总报告预览：")
    print("=" * 70)
    print(summary_report)


if __name__ == "__main__":
    main()
