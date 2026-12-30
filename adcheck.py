"""広告の自動化が「動いているのに効いていない」所を見つける。

使い方: python adcheck.py --ads ads.csv --orders orders.csv --stops stops.csv --today 2026-12-28 --out report.html
直す所が在れば終了コード1を返すので、毎朝の定期実行で気づけます。標準ライブラリだけで動きます。
"""
from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

BUY = "購入"
RATIO, MIN_ORDERS, WINDOW = 1.5, 10, 7  # 直近7日で実際の注文が10件以上あり、1.5倍以上なら疑う


@dataclass
class Finding:
    title: str
    what: str      # 何が起きているか
    effect: str    # 放っておくと困る事
    todo: str      # 次に見る所
    rank: int = 5  # 小さいほど先に出す


@dataclass
class Result:
    findings: list[Finding] = field(default_factory=list)
    passed: list[str] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)  # 数が足りないなど、判定していない物
    ads: dict = field(default_factory=dict)       # {(日付, 名前): 行}
    orders: Counter = field(default_factory=Counter)
    names: list[str] = field(default_factory=list)
    days: list[date] = field(default_factory=list)


def day(text):
    """2026-12-01 と 2026/12/1 の両方を読む。"""
    y, m, d = re.fullmatch(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", text.strip()).groups()
    return date(int(y), int(m), int(d))


def read(path, need):
    raw, name = Path(path).read_bytes(), Path(path).name
    for code in ("utf-8-sig", "cp932"):  # cp932 は、日本語の Excel で保存した CSV
        try:
            text = raw.decode(code)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError(f"{name} の文字コードを読めません。UTF-8 か Shift_JIS で保存してください")
    reader = csv.DictReader(io.StringIO(text, newline=""))
    lack = [c for c in need if c not in (reader.fieldnames or [])]
    if lack:
        raise ValueError(f"{name} に列がありません: {'、'.join(lack)}")
    rows = list(reader)
    for n, row in enumerate(rows, 2):
        try:
            row["日付"] = day(row["日付"])
            row["再開日"] = day(row["再開日"]) if (row.get("再開日") or "").strip() else None
            for c in ("費用", "表示", "クリック", "結果"):
                if c in need:
                    row[c] = int(row[c].replace(",", ""))
                    if row[c] < 0:
                        raise ValueError
        except (ValueError, AttributeError):
            raise ValueError(f"{name} の{n}行目を読めません。日付と数字を確かめてください") from None
    return rows


def md(d):
    return f"{d.month}/{d.day}"


def yen(v):
    return f"{v:,.0f}円"


def check(ads, orders, stops, today):
    r = Result()
    if not ads:
        r.findings.append(Finding("広告の数字が1行もありません", "取り込んだ表が空です。", "費用0円と見分けがつきません。",
                                  "取得の処理と、アカウントの権限を確かめます。"))
        return r
    add, ok = r.findings.append, r.passed.append

    # 1. 同じ日・同じ広告の重なり
    group = defaultdict(list)
    for row in ads:
        group[row["日付"], row["キャンペーン"]].append(row)
    same, clash = [], []
    for key, rows in group.items():
        if all(x == rows[0] for x in rows):
            r.ads[key] = rows[0]
            if len(rows) > 1:
                same.append(key)
        else:
            clash.append(key)  # どちらが正しいか決められないので、集計に入れない
    if same:
        add(Finding("同じ行が2回入っています", "、".join(f"{md(d)}の「{n}」" for d, n in same) + "が重なっています。",
                    "費用と結果を多く数えます。", "この表では1行だけ使いました。取り込みの処理を確かめます。"))
    if clash:
        add(Finding("同じ日の数字が食い違っています", "、".join(f"{md(d)}の「{n}」" for d, n in clash) + "に、違う数字が2つあります。",
                    "どちらが正しいか決められません。", "この日は集計から外しました。管理画面の数字と照らします。"))
    if not same and not clash:
        ok("同じ行の重なり")

    r.names = list(dict.fromkeys(n for _, n in group))
    first, last = min(d for d, _ in group), max(d for d, _ in group)
    r.days = [first + timedelta(i) for i in range((last - first).days + 1)]
    for row in {(x["日付"], x["キャンペーン"], x["注文番号"]): x for x in orders}.values():
        r.orders[row["日付"], row["キャンペーン"]] += 1

    # 止めていた期間（止めた日は途中まで動き、再開日から動くので、どちらも含めない）
    def stopped(name, d):
        return any(s["キャンペーン"] == name and d > s["日付"] and not (s.get("再開日") and d >= s["再開日"]) for s in stops)

    # 2. 取れていない日（0円とは扱わない）
    have = {d for d, _ in group}
    lost = [d for d in r.days if d not in have]
    if lost:
        add(Finding(f"{'、'.join(map(md, lost))}の数字が取れていません", "この日の行がありません。",
                    "0円と扱うと、1件の費用が実際より安く見えます。", "0円にせず、集計から外しました。その日だけ取り直します。", 4))
    partly = False
    for name in r.names:
        mine = [d for d, n in group if n == name]
        gap = [d for d in r.days if min(mine) < d and d in have and d not in mine and not stopped(name, d)]
        if gap:
            partly = True
            add(Finding(f"「{name}」だけ、{len(gap)}日分の数字が取れていません", f"{'、'.join(map(md, gap))}の行がありません。",
                        "ほかの広告の数字は届いているので、気づきにくい欠けです。", "集計から外しました。この広告の取得の結果を確かめます。", 4))
    if not lost and not partly:
        ok("取れていない日")
    if last < today - timedelta(1):
        add(Finding(f"{md(last)}で更新が止まっています", f"きのう（{md(today - timedelta(1))}）の数字がまだありません。",
                    "古い数字で判断してしまいます。", "取得の定期実行と、鍵の期限を確かめます。", 0))
    else:
        ok("数字の更新")

    # 3. 「結果」が購入ではない
    wrong = sorted({(n, x["結果の種類"]) for (_, n), x in r.ads.items() if x["結果の種類"] != BUY})
    for name, kind in wrong:
        add(Finding(f"「{name}」の結果は、購入ではありません", f"「結果」の列に入っているのは「{kind}」の回数です。",
                    "1件の費用がとても安く見え、この広告に予算を寄せる判断につながります。", "この広告が何を成果に数えているか、設定を確かめます。", 3))
    if not wrong:
        ok("「結果」の中身")

    # 4. 広告の購入数が、実際の注文よりずっと多い
    odd, few = False, []
    for name in r.names:
        days = [d for d in r.days[-WINDOW:] if (d, name) in r.ads and r.ads[d, name]["結果の種類"] == BUY]
        said, real = sum(r.ads[d, name]["結果"] for d in days), sum(r.orders[d, name] for d in days)
        sure = real >= MIN_ORDERS and said >= real * RATIO
        huge = real < MIN_ORDERS <= said and said >= real * 3  # 注文が少なくても、差がとても大きい時は出す
        if sure or huge:
            odd = True
            title = f"「{name}」の購入が、実際の注文の{said / real:.1f}倍です" if real else f"「{name}」の購入は{said}件、実際の注文は0件です"
            add(Finding(title, f"{md(days[0])}〜{md(days[-1])}で、広告の画面の購入は{said}件、注文の記録は{real}件です。",
                        "実際より効いているように見えます。",
                        "まず計測の期間（クリック後・表示後）と日付の数え方をそろえます。それでも多ければ、ピクセルとCAPIのイベントIDを照らします。", 2))
        elif days and real < MIN_ORDERS:
            few.append(name)
    if few:
        r.unknown.append(f"購入の数の食い違い（{'、'.join(f'「{n}」' for n in few)}は、直近{WINDOW}日の注文が{MIN_ORDERS}件未満）")
    elif not odd:
        ok("購入の数の食い違い")

    # 5. 止めたはずの広告に費用が出ている
    leak, absent = False, []
    for name in dict.fromkeys(s["キャンペーン"] for s in stops):
        if name not in r.names:
            absent.append(name)
            continue
        after = [(d, x["費用"]) for (d, n), x in r.ads.items() if n == name and stopped(name, d) and x["費用"] > 0]
        if after:
            leak = True
            when = max(s["日付"] for s in stops if s["キャンペーン"] == name and s["日付"] < min(d for d, _ in after))
            add(Finding(f"止めたはずの「{name}」が動いています",
                        f"{md(when)}に停止の記録がありますが、その後{len(after)}日で{yen(sum(v for _, v in after))}出ています。",
                        "費用が出続けます。", "停止の命令の返事と、管理画面の今の状態を確かめます。", 1))
    if absent:
        r.unknown.append(f"停止の効き（{'、'.join(f'「{n}」' for n in absent)}は、広告の数字の表に同じ名前がない）")
    elif not leak:
        ok("停止の効き")
    r.findings.sort(key=lambda f: f.rank)  # 費用に響く物を先に出す
    return r


def table(r):
    """広告の数字が在る日だけで、費用と実際の注文を比べる。"""
    out = []
    for name in r.names:
        rows = [(d, x) for (d, n), x in r.ads.items() if n == name]
        cost, said = sum(x["費用"] for _, x in rows), sum(x["結果"] for _, x in rows)
        real = sum(r.orders[d, name] for d, _ in rows)
        out.append({"名前": name, "費用": cost, "結果": said, "注文": real,
                    "見かけ": cost / said if said else None, "実際": cost / real if real else None})
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description="広告の自動化が効いているかを点検する")
    for a in ("ads", "orders", "stops"):
        p.add_argument("--" + a, required=True)
    p.add_argument("--today", type=date.fromisoformat, default=date.today())
    p.add_argument("--out", default="report.html")
    p.add_argument("--demo", action="store_true", help="仮のデータである事を頁に書く")
    a = p.parse_args(argv)
    try:
        r = check(read(a.ads, ["日付", "キャンペーン", "費用", "表示", "クリック", "結果", "結果の種類"]),
                  read(a.orders, ["日付", "キャンペーン", "注文番号"]), read(a.stops, ["日付", "キャンペーン"]), a.today)
    except (OSError, ValueError) as e:
        print(f"点検できませんでした: {e}", file=sys.stderr)
        return 2
    from report import html
    Path(a.out).write_text(html(r, table(r), a.today, a.demo), encoding="utf-8")
    print(f"直す所 {len(r.findings)}件・問題なし {len(r.passed)}件・判定していない {len(r.unknown)}件 → {a.out}")
    for f in r.findings:
        print("・" + f.title)
    return 1 if r.findings else 0


if __name__ == "__main__":
    sys.exit(main())
