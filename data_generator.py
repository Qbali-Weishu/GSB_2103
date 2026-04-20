import csv
import json
import os
import random
from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional

DEFAULT_CONFIG = {
    "data_generation": {
        "total_records": 200,
        "date_range_days": 730,
        "credit_terms": 30,
        "profiles": {
            "excellent": {
                "days_min": 15, "days_max": 25, "overdue_probability": 0.0,
                "amount_min": 50000, "amount_max": 200000
            },
            "normal": {
                "days_min": 25, "days_max": 35, "overdue_probability": 0.15,
                "overdue_days_min": 35, "overdue_days_max": 45,
                "amount_min": 20000, "amount_max": 100000
            },
            "watch": {
                "days_min": 30, "days_max": 50, "overdue_probability": 0.35,
                "overdue_days_min": 45, "overdue_days_max": 60,
                "amount_min": 10000, "amount_max": 80000
            },
            "risk": {
                "base_days_start": 40, "base_days_end": 80,
                "overdue_probability_start": 0.6, "overdue_probability_end": 0.9,
                "jitter_min": -5, "jitter_max": 10, "min_days": 35,
                "amount_min": 5000, "amount_max": 50000
            },
            "mixed": {
                "first_half_days_min": 20, "first_half_days_max": 30,
                "first_half_overdue_prob": 0.1,
                "second_half_days_min": 40, "second_half_days_max": 60,
                "second_half_overdue_prob": 0.5,
                "amount_min": 15000, "amount_max": 120000
            }
        }
    }
}

CUSTOMER_PROFILES = [
    ("准时优质客户A", "excellent"),
    ("准时优质客户B", "excellent"),
    ("准时优质客户C", "excellent"),
    ("准时优质客户D", "excellent"),
    ("准时优质客户E", "excellent"),
    ("正常稳定客户A", "normal"),
    ("正常稳定客户B", "normal"),
    ("正常稳定客户C", "normal"),
    ("正常稳定客户D", "normal"),
    ("正常波动客户E", "normal"),
    ("关注波动客户A", "watch"),
    ("关注波动客户B", "watch"),
    ("关注波动客户C", "watch"),
    ("关注延迟客户D", "watch"),
    ("风险恶化客户A", "risk"),
    ("风险恶化客户B", "risk"),
    ("风险高逾期客户C", "risk"),
    ("风险持续恶化D", "risk"),
    ("混合模式客户A", "mixed"),
    ("混合模式客户B", "mixed"),
]

def load_config(config_path: str = "config.json") -> Dict:
    if os.path.exists(config_path):
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"警告: 无法加载配置文件 {config_path}: {e}，使用默认配置")
            return DEFAULT_CONFIG
    else:
        print(f"警告: 配置文件 {config_path} 不存在，使用默认配置")
        return DEFAULT_CONFIG

def generate_invoice_dates(start_date: datetime, end_date: datetime, count: int) -> List[datetime]:
    dates = []
    delta = (end_date - start_date) / (count + 1)
    for i in range(count):
        base_date = start_date + delta * (i + 1)
        jitter = random.randint(-7, 7)
        dates.append(base_date + timedelta(days=jitter))
    return sorted(dates)

def generate_collection_days(profile: str, invoice_index: int, total_invoices: int, config: Dict) -> Tuple[int, bool]:
    profiles_config = config.get("data_generation", {}).get("profiles", {})
    
    if profile == "excellent":
        p_config = profiles_config.get("excellent", {})
        base_days = random.randint(p_config.get("days_min", 15), p_config.get("days_max", 25))
        is_overdue = random.random() < p_config.get("overdue_probability", 0.0)
        return base_days, is_overdue
    
    elif profile == "normal":
        p_config = profiles_config.get("normal", {})
        base_days = random.randint(p_config.get("days_min", 25), p_config.get("days_max", 35))
        is_overdue = random.random() < p_config.get("overdue_probability", 0.15)
        if is_overdue:
            base_days = random.randint(p_config.get("overdue_days_min", 35), p_config.get("overdue_days_max", 45))
        return base_days, is_overdue
    
    elif profile == "watch":
        p_config = profiles_config.get("watch", {})
        base_days = random.randint(p_config.get("days_min", 30), p_config.get("days_max", 50))
        is_overdue = random.random() < p_config.get("overdue_probability", 0.35)
        if is_overdue:
            base_days = random.randint(p_config.get("overdue_days_min", 45), p_config.get("overdue_days_max", 60))
        return base_days, is_overdue
    
    elif profile == "risk":
        p_config = profiles_config.get("risk", {})
        progress = invoice_index / total_invoices
        base_days = int(p_config.get("base_days_start", 40) + progress * (p_config.get("base_days_end", 80) - p_config.get("base_days_start", 40)))
        jitter = random.randint(p_config.get("jitter_min", -5), p_config.get("jitter_max", 10))
        base_days = max(p_config.get("min_days", 35), base_days + jitter)
        overdue_prob = p_config.get("overdue_probability_start", 0.6) + progress * (p_config.get("overdue_probability_end", 0.9) - p_config.get("overdue_probability_start", 0.6))
        is_overdue = random.random() < overdue_prob
        return base_days, is_overdue
    
    elif profile == "mixed":
        p_config = profiles_config.get("mixed", {})
        first_half = invoice_index < total_invoices / 2
        if first_half:
            base_days = random.randint(p_config.get("first_half_days_min", 20), p_config.get("first_half_days_max", 30))
            is_overdue = random.random() < p_config.get("first_half_overdue_prob", 0.1)
        else:
            base_days = random.randint(p_config.get("second_half_days_min", 40), p_config.get("second_half_days_max", 60))
            is_overdue = random.random() < p_config.get("second_half_overdue_prob", 0.5)
        return base_days, is_overdue
    
    else:
        return random.randint(20, 40), random.random() < 0.2

