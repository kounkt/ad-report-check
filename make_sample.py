"""仮のデータを作る（毎回同じ物ができる）。会社・商品・数字は、どれも実在しません。"""
import csv
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent / "sample"
A, B, C = "美容液・動画A", "美容液・静止画B", "日用品・再訪C"
DAYS = [date(2026, 12, 14) + timedelta(n) for n in range(14)]
ORDERS = {A: [1, 0, 1, 2, 1, 1, 0, 1, 1, 0, 2, 1, 1, 0],
          B: [4, 3, 5, 4, 4, 3, 5, 4, 5, 4, 3, 5, 4, 4],
          C: [1, 2, 1, 1, 2, 1, 1, 2, 1, 1, 1, 0, 0, 0]}
VIEWS = [118, 124, 109, 131, 127, 120, 115, 122, 129, 117, 126, 121, 113, 119]

ads, orders, number = [], [], 1001
for i, d in enumerate(DAYS):
    for name in (A, B, C):
        for _ in range(ORDERS[name][i]):
            orders.append([d.isoformat(), name, f"N{number}"])
            number += 1
    if d == date(2026, 12, 19):
        continue  # この日は広告の数字が取れていない
    double = 2 if d >= date(2026, 12, 21) else 1  # この日から二重に数えている
    wave = (i * 37) % 11
    rows = [[d.isoformat(), A, 6000 + wave * 40, 5200 + wave * 60, 150 + wave, VIEWS[i], "LPの表示"],
            [d.isoformat(), B, 8000 + wave * 50, 7400 + wave * 70, 190 + wave, ORDERS[B][i] * double, "購入"],
            [d.isoformat(), C, 2000 + wave * 20, 1500 + wave * 20, 60 + wave, ORDERS[C][i], "購入"]]
    ads += rows
    if d == date(2026, 12, 22):
        ads.append(list(rows[0]))  # 同じ行が2回入っている

for name, head, rows in [
    ("ads.csv", ["日付", "キャンペーン", "費用", "表示", "クリック", "結果", "結果の種類"], ads),
    ("orders.csv", ["日付", "キャンペーン", "注文番号"], orders),
    ("stops.csv", ["日付", "キャンペーン", "再開日", "理由"], [["2026-12-24", C, "", "1件の費用が上限を超えたため"]]),
]:
    with open(OUT / name, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows([head, *rows])
