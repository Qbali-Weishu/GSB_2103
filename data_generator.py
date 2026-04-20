import csv
import random
from datetime import datetime, timedelta
from typing import List, Dict, Tuple

CREDIT_TERMS_DAYS = 30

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

def generate_invoice_dates(start_date: datetime, end_date: datetime, count: int) -> List[datetime]:
    dates = []
    delta = (end_date - start_date) / (count + 1)
    for i in range(count):
        base_date = start_date + delta * (i + 1)
        jitter = random.randint(-7, 7)
        dates.append(base_date + timedelta(days=jitter))
    return sorted(dates)

def generate_collection_days(profile: str, invoice_index: int, total_invoices: int) -> Tuple[int, bool]:
    if profile == "excellent":
        base_days = random.randint(15, 25)
        is_overdue = False
        return base_days, is_overdue
    
    elif profile == "normal":
        base_days = random.randint(25, 35)
        is_overdue = random.random() < 0.15
        if is_overdue:
            base_days = random.randint(35, 45)
        return base_days, is_overdue
    
    elif profile == "watch":
        base_days = random.randint(30, 50)
        is_overdue = random.random() < 0.35
        if is_overdue:
            base_days = random.randint(45, 60)
        return base_days, is_overdue
    
    elif profile == "risk":
        progress = invoice_index / total_invoices
        base_days = int(40 + progress * 40)
        jitter = random.randint(-5, 10)
        base_days = max(35, base_days + jitter)
        is_overdue = random.random() < 0.6 + progress * 0.3
        return base_days, is_overdue
    
    elif profile == "mixed":
        first_half = invoice_index < total_invoices / 2
        if first_half:
            base_days = random.randint(20, 30)
            is_overdue = random.random() < 0.1
        else:
            base_days = random.randint(40, 60)
            is_overdue = random.random() < 0.5
        return base_days, is_overdue
    
    else:
        return random.randint(20, 40), random.random() < 0.2

def generate_invoice_amount(profile: str) -> float:
    base_amounts = {
        "excellent": random.randint(50000, 200000),
        "normal": random.randint(20000, 100000),
        "watch": random.randint(10000, 80000),
        "risk": random.randint(5000, 50000),
        "mixed": random.randint(15000, 120000),
    }
    return round(base_amounts[profile] * (1 + random.uniform(-0.2, 0.2)), 2)

def generate_demo_data() -> List[Dict]:
    records = []
    end_date = datetime.now()
    start_date = end_date - timedelta(days=730)
    
    total_target_records = 200
    customers_in_use = CUSTOMER_PROFILES[:min(20, len(CUSTOMER_PROFILES))]
    
    base_invoices_per_customer = total_target_records // len(customers_in_use)
    extra_invoices = total_target_records % len(customers_in_use)
    
    for idx, (customer_name, profile) in enumerate(customers_in_use):
        num_invoices = base_invoices_per_customer + (1 if idx < extra_invoices else 0)
        invoice_dates = generate_invoice_dates(start_date, end_date, num_invoices)
        
        for inv_idx, invoice_date in enumerate(invoice_dates):
            collection_days, is_overdue = generate_collection_days(profile, inv_idx, num_invoices)
            actual_collection_date = invoice_date + timedelta(days=collection_days)
            invoice_amount = generate_invoice_amount(profile)
            
            record = {
                "客户名称": customer_name,
                "发票日期": invoice_date.strftime("%Y-%m-%d"),
                "实际回款日期": actual_collection_date.strftime("%Y-%m-%d"),
                "发票金额": invoice_amount,
                "信用期限天数": CREDIT_TERMS_DAYS,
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
    data = generate_demo_data()
    save_to_csv(data)
