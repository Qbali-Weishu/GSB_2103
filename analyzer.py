import csv
import json
import math
import os
import sys
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from collections import defaultdict
from pathlib import Path


def subtract_calendar_months(date: datetime, months: int) -> datetime:
    total_months = date.year * 12 + date.month - months
    new_year = total_months // 12
    new_month = total_months % 12
    if new_month == 0:
        new_year -= 1
        new_month = 12
    
    new_day = date.day
    while True:
        try:
            return datetime(new_year, new_month, new_day, date.hour, date.minute, date.second)
        except ValueError:
            new_day -= 1
            if new_day < 1:
                new_month -= 1
                if new_month < 1:
                    new_month = 12
                    new_year -= 1
                new_day = 31


def get_config_path() -> str:
    script_dir = Path(__file__).parent.absolute()
    config_path = script_dir / "config.json"
    if not config_path.exists():
        config_path = Path.cwd() / "config.json"
    return str(config_path)


def load_config() -> Dict[str, Any]:
    try:
        config_path = get_config_path()
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"警告: 配置文件未找到，使用默认配置", file=sys.stderr)
        return get_default_config()
    except json.JSONDecodeError as e:
        print(f"警告: 配置文件格式错误: {e}，使用默认配置", file=sys.stderr)
        return get_default_config()
    except Exception as e:
        print(f"警告: 加载配置失败: {e}，使用默认配置", file=sys.stderr)
        return get_default_config()


def get_default_config() -> Dict[str, Any]:
    return {
        "general": {
            "credit_terms_days": 30,
            "trend_months_lookback": 6,
            "min_records_for_trend": 3,
            "max_score": 100.0,
            "max_score_worsening_trend": 84.0,
            "fallback_to_old_data_if_no_recent": True
        },
        "rating_weights": {
            "avg_collection_days": 0.30,
            "collection_stability": 0.25,
            "overdue_ratio": 0.25,
            "trend": 0.20
        },
        "rating_tiers": [
            {"rating": "优质", "min_score": 85.0, "max_score": 999.0},
            {"rating": "正常", "min_score": 60.0, "max_score": 85.0},
            {"rating": "关注", "min_score": 35.0, "max_score": 60.0},
            {"rating": "风险", "min_score": -999.0, "max_score": 35.0}
        ],
        "scoring_thresholds": {
            "avg_days": {
                "excellent": 25.0, "good": 35.0, "concern": 50.0,
                "score_excellent": 100.0, "score_good": 70.0,
                "score_concern": 35.0, "score_poor": 0.0,
                "range_excellent_to_good": 30.0, "range_good_to_concern": 35.0,
                "range_concern_to_poor": 30.0
            },
            "stability": {
                "stable": 5.0, "moderate": 10.0, "volatile": 15.0,
                "score_stable": 100.0, "score_moderate": 60.0,
                "score_volatile": 30.0, "score_poor": 0.0,
                "range_stable_to_moderate": 40.0, "range_moderate_to_volatile": 30.0,
                "range_volatile_to_poor": 20.0
            },
            "overdue": {
                "low": 0.10, "medium": 0.30, "high": 0.50,
                "score_low": 100.0, "score_medium": 50.0, "score_high": 0.0
            },
            "trend": {
                "improving_slope_threshold": -0.5, "worsening_slope_threshold": 0.5,
                "stable_score": 90.0, "improving_bonus_per_slope": 10.0,
                "max_improving_bonus": 20.0, "worsening_penalty_per_slope": 10.0,
                "max_worsening_penalty": 40.0, "min_trend_score": 50.0
            }
        },
        "error_handling": {
            "missing_customer_name": "UNKNOWN",
            "invalid_date_fallback_days": 30,
            "min_invoice_amount": 0.0,
            "max_invoice_amount": 999999999.99,
            "min_collection_days": 0,
            "max_collection_days": 999
        }
    }


CONFIG = load_config()


@dataclass
class InvoiceRecord:
    customer_name: str
    invoice_date: datetime
    actual_collection_date: datetime
    invoice_amount: float
    credit_terms_days: int = CONFIG["general"]["credit_terms_days"]
    
    @property
    def collection_days(self) -> int:
        try:
            days = (self.actual_collection_date - self.invoice_date).days
            error_config = CONFIG["error_handling"]
            return max(error_config["min_collection_days"], 
                       min(days, error_config["max_collection_days"]))
        except Exception:
            return CONFIG["error_handling"]["invalid_date_fallback_days"]
    
    @property
    def is_overdue(self) -> bool:
        try:
            return self.collection_days > self.credit_terms_days
        except Exception:
            return False
    
    @property
    def overdue_days(self) -> int:
        try:
            return max(0, self.collection_days - self.credit_terms_days)
        except Exception:
            return 0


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


