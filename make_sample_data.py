"""Creates car_sales_data.xlsx with realistic sample data for the Car Sales CRM.

The imagined dealership is in Lefkoşa, North Cyprus: prices are in pounds sterling (£) and most
customers live in and around Lefkoşa.

Run once:  python make_sample_data.py
Replace it later with the company's real data from the app's Data page.
"""
from datetime import date, timedelta
from pathlib import Path
import random

import pandas as pd

OUT = Path(__file__).parent / "car_sales_data.xlsx"
TODAY = date.today()
rng = random.Random(42)

CARS = [  # brand, model, year, segment, price (£), fuel, stock, description
    ("Fiat", "Egea", 2026, "Economy", 16_500, "Petrol", 4, "Best-selling family sedan, low running costs"),
    ("Renault", "Clio", 2026, "Economy", 17_900, "Petrol", 3, "Compact city car"),
    ("Toyota", "Corolla Hybrid", 2026, "Mid-size", 27_500, "Hybrid", 2, "Very low fuel consumption"),
    ("Volkswagen", "Passat", 2025, "Mid-size", 34_000, "Diesel", 1, "Spacious business sedan"),
    ("Hyundai", "Tucson", 2026, "SUV", 32_500, "Hybrid", 2, "Family SUV with hybrid engine"),
    ("Dacia", "Duster", 2026, "SUV", 19_900, "Petrol", 5, "Affordable SUV"),
    ("BMW", "320i", 2026, "Premium", 48_000, "Petrol", 1, "Sporty premium sedan"),
    ("Mercedes", "C200", 2026, "Premium", 54_000, "Petrol", 1, "Luxury sedan"),
    ("Togg", "T10X", 2026, "Electric", 36_000, "Electric", 3, "Electric SUV, 500 km range"),
]
OLD_MODELS = {
    "Economy": ["Toyota Vitz", "Honda Fit", "Nissan Note", "Fiat Egea", "Renault Clio", "Hyundai i20"],
    "Mid-size": ["Toyota Corolla", "Honda Civic", "Mazda 3", "VW Jetta", "VW Passat"],
    "SUV": ["Dacia Duster", "Nissan Qashqai", "Hyundai Tucson", "Toyota RAV4"],
    "Premium": ["BMW 316i", "BMW 320i", "Mercedes C180", "Audi A4", "BMW 520i"],
    "Electric": ["Togg T10X", "Tesla Model Y", "Nissan Leaf"],
}
NEW_PRICE = {"Economy": 17_000, "Mid-size": 26_000, "SUV": 29_000, "Premium": 52_000, "Electric": 36_000}

# Mix of Turkish Cypriot names and foreign residents (British, European, Russian, students...)
LOCAL_FIRST = ["Ahmet", "Mehmet", "Ayşe", "Fatma", "Mustafa", "Zeynep", "Emre", "Elif", "Hüseyin", "Burak", "Selin",
               "Murat", "Derviş", "Ece", "Hakan", "Gizem", "Ozan", "Merve", "Kerem", "Derya", "Serkan", "Esra"]
LOCAL_LAST = ["Yılmaz", "Kaya", "Demir", "Şahin", "Çelik", "Öztürk", "Arslan", "Doğan", "Koç", "Ersoy", "Menteş",
              "Hüdaoğlu", "Özkan", "Uluçay", "Gürsel", "Kutlu"]
FOREIGN = ["James Wilson", "Emma Thompson", "Oliver Bennett", "Sophie Clarke", "William Hughes", "Charlotte Evans",
           "Harry Walker", "Lucy Morgan", "Daniel Fischer", "Anna Schmidt", "Lukas Becker", "Dmitri Volkov",
           "Natalia Orlova", "Sergei Morozov", "Elena Popescu", "Marco Rossi", "Giulia Ferrari", "Reza Tehrani",
           "Leila Hosseini", "Chinedu Okafor", "Amara Nwosu", "Yusuf Al-Hassan", "Nadia Haddad", "Erik Johansson",
           "Ingrid Larsen", "Pierre Martin", "Camille Dubois", "Aleksandra Nowak"]
# Our showroom is in Lefkoşa, so most customers live there
TOWNS = {
    "Lefkoşa": (55, ["Gönyeli", "Hamitköy", "Ortaköy", "Küçük Kaymaklı", "Göçmenköy", "Yenikent", "Taşkınköy",
                     "Kızılbaş", "Dereboyu", "Metehan"]),
    "Girne": (18, ["Karaoğlanoğlu", "Alsancak", "Lapta", "Çatalköy", "Ozanköy", "Doğanköy"]),
    "Mağusa": (13, ["Sakarya", "Tuzla", "Karakol", "Çanakkale"]),
    "İskele": (8, ["Boğaz", "Long Beach", "Ötüken"]),
    "Güzelyurt": (6, ["Zümrütköy", "Yayla", "Mevlevi"]),
}
SOURCES = ["Instagram", "Google Ads", "Referral", "Car fair", "Walk-in", "Website"]
METHODS = ["Phone call", "Home visit", "Gift delivery", "Showroom invitation", "SMS", "Email"]
RESULTS = ["Reached - interested", "Reached - not interested", "Not reached", "Appointment booked", "Sale made"]


