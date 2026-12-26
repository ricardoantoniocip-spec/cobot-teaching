"""Cost of the Kimmy arm v7.8 from v7.8-bom.csv, with the cost-down levers in v7.8-levers.csv.

Run: python bom_cost.py            (one-off prices, incl. VAT)
     python bom_cost.py L2 L3 L4    (apply levers by id; L1 = show ex VAT)
"""
import csv
import sys
from collections import OrderedDict
from pathlib import Path

HERE = Path(__file__).parent
VAT = 1.21
TARGET_INCL_VAT = 1650.0  # EUR 5,000 price / 1.21 / 3 x 1.21 (3x rule on ex-VAT price)


def load(name):
    with open(HERE / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def total(bom, levers, chosen):
    lines = []
    for row in bom:
        unit = float(row["unit_eur"])
        qty = float(row["qty"])
        for lv in levers:
            if lv["id"] in chosen and lv["new_unit_eur"] != "" and lv["item_match"] in row["item"]:
                unit = float(lv["new_unit_eur"])
        lines.append((row["group"], row["item"], qty * unit, row["status"]))
    flat = sum(float(lv["flat_saving_eur"]) for lv in levers if lv["id"] in chosen and lv["flat_saving_eur"])
    return lines, flat


def main(chosen):
    bom, levers = load("v7.8-bom.csv"), load("v7.8-levers.csv")
    lines, flat = total(bom, levers, chosen)
    groups = OrderedDict()
    for g, _, eur, _ in lines:
        groups[g] = groups.get(g, 0.0) + eur
    gross = sum(groups.values()) - flat
    est = sum(eur for _, _, eur, s in lines if s == "est")
    div = VAT if "L1" in chosen else 1.0
    label = "ex VAT" if div != 1.0 else "incl. VAT"
    print(f"Levers: {' '.join(chosen) or 'none'}  (EUR, {label})")
    for g, eur in groups.items():
        print(f"  {g:<22}{eur / div:8.0f}")
    if flat:
        print(f"  {'Flat savings':<22}{-flat / div:8.0f}")
    jetson = sum(eur for _, item, eur, _ in lines if "Jetson" in item)
    print(f"  {'TOTAL':<22}{gross / div:8.0f}   without Jetson {(gross - jetson) / div:.0f}")
    print(f"  Target {TARGET_INCL_VAT / div:.0f}; estimated lines {est / div:.0f} of the total")


if __name__ == "__main__":
    main(sys.argv[1:])