@dataclass
class RatingResult:
    customer_name: str
    rating: str
    score: float
    score_breakdown: Dict[str, Dict[str, float]]
    metrics: CustomerMetrics
    rationale: str


class DataValidationError(Exception):
    pass


class AccountsReceivableAnalyzer:
    def __init__(self, credit_terms_days: Optional[int] = None, config: Optional[Dict] = None):
        self.config = config if config else CONFIG
        self.credit_terms_days = credit_terms_days if credit_terms_days else \
            self.config["general"]["credit_terms_days"]
        self.records: List[InvoiceRecord] = []
        self.customer_metrics: Dict[str, CustomerMetrics] = {}
        self._latest_invoice_date: Optional[datetime] = None
    
    def load_data_from_csv(self, filepath: str) -> int:
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"数据文件不存在: {filepath}")
        
        if not os.path.isfile(filepath):
            raise ValueError(f"路径不是文件: {filepath}")
        
        records = []
        errors = []
        
        try:
            with open(filepath, 'r', encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                
                required_columns = ['客户名称', '发票日期', '实际回款日期', '发票金额']
                missing_columns = [col for col in required_columns if col not in reader.fieldnames]
                if missing_columns:
                    raise DataValidationError(f"CSV缺少必要列: {', '.join(missing_columns)}")
                
                for row_num, row in enumerate(reader, start=2):
                    try:
                        record = self._parse_row(row, row_num)
                        if record:
                            records.append(record)
                    except Exception as e:
                        errors.append(f"第{row_num}行: {str(e)}")
                        if len(errors) >= 10:
                            errors.append("...更多错误已省略")
                            break
        
        except DataValidationError:
            raise
        except csv.Error as e:
            raise DataValidationError(f"CSV格式错误: {e}")
        except UnicodeDecodeError as e:
            raise DataValidationError(f"文件编码错误，请使用UTF-8编码: {e}")
        except Exception as e:
            raise DataValidationError(f"读取文件失败: {e}")
        
        if errors:
            print(f"警告: 数据加载过程中发现 {len(errors)} 个问题:")
            for error in errors:
                print(f"  - {error}")
        
        self.records = sorted(records, key=lambda r: r.invoice_date)
        
        if self.records:
            self._latest_invoice_date = max(r.invoice_date for r in self.records)
        
        return len(self.records)
    
    def _parse_row(self, row: Dict[str, str], row_num: int) -> Optional[InvoiceRecord]:
        error_config = self.config["error_handling"]
        
        customer_name = str(row.get('客户名称', '')).strip()
        if not customer_name:
            customer_name = error_config["missing_customer_name"]
        
        try:
            invoice_date = datetime.strptime(row['发票日期'].strip(), '%Y-%m-%d')
        except ValueError as e:
            raise ValueError(f"发票日期格式错误: '{row.get('发票日期', '')}'")
        
        try:
            actual_collection_date = datetime.strptime(row['实际回款日期'].strip(), '%Y-%m-%d')
        except ValueError as e:
            raise ValueError(f"实际回款日期格式错误: '{row.get('实际回款日期', '')}'")
        
        if actual_collection_date < invoice_date:
            raise ValueError(f"回款日期早于发票日期")
        
        try:
            invoice_amount = float(str(row['发票金额']).strip())
            invoice_amount = max(error_config["min_invoice_amount"],
                                 min(invoice_amount, error_config["max_invoice_amount"]))
        except ValueError as e:
            raise ValueError(f"发票金额格式错误: '{row.get('发票金额', '')}'")
        
        if invoice_amount <= 0:
            raise ValueError(f"发票金额必须大于0: {invoice_amount}")
        
        try:
            credit_days_str = row.get('信用期限天数', '').strip()
            if credit_days_str:
                credit_days = int(credit_days_str)
                credit_days = max(1, min(credit_days, 365))
            else:
                credit_days = self.credit_terms_days
        except ValueError:
            credit_days = self.credit_terms_days
        
        return InvoiceRecord(
            customer_name=customer_name,
            invoice_date=invoice_date,
            actual_collection_date=actual_collection_date,
            invoice_amount=invoice_amount,
            credit_terms_days=credit_days
        )
    
    def calculate_all_metrics(self) -> Dict[str, CustomerMetrics]:
        if not self.records:
            raise DataValidationError("没有数据记录可用于计算")
        
        customer_records = defaultdict(list)
        for record in self.records:
            customer_records[record.customer_name].append(record)
        
        self.customer_metrics = {}
        for customer_name, records in customer_records.items():
            try:
                metrics = self._calculate_customer_metrics(customer_name, records)
                self.customer_metrics[customer_name] = metrics
            except Exception as e:
                print(f"警告: 计算客户 '{customer_name}' 指标失败: {e}")
        
        if not self.customer_metrics:
            raise DataValidationError("没有成功计算任何客户的指标")
        
        return self.customer_metrics
    
    def _calculate_customer_metrics(self, customer_name: str, 
                                     records: List[InvoiceRecord]) -> CustomerMetrics:
        if not records:
            raise ValueError(f"客户 '{customer_name}' 没有记录")
        
        sorted_records = sorted(records, key=lambda r: r.invoice_date)
        
        collection_days = [r.collection_days for r in sorted_records]
        invoice_dates = [r.invoice_date for r in sorted_records]
        
        total_invoices = len(sorted_records)
        overdue_invoices = sum(1 for r in sorted_records if r.is_overdue)
        
        try:
            total_amount = sum(r.invoice_amount for r in sorted_records)
            overdue_amount = sum(r.invoice_amount for r in sorted_records if r.is_overdue)
        except TypeError as e:
            raise ValueError(f"金额计算错误: {e}")
        
        if total_invoices <= 0:
            return CustomerMetrics(customer_name=customer_name)
        
        avg_days = sum(collection_days) / total_invoices
        
        if total_invoices > 1:
            try:
                variance = sum((d - avg_days) ** 2 for d in collection_days) / total_invoices
                std_days = math.sqrt(variance) if variance >= 0 else 0.0
            except Exception:
                std_days = 0.0
        else:
            std_days = 0.0
        
        overdue_ratio = overdue_invoices / total_invoices
        
        latest_days = collection_days[-1] if collection_days else None
        
        try:
            trend = self._calculate_trend(collection_days, invoice_dates)
        except Exception as e:
            print(f"警告: 计算趋势失败: {e}")
            trend = {'direction': 'stable', 'magnitude': 0.0}
        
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
        general_config = self.config["general"]
        trend_config = self.config["scoring_thresholds"]["trend"]
        
        min_records = general_config["min_records_for_trend"]
        if len(collection_days) < min_records:
            return {'direction': 'stable', 'magnitude': 0.0}
        
        if not self._latest_invoice_date:
            if invoice_dates:
                self._latest_invoice_date = max(invoice_dates)
            else:
                return {'direction': 'stable', 'magnitude': 0.0}
        
        lookback_months = general_config["trend_months_lookback"]
        cutoff_date = subtract_calendar_months(self._latest_invoice_date, lookback_months)
        
        recent_data = []
        for days, inv_date in zip(collection_days, invoice_dates):
            if inv_date >= cutoff_date:
                recent_data.append((days, inv_date))
        
        fallback_enabled = general_config.get("fallback_to_old_data_if_no_recent", False)
        
        if len(recent_data) < min_records:
            if fallback_enabled:
                recent_data = list(zip(collection_days, invoice_dates))[-6:]
                if len(recent_data) < min_records:
                    return {'direction': 'stable', 'magnitude': 0.0}
            else:
                return {'direction': 'stable', 'magnitude': 0.0}
        
        days_list = [d for d, _ in recent_data]
        
        n = len(days_list)
        if n < 2:
            return {'direction': 'stable', 'magnitude': 0.0}
        
        x = list(range(n))
        y = days_list
        
        try:
            x_mean = sum(x) / n
            y_mean = sum(y) / n
            
            numerator = sum((x[i] - x_mean) * (y[i] - y_mean) for i in range(n))
            denominator = sum((x[i] - x_mean) ** 2 for i in range(n))
            
            if denominator == 0:
                slope = 0.0
            else:
                slope = numerator / denominator
        except Exception as e:
            print(f"警告: 趋势计算异常: {e}")
            return {'direction': 'stable', 'magnitude': 0.0}
        
        if slope > trend_config["worsening_slope_threshold"]:
            direction = 'worsening'
        elif slope < trend_config["improving_slope_threshold"]:
            direction = 'improving'
        else:
            direction = 'stable'
        
        return {
            'direction': direction,
            'magnitude': slope,
            'recent_days': days_list
        }


class CreditRatingSystem:
    def __init__(self, config: Optional[Dict] = None):
        self.config = config if config else CONFIG
        self.rating_weights = self.config["rating_weights"]
        self.thresholds = self.config["scoring_thresholds"]
        self.rating_tiers = self.config["rating_tiers"]
        self.max_score = self.config["general"]["max_score"]
    
    def rate_customer(self, metrics: CustomerMetrics) -> RatingResult:
        if not metrics or metrics.total_invoices <= 0:
            raise ValueError("客户指标无效或没有发票记录")
        
        score_breakdown = {}
        
        try:
            avg_score = self._score_average_days(metrics.avg_collection_days)
            score_breakdown['avg_collection_days'] = {
                'score': round(avg_score, 2),
                'weight': self.rating_weights['avg_collection_days'],
                'weighted': round(avg_score * self.rating_weights['avg_collection_days'], 4)
            }
        except Exception as e:
            print(f"警告: 计算平均回款天数评分失败: {e}")
            avg_score = 50.0
            score_breakdown['avg_collection_days'] = {
                'score': 50.0, 'weight': self.rating_weights['avg_collection_days'], 'weighted': 17.5
            }
        
        try:
            stability_score = self._score_stability(metrics.collection_days_std)
            score_breakdown['collection_stability'] = {
                'score': round(stability_score, 2),
                'weight': self.rating_weights['collection_stability'],
                'weighted': round(stability_score * self.rating_weights['collection_stability'], 4)
            }
        except Exception as e:
            print(f"警告: 计算稳定性评分失败: {e}")
            stability_score = 50.0
            score_breakdown['collection_stability'] = {
                'score': 50.0, 'weight': self.rating_weights['collection_stability'], 'weighted': 12.5
            }
        
        try:
            overdue_score = self._score_overdue_ratio(metrics.overdue_ratio)
            score_breakdown['overdue_ratio'] = {
                'score': round(overdue_score, 2),
                'weight': self.rating_weights['overdue_ratio'],
                'weighted': round(overdue_score * self.rating_weights['overdue_ratio'], 4)
            }
        except Exception as e:
            print(f"警告: 计算逾期率评分失败: {e}")
            overdue_score = 50.0
            score_breakdown['overdue_ratio'] = {
                'score': 50.0, 'weight': self.rating_weights['overdue_ratio'], 'weighted': 15.0
            }
        
        try:
            trend_score = self._score_trend(metrics.trend_direction, metrics.trend_magnitude)
            score_breakdown['trend'] = {
                'score': round(trend_score, 2),
                'weight': self.rating_weights['trend'],
                'weighted': round(trend_score * self.rating_weights['trend'], 4)
            }
        except Exception as e:
            print(f"警告: 计算趋势评分失败: {e}")
            trend_score = 70.0
            score_breakdown['trend'] = {
                'score': 70.0, 'weight': self.rating_weights['trend'], 'weighted': 7.0
            }
        
        raw_total_score = sum(item['weighted'] for item in score_breakdown.values())
        
        if metrics.trend_direction == 'worsening':
            max_score_for_worsening = self.config["general"].get("max_score_worsening_trend", 84.0)
            effective_max_score = max_score_for_worsening
        else:
            effective_max_score = self.max_score
        
        if raw_total_score > effective_max_score:
            compression_ratio = effective_max_score / raw_total_score
            for key in score_breakdown:
                score_breakdown[key]['weighted'] = round(
                    score_breakdown[key]['weighted'] * compression_ratio, 4
                )
                score_breakdown[key]['score'] = round(
                    score_breakdown[key]['score'] * compression_ratio, 2
                )
            total_score = effective_max_score
        elif raw_total_score < 0:
            total_score = 0.0
        else:
            total_score = raw_total_score
        
        total_score = max(0.0, min(total_score, effective_max_score))
        
        try:
            rating = self._determine_rating(total_score)
        except Exception as e:
            print(f"警告: 确定评级失败: {e}")
            rating = '关注'
        
        try:
            rationale = self._generate_rationale(metrics, score_breakdown, rating, total_score)
        except Exception as e:
            print(f"警告: 生成评级说明失败: {e}")
            rationale = f"客户: {metrics.customer_name}\n信用等级: {rating}\n综合评分: {total_score:.1f}分"
        
        return RatingResult(
            customer_name=metrics.customer_name,
            rating=rating,
            score=round(total_score, 2),
            score_breakdown=score_breakdown,
            metrics=metrics,
            rationale=rationale
        )
    
    def _score_average_days(self, avg_days: float) -> float:
        config = self.thresholds["avg_days"]
        
        if avg_days <= 0:
            return config["score_excellent"]
        
        if avg_days <= config["excellent"]:
            return config["score_excellent"]
        
        elif avg_days <= config["good"]:
            ratio = (avg_days - config["excellent"]) / (config["good"] - config["excellent"])
            return config["score_excellent"] - ratio * config["range_excellent_to_good"]
        
        elif avg_days <= config["concern"]:
            ratio = (avg_days - config["good"]) / (config["concern"] - config["good"])
            return config["score_good"] - ratio * config["range_good_to_concern"]
        
        else:
            ratio = min((avg_days - config["concern"]) / config["range_concern_to_poor"], 1.0)
            return max(config["score_poor"], config["score_concern"] - ratio * config["range_concern_to_poor"])
    
    def _score_stability(self, std_days: float) -> float:
        config = self.thresholds["stability"]
        
        if std_days < 0:
            return config["score_stable"]
        
        if std_days <= config["stable"]:
            return config["score_stable"]
        
        elif std_days <= config["moderate"]:
            ratio = (std_days - config["stable"]) / (config["moderate"] - config["stable"])
            return config["score_stable"] - ratio * config["range_stable_to_moderate"]
        
        elif std_days <= config["volatile"]:
            ratio = (std_days - config["moderate"]) / (config["volatile"] - config["moderate"])
            return config["score_moderate"] - ratio * config["range_moderate_to_volatile"]
        
        else:
            ratio = min((std_days - config["volatile"]) / config["range_volatile_to_poor"], 1.0)
            return max(config["score_poor"], config["score_volatile"] - ratio * config["range_volatile_to_poor"])
    
    def _score_overdue_ratio(self, overdue_ratio: float) -> float:
        config = self.thresholds["overdue"]
        
        if overdue_ratio < 0:
            return config["score_low"]
        
        overdue_ratio = min(overdue_ratio, 1.0)
        
        if overdue_ratio <= config["medium"]:
            ratio = overdue_ratio / config["medium"]
            score_drop = config["score_low"] - config["score_medium"]
            return config["score_low"] - ratio * score_drop
        
        elif overdue_ratio <= config["high"]:
            ratio = (overdue_ratio - config["medium"]) / (config["high"] - config["medium"])
            score_drop = config["score_medium"] - config["score_high"]
            return config["score_medium"] - ratio * score_drop
        
        else:
            return 0.0
    
    def _score_trend(self, direction: str, magnitude: float) -> float:
        config = self.thresholds["trend"]
        
        if direction == 'improving':
            bonus = min(abs(magnitude) * config["improving_bonus_per_slope"], 
                        config["max_improving_bonus"])
            return min(config["stable_score"] + bonus, self.max_score)
        
        elif direction == 'stable':
            return config["stable_score"]
        
        else:
            penalty = min(abs(magnitude) * config["worsening_penalty_per_slope"],
                         config["max_worsening_penalty"])
            return max(config["min_trend_score"], config["stable_score"] - penalty)
    
    def _determine_rating(self, score: float) -> str:
        for tier in self.rating_tiers:
            if tier["min_score"] <= score < tier["max_score"]:
                return tier["rating"]
        return '风险'
    
    def _generate_rationale(self, metrics: CustomerMetrics, 
                             score_breakdown: Dict, rating: str, score: float) -> str:
        parts = []
        
        parts.append(f"客户: {metrics.customer_name}")
        parts.append(f"信用等级: {rating} (综合评分: {score:.1f}分)")
        parts.append(f"基础数据: 共{metrics.total_invoices}张发票，涉及金额¥{metrics.total_amount:,.2f}")
        parts.append("")
        
        parts.append("=== 详细评分依据 ===")
        
        avg_info = score_breakdown.get('avg_collection_days', {})
        parts.append(f"1. 平均回款天数: {metrics.avg_collection_days:.1f}天")
        parts.append(f"   得分: {avg_info.get('score', 0):.1f}分 (权重{self.rating_weights['avg_collection_days']*100:.0f}%)")
        avg_config = self.thresholds["avg_days"]
        if metrics.avg_collection_days <= avg_config["excellent"]:
            parts.append("   评价: 回款速度非常优秀，远低于信用期限")
        elif metrics.avg_collection_days <= avg_config["good"]:
            parts.append("   评价: 回款速度良好，基本符合信用期限")
        elif metrics.avg_collection_days <= avg_config["concern"]:
            parts.append("   评价: 回款速度偏慢，需要关注")
        else:
            parts.append("   评价: 回款速度严重滞后，风险较高")
        
        parts.append("")
        stability_info = score_breakdown.get('collection_stability', {})
        parts.append(f"2. 回款稳定性 (标准差): {metrics.collection_days_std:.1f}天")
        parts.append(f"   得分: {stability_info.get('score', 0):.1f}分 (权重{self.rating_weights['collection_stability']*100:.0f}%)")
        stab_config = self.thresholds["stability"]
        if metrics.collection_days_std <= stab_config["stable"]:
            parts.append("   评价: 回款非常稳定，可预测性强")
        elif metrics.collection_days_std <= stab_config["moderate"]:
            parts.append("   评价: 回款基本稳定，小幅波动")
        elif metrics.collection_days_std <= stab_config["volatile"]:
            parts.append("   评价: 回款波动较大，需要关注")
        else:
            parts.append("   评价: 回款非常不稳定，风险较高")
        
        parts.append("")
        overdue_info = score_breakdown.get('overdue_ratio', {})
        parts.append(f"3. 逾期情况:")
        parts.append(f"   逾期发票数: {metrics.overdue_invoices}/{metrics.total_invoices}")
        parts.append(f"   逾期率: {metrics.overdue_ratio*100:.1f}%")
        parts.append(f"   得分: {overdue_info.get('score', 0):.1f}分 (权重{self.rating_weights['overdue_ratio']*100:.0f}%)")
        od_config = self.thresholds["overdue"]
        if metrics.overdue_ratio <= od_config["low"]:
            parts.append("   评价: 逾期情况非常少，信用良好")
        elif metrics.overdue_ratio <= od_config["medium"]:
            parts.append("   评价: 有一定逾期，但在可控范围")
        elif metrics.overdue_ratio <= od_config["high"]:
            parts.append("   评价: 逾期情况较多，需要重点关注")
        else:
            parts.append("   评价: 逾期情况严重，信用风险高")
        
        parts.append("")
        trend_info = score_breakdown.get('trend', {})
        parts.append(f"4. 回款趋势:")
        trend_desc = {
            'improving': '回款速度正在改善',
            'stable': '回款速度保持稳定',
            'worsening': '回款速度正在恶化'
        }
        parts.append(f"   趋势方向: {trend_desc.get(metrics.trend_direction, '未知')}")
        parts.append(f"   趋势强度: {metrics.trend_magnitude:.2f}")
        parts.append(f"   得分: {trend_info.get('score', 0):.1f}分 (权重{self.rating_weights['trend']*100:.0f}%)")
        
        parts.append("")
        parts.append("=== 综合评价 ===")
        
        if rating == '优质':
            if metrics.trend_direction == 'worsening':
                parts.append("⚠️ 警告: 该客户虽评级为优质，但回款趋势正在恶化！")
                parts.append("该客户历史信用状况优秀，回款及时且稳定，逾期极少。")
                parts.append("但近期回款速度有恶化迹象，需要密切关注。")
                parts.append("建议: 维持当前信用政策，但增加跟踪频率，密切关注回款趋势变化。")
            else:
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
    def __init__(self, config: Optional[Dict] = None):
        self.config = config if config else CONFIG
    
    def generate_summary_report(self, all_ratings: List[RatingResult]) -> str:
        report_parts = []
        
        report_parts.append("=" * 70)
        report_parts.append("                    应收账款客户信用评级汇总报告")
        report_parts.append("=" * 70)
        report_parts.append(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report_parts.append("")
        
        rating_counts = defaultdict(int)
        trend_counts = defaultdict(int)
        total_amount = 0.0
        overdue_amount = 0.0
        
        for rating in all_ratings:
            rating_counts[rating.rating] += 1
            trend_counts[rating.metrics.trend_direction] += 1
            total_amount += rating.metrics.total_amount
            overdue_amount += rating.metrics.overdue_amount
        
        report_parts.append("一、评级分布概览")
        report_parts.append("-" * 70)
        report_parts.append(f"总客户数: {len(all_ratings)}")
        report_parts.append(f"应收账款总额: ¥{total_amount:,.2f}")
        report_parts.append(f"逾期账款总额: ¥{overdue_amount:,.2f}")
        if total_amount > 0:
            report_parts.append(f"整体逾期率: {(overdue_amount/total_amount*100):.1f}%")
        else:
            report_parts.append("整体逾期率: 0.0%")
        report_parts.append("")
        
        for tier in self.config["rating_tiers"]:
            tier_name = tier["rating"]
            count = rating_counts.get(tier_name, 0)
            if all_ratings:
                percentage = (count / len(all_ratings) * 100)
            else:
                percentage = 0.0
            report_parts.append(f"  {tier_name}客户: {count}家 ({percentage:.1f}%)")
        
        report_parts.append("")
        report_parts.append("二、回款趋势统计")
        report_parts.append("-" * 70)
        
        trend_desc = {'improving': '改善中', 'stable': '稳定', 'worsening': '恶化中'}
        for trend_key in ['improving', 'stable', 'worsening']:
            count = trend_counts.get(trend_key, 0)
            if all_ratings:
                percentage = (count / len(all_ratings) * 100)
            else:
                percentage = 0.0
            report_parts.append(f"  {trend_desc.get(trend_key, trend_key)}: {count}家 ({percentage:.1f}%)")
        
        report_parts.append("")
        report_parts.append("三、客户评级详情")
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
    
    try:
        config = load_config()
        print(f"配置文件已加载: {get_config_path()}")
    except Exception as e:
        print(f"警告: 加载配置失败，使用默认配置: {e}")
        config = get_default_config()
    
    try:
        analyzer = AccountsReceivableAnalyzer(config=config)
        csv_path = "accounts_receivable.csv"
        
        print(f"\n正在加载数据: {csv_path}")
        record_count = analyzer.load_data_from_csv(csv_path)
        print(f"成功加载 {record_count} 条记录")
        
        if analyzer._latest_invoice_date:
            print(f"数据截止日期: {analyzer._latest_invoice_date.strftime('%Y-%m-%d')}")
        
        print("\n正在计算客户指标...")
        metrics = analyzer.calculate_all_metrics()
        print(f"完成 {len(metrics)} 个客户的指标计算")
        
        print("\n正在进行信用评级...")
        rating_system = CreditRatingSystem(config=config)
        all_ratings = []
        
        for customer_name, customer_metrics in metrics.items():
            try:
                rating = rating_system.rate_customer(customer_metrics)
                all_ratings.append(rating)
            except Exception as e:
                print(f"警告: 客户 '{customer_name}' 评级失败: {e}")
        
        print(f"评级完成，成功评级 {len(all_ratings)} 个客户")
        
        report_generator = RatingReportGenerator(config=config)
        
        summary_report = report_generator.generate_summary_report(all_ratings)
        with open("rating_summary_report.txt", "w", encoding="utf-8") as f:
            f.write(summary_report)
        print("\n汇总报告已保存至: rating_summary_report.txt")
        
        for rating in all_ratings:
            try:
                detailed_report = report_generator.generate_detailed_report(rating)
                safe_filename = "".join(c if c.isalnum() or c in "._-" else "_" 
                                        for c in f"detail_{rating.customer_name}.txt")
                with open(safe_filename, "w", encoding="utf-8") as f:
                    f.write(detailed_report)
            except Exception as e:
                print(f"警告: 生成客户 '{rating.customer_name}' 详细报告失败: {e}")
        
        print("各客户详细报告已生成")
        
        print("\n" + "=" * 70)
        print("分析完成！")
        print("=" * 70)
        
        print("\n" + "=" * 70)
        print("汇总报告预览：")
        print("=" * 70)
        print(summary_report)
        
    except FileNotFoundError as e:
        print(f"\n错误: {e}")
        print("请确保数据文件存在于当前目录")
        sys.exit(1)
    except DataValidationError as e:
        print(f"\n数据验证错误: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n运行时错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
