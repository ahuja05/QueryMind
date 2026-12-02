"""Generate a realistic, deterministic e-commerce dataset for demos and the evaluation benchmark.

Usage:  python eval/make_sample_data.py   ->  ../sample_data/ecommerce_orders.csv
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(42)

CITIES = {"Mumbai": 0.24, "Delhi": 0.2, "Bengaluru": 0.18, "Hyderabad": 0.12, "Pune": 0.1, "Chennai": 0.09, "Kolkata": 0.07}
CATALOG = {
    "Electronics": [("Smartphone", 18000), ("Headphones", 2500), ("Smartwatch", 6000), ("Laptop", 55000)],
    "Fashion": [("T-Shirt", 600), ("Jeans", 1800), ("Sneakers", 3500), ("Jacket", 4200)],
    "Home & Kitchen": [("Mixer Grinder", 3200), ("Cookware Set", 2800), ("Bedsheet", 1100)],
    "Books": [("Novel", 350), ("Textbook", 900), ("Comics", 250)],
    "Beauty": [("Face Cream", 450), ("Perfume", 1600), ("Shampoo", 300)],
}
CAT_WEIGHTS = {"Electronics": 0.22, "Fashion": 0.3, "Home & Kitchen": 0.18, "Books": 0.15, "Beauty": 0.15}
RETURN_RATE = {"Electronics": 0.08, "Fashion": 0.18, "Home & Kitchen": 0.06, "Books": 0.02, "Beauty": 0.05}
PAYMENTS = {"UPI": 0.45, "Credit Card": 0.22, "Debit Card": 0.13, "Cash on Delivery": 0.15, "Net Banking": 0.05}
CHANNELS = {"App": 0.55, "Website": 0.45}


def pick(weights: dict):
    return random.choices(list(weights), weights=list(weights.values()))[0]


def season_factor(d: date) -> float:
    # Festive spike in Oct-Nov, slump in Jul.
    return {10: 1.6, 11: 1.8, 12: 1.2, 7: 0.7}.get(d.month, 1.0)


def main(n_customers: int = 600):
    start, end = date(2024, 1, 1), date(2025, 6, 30)
    rows, order_id = [], 100000
    customers = [f"C{1000 + i}" for i in range(n_customers)]
    d = start
    while d <= end:
        orders_today = int(random.gauss(5, 1.5) * season_factor(d) * (1 + (d - start).days / 1500))
        for _ in range(max(orders_today, 0)):
            order_id += 1
            cat = pick(CAT_WEIGHTS)
            product, base = random.choice(CATALOG[cat])
            price = round(base * random.uniform(0.85, 1.15), 2)
            qty = random.choices([1, 2, 3, 4, 5], weights=[60, 22, 10, 5, 3])[0]
            discount = random.choice([0, 0, 0, 5, 10, 15, 20, 30]) if d.month not in (10, 11) else random.choice([10, 20, 30, 40])
            revenue = round(price * qty * (1 - discount / 100), 2)
            if random.random() < 0.004:  # a few bulk/corporate orders = outliers
                qty *= 20
                revenue = round(revenue * 20, 2)
            returned = random.random() < RETURN_RATE[cat]
            rating = "" if random.random() < 0.12 else max(1, min(5, round(random.gauss(2.6 if returned else 4.2, 0.8))))
            rows.append({
                "Order ID": order_id,
                "Order Date": d.isoformat(),
                "Customer ID": random.choice(customers),
                "City": pick(CITIES),
                "Category": cat,
                "Product": product,
                "Unit Price": price,
                "Quantity": qty,
                "Discount %": discount,
                "Revenue": revenue,
                "Payment Method": pick(PAYMENTS),
                "Channel": pick(CHANNELS),
                "Delivery Days": max(1, int(random.gauss(4, 1.5))),
                "Returned": "Yes" if returned else "No",
                "Rating": rating,
            })
        d += timedelta(days=1)

    out = Path(__file__).resolve().parents[2] / "sample_data" / "ecommerce_orders.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows):,} rows to {out}")


if __name__ == "__main__":
    main()