def generate_invoice_amount(profile: str, config: Dict) -> float:
    profiles_config = config.get("data_generation", {}).get("profiles", {})
    p_config = profiles_config.get(profile, {})
    
    amount_min = p_config.get("amount_min", 20000)
    amount_max = p_config.get("amount_max", 100000)
    
    base_amount = random.randint(amount_min, amount_max)
    return round(base_amount * (1 + random.uniform(-0.2, 0.2)), 2)

def generate_demo_data(config: Optional[Dict] = None) -> List[Dict]:
    if config is None:
        config = load_config()
    
    records = []
    end_date = datetime.now()
    date_range_days = config.get("data_generation", {}).get("date_range_days", 730)
    start_date = end_date - timedelta(days=date_range_days)
    
    total_target_records = config.get("data_generation", {}).get("total_records", 200)
    credit_terms = config.get("data_generation", {}).get("credit_terms", 30)
    
    profiles_config = config.get("data_generation", {}).get("profiles", {})
    max_collection_days = 0
    for profile_name, p_config in profiles_config.items():
        if profile_name == "risk":
            max_days = p_config.get("base_days_end", 80) + p_config.get("jitter_max", 10)
        elif profile_name == "mixed":
            max_days = max(
                p_config.get("first_half_days_max", 30),
                p_config.get("second_half_days_max", 60)
            )
        else:
            max_days = p_config.get("days_max", 50)
            if "overdue_days_max" in p_config:
                max_days = max(max_days, p_config["overdue_days_max"])
        max_collection_days = max(max_collection_days, max_days)
    
    invoice_end_date = end_date - timedelta(days=max_collection_days)
    
    customers_in_use = CUSTOMER_PROFILES[:min(20, len(CUSTOMER_PROFILES))]
    
    base_invoices_per_customer = total_target_records // len(customers_in_use)
    extra_invoices = total_target_records % len(customers_in_use)
    
    for idx, (customer_name, profile) in enumerate(customers_in_use):
        num_invoices = base_invoices_per_customer + (1 if idx < extra_invoices else 0)
        invoice_dates = generate_invoice_dates(start_date, invoice_end_date, num_invoices)
        
        for inv_idx, invoice_date in enumerate(invoice_dates):
            collection_days, is_overdue = generate_collection_days(profile, inv_idx, num_invoices, config)
            actual_collection_date = invoice_date + timedelta(days=collection_days)
            
            if actual_collection_date > end_date:
                max_possible_days = (end_date - invoice_date).days
                if max_possible_days >= 0:
                    collection_days = max_possible_days
                    actual_collection_date = end_date
                else:
                    continue
            
            invoice_amount = generate_invoice_amount(profile, config)
            
            record = {
                "客户名称": customer_name,
                "发票日期": invoice_date.strftime("%Y-%m-%d"),
                "实际回款日期": actual_collection_date.strftime("%Y-%m-%d"),
                "发票金额": invoice_amount,
                "信用期限天数": credit_terms,
                "预设行为模式": profile,
            }
            records.append(record)
    
    return sorted(records, key=lambda x: x["发票日期"])

def save_to_csv(records: List[Dict], filename: str = "accounts_receivable.csv"):
    if not records:
        raise ValueError("没有记录可保存")
    
    fieldnames = list(records[0].keys())
    
    with open(filename, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)
    
    print(f"已生成 {len(records)} 条记录，保存至 {filename}")
    print(f"共涉及 {len(set(r['客户名称'] for r in records))} 个客户")
    
    profile_counts = {}
    for r in records:
        profile = r["预设行为模式"]
        profile_counts[profile] = profile_counts.get(profile, 0) + 1
    
    print("\n预设行为模式分布：")
    for profile, count in sorted(profile_counts.items()):
        print(f"  {profile}: {count} 条记录")

if __name__ == "__main__":
    random.seed(42)
    config = load_config()
    data = generate_demo_data(config)
    save_to_csv(data)
