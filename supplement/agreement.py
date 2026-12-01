#!/usr/bin/env python3
"""Cohen's kappa between the two scorers in scoring_sheet.xlsx (unweighted and linear)."""
import sys
from openpyxl import load_workbook

wb = load_workbook(sys.argv[1] if len(sys.argv) > 1 else "scoring_sheet.xlsx")
read = lambda n: [[wb[n].cell(r, c).value for c in range(3, 10)] for r in range(2, 8)]
A, B = read("Author scores"), read("Second scorer")
if any(v is None for row in B for v in row):
    sys.exit("The 'Second scorer' sheet is not complete yet.")

def kappa(x, y, linear=False):
    n, w = len(x), (lambda i, j: abs(i - j) / 3) if linear else (lambda i, j: float(i != j))
    obs = sum(w(i, j) for i, j in zip(x, y)) / n
    exp = sum(w(i, j) for i in x for j in y) / n ** 2
    return float("nan") if exp == 0 else 1 - obs / exp

stages = ["Prevent", "Detect", "Explain", "Respond", "Adapt", "Recover", "Learn"]
for k, s in enumerate(stages):
    x, y = [r[k] for r in A], [r[k] for r in B]
    print(f"{s:8s} kappa={kappa(x, y):.2f}  linear={kappa(x, y, True):.2f}")
x, y = sum(A, []), sum(B, [])
print(f"{'All':8s} kappa={kappa(x, y):.2f}  linear={kappa(x, y, True):.2f}")