def price_in(segment: str, year: int) -> int:
    """Rough historic price in sterling (prices rose ~4%/year)."""
    return round(NEW_PRICE[segment] * 0.96 ** (TODAY.year - year), -2)


def address(town: str | None = None) -> str:
    town = town or rng.choices(list(TOWNS), weights=[w for w, _ in TOWNS.values()])[0]
    return f"{rng.choice(TOWNS[town][1])}, {town}"


def random_name() -> str:
    if rng.random() < 0.35:
        return rng.choice(FOREIGN)
    return f"{rng.choice(LOCAL_FIRST)} {rng.choice(LOCAL_LAST)}"


customers, sales, contacts = [], [], []


def add_customer(name, segment_path, dates, source=None, town=None):
    cid = len(customers) + 1
    phone = f"05{rng.choice(['33', '42', '48', '38'])} {rng.randint(100, 999)} {rng.randint(10, 99)} {rng.randint(10, 99)}"
    customers.append({"customer_id": cid, "name": name, "phone": phone, "address": address(town),
                      "lead_source": source or rng.choice(SOURCES)})
    for d, seg in zip(dates, segment_path):
        sales.append({"sale_id": len(sales) + 1, "customer_id": cid, "date": d, "car": rng.choice(OLD_MODELS[seg]),
                      "segment": seg, "price": price_in(seg, d.year)})
    return cid


# Hand-made examples from the brief
add_customer("Ahmet Yılmaz", ["Mid-size"] * 4,
             [date(2014, 5, 10), date(2017, 6, 2), date(2020, 4, 15), date(2023, 5, 20)], "Referral", "Lefkoşa")  # every 3 years
add_customer("Ayşe Demir", ["Economy"], [date(2016, 3, 12)], "Walk-in", "Lefkoşa")                                # 10 years ago
add_customer("James Wilson", ["Premium"] * 3, [date(2015, 2, 1), date(2018, 2, 10), date(2021, 3, 1)], "Car fair", "Girne")
add_customer("Zeynep Arslan", ["Electric"], [date(2025, 9, 10)], "Google Ads", "Lefkoşa")                         # just bought

# Random customers
used = {c["name"] for c in customers}
while len(customers) < 60:
    name = random_name()
    if name in used:
        continue
    used.add(name)
    n = rng.choices([1, 2, 3, 4], weights=[35, 30, 25, 10])[0]
    cycle = rng.uniform(2, 6)
    last = TODAY - timedelta(days=rng.randint(60, int(cycle * 365 * 1.4)))
    dates = sorted(last - timedelta(days=int(i * cycle * 365 + rng.randint(-90, 90))) for i in range(n))
    seg = rng.choice(list(NEW_PRICE))
    path = [seg if rng.random() > 0.2 else rng.choice(list(NEW_PRICE)) for _ in dates]
    add_customer(name, path, dates)

# Some past contacts (feedback)
for c in rng.sample(customers, 18):
    contacts.append({"date": TODAY - timedelta(days=rng.randint(40, 900)), "customer_id": c["customer_id"],
                     "method": rng.choice(METHODS), "result": rng.choice(RESULTS), "note": ""})
contacts.append({"date": date(2024, 6, 1), "customer_id": 3, "method": "Phone call",
                 "result": "Reached - not interested", "note": "Not planning to change the car yet."})

cars = pd.DataFrame(CARS, columns=["brand", "model", "year", "segment", "price", "fuel", "stock", "description"])
with pd.ExcelWriter(OUT, engine="openpyxl") as writer:
    pd.DataFrame(customers).to_excel(writer, sheet_name="Customers", index=False)
    pd.DataFrame(sales).to_excel(writer, sheet_name="Sales", index=False)
    cars.to_excel(writer, sheet_name="Cars", index=False)
    pd.DataFrame(contacts).to_excel(writer, sheet_name="Contacts", index=False)
towns = pd.Series([c["address"].split(", ")[-1] for c in customers]).value_counts()
print(f"Created {OUT.name}: {len(customers)} customers, {len(sales)} sales, {len(cars)} cars, {len(contacts)} contacts")
print("Customers per town:", towns.to_dict())
