"""点検の結果を、1枚のHTMLにする（外の部品は使わない）。"""
from html import escape as e

from adcheck import BUY, md, yen

CSS = """
:root{--bg:#f4f5f3;--card:#fff;--ink:#191919;--sub:#5c5f5e;--line:#dcdfdc;--s1:#257de0;--s2:#f47230;--bad:#b3261e;--good:#1b6e3c}
@media(prefers-color-scheme:dark){:root{--bg:#101211;--card:#191919;--ink:#efefef;--sub:#a5a8a6;--line:#343836;--s1:#338ced;--s2:#e76624;--bad:#ff8a80;--good:#7ccf98}}
*{box-sizing:border-box;margin:0}
body{background:var(--bg);color:var(--ink);font:16px/1.75 "Hiragino Sans","Hiragino Kaku Gothic ProN","Noto Sans JP","Yu Gothic",sans-serif;-webkit-text-size-adjust:100%}
main{max-width:860px;margin:0 auto;padding:28px 16px 48px}
.demo{color:var(--sub);font-size:14px}
h1{font-size:clamp(23px,5.6vw,34px);line-height:1.4;margin:6px 0 10px;text-wrap:balance}
h1 span{display:inline-block}
.lead{max-width:44em;margin-bottom:12px}
h2{font-size:20px;line-height:1.45;margin:40px 0 12px}
ol{list-style:none;padding:0;border-top:1px solid var(--line)}
li.f{border-bottom:1px solid var(--line);padding:16px 0;display:grid;grid-template-columns:34px 1fr;gap:4px 8px}
.no{color:var(--bad);font-weight:700;font-size:20px;line-height:1.5}
h3{font-size:17px;line-height:1.55}
li.f p{font-size:15px}
li.f .todo{margin-top:6px;font-weight:600}
.ok{color:var(--good);font-weight:600;margin-top:14px;font-size:15px}
.hold{font-size:15px;color:var(--sub);margin-top:6px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:15px}
th,td{padding:10px 8px;border-bottom:1px solid var(--line);text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
th:first-child,td:first-child{text-align:left}
th{font-size:13px;color:var(--sub);font-weight:600;white-space:normal;vertical-align:bottom}
td.real{font-weight:700}
@media(max-width:640px){
.card svg text{font-size:26px}
table.cost,table.cost tbody,table.cost tr,table.cost td{display:block;width:100%}
table.cost tr:first-child{display:none}
table.cost tr{padding:12px 0;border-bottom:1px solid var(--line)}table.cost tr:last-child{border:0}
table.cost td{display:flex;justify-content:space-between;gap:12px;border:0;padding:3px 0;white-space:normal}
table.cost td:first-child{font-weight:700;font-size:16px}
table.cost td+td:before{content:attr(data-l);color:var(--sub);text-align:left}}
.note{font-size:14px;color:var(--sub);margin-top:10px}
.key{display:flex;gap:18px;flex-wrap:wrap;font-size:14px;color:var(--sub);margin-bottom:6px}
.key i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
svg{display:block;width:100%;height:auto}
svg text{fill:var(--sub);font-size:12px}
.hit{fill:transparent;outline:0}.hit:hover,.hit:focus{fill:var(--ink);fill-opacity:.07}
#tip{min-height:26px;font-size:14px;margin-top:6px}
details{margin-top:8px;font-size:15px}summary{cursor:pointer;min-height:44px;display:flex;align-items:center;color:var(--ink);text-decoration:underline;text-underline-offset:4px}
"""


def bar(x, y, w, h, color):
    k = min(4, h)
    return (f'<path fill="var({color})" d="M{x:.1f},{y + h:.1f}v{-(h - k):.1f}q0,{-k} {k},{-k}h{w - 2 * k:.1f}q{k},0 {k},{k}v{h - k:.1f}z"/>' if h > 0 else "")


def chart(r, name):
    data = [(d, r.ads[d, name]["結果"] if (d, name) in r.ads else None, r.orders[d, name]) for d in r.days]
    top = max([a or 0 for _, a, _ in data] + [b for _, _, b in data] + [1])
    step = max(1, -(-top // 4))
    top = step * -(-top // step)
    W, H, L, B, T = 640, 300, 40, 40, 20
    slot, w, sy = (W - L) / len(data), min(16, (W - L) / len(data) / 2 - 4), (H - B - T) / top
    s = "".join(f'<line x1="{L}" x2="{W}" y1="{H - B - v * sy:.1f}" y2="{H - B - v * sy:.1f}" stroke="var(--line)"/><text x="{L - 6}" y="{H - B - v * sy + 4:.1f}" text-anchor="end">{v}</text>' for v in range(0, top + 1, step))
    for i, (d, a, b) in enumerate(data):
        x = L + slot * i + slot / 2
        s += (bar(x - w - 1, H - B - a * sy, w, a * sy, "--s1") if a is not None else f'<text x="{x - w / 2 - 1:.1f}" y="{H - B - 6}" text-anchor="middle">?</text>')
        s += bar(x + 1, H - B - b * sy, w, b * sy, "--s2")
        if i % 3 == 0:
            s += f'<text x="{x:.1f}" y="{H - 10}" text-anchor="middle">{md(d)}</text>'
        tip = f"{md(d)}：広告の画面の購入 {'取れていない' if a is None else str(a) + '件'}・実際の注文 {b}件"
        s += f'<rect class="hit" tabindex="0" x="{L + slot * i:.1f}" y="0" width="{slot:.1f}" height="{H - B}" data-t="{tip}" aria-label="{tip}"/>'
    rows = "".join(f"<tr><td>{md(d)}</td><td>{'取れていない' if a is None else a}</td><td>{b}</td></tr>" for d, a, b in data)
    return f"""<div class="card"><div class="key"><span><i style="background:var(--s1)"></i>広告の画面に出る購入</span><span><i style="background:var(--s2)"></i>実際の注文</span></div>
<svg viewBox="0 0 {W} {H}" role="group" aria-label="「{e(name)}」の1日ごとの購入の数">{s}</svg><p id="tip" aria-live="polite">棒を押すと、その日の数字が出ます。</p>
<details><summary>この図の数字を表で見る</summary><table><tr><th>日付</th><th>広告の画面の購入</th><th>実際の注文</th></tr>{rows}</table></details></div>"""


def html(r, rows, today, demo=False):
    n = len(r.findings)
    head = f"<span>動いているのに</span><span>効いていない所が、</span><span>{n}件ありました</span>" if n else "<span>直す所は</span><span>ありませんでした</span>"
    items = "".join(f'<li class="f"><span class="no">{i}</span><div><h3>{e(f.title)}</h3><p>{e(f.what)}{e(f.effect)}</p><p class="todo">次に見る所：{e(f.todo)}</p></div></li>' for i, f in enumerate(r.findings, 1))
    cost = lambda v: "―" if v is None else yen(v)
    body = "".join(f'<tr><td>{e(x["名前"])}</td><td data-l="費用">{yen(x["費用"])}</td><td data-l="画面の「結果」">{x["結果"]:,}</td><td data-l="画面での1件の費用">{cost(x["見かけ"])}</td><td data-l="実際の注文">{x["注文"]}</td><td class="real" data-l="実際の1件の費用">{cost(x["実際"])}</td></tr>' for x in rows)
    seen, real = [x for x in rows if x["見かけ"]], [x for x in rows if x["実際"]]
    say = ""
    if seen and real:
        a, b = min(seen, key=lambda x: x["見かけ"]), max(real, key=lambda x: x["実際"])
        if a is b and len(rows) > 1:
            say = f'<p class="lead">広告の画面でいちばん安く見える「{e(a["名前"])}」は、実際の注文で割ると、いちばん高い広告でした。</p>'
    gap = {x["名前"]: x["結果"] - x["注文"] for x in rows if all(v["結果の種類"] == BUY for (_, m), v in r.ads.items() if m == x["名前"])}
    pick = max(gap, key=gap.get) if gap else None
    fig = f"<h2>「{e(pick)}」の購入の数を、1日ごとに比べる</h2>{chart(r, pick)}" if pick and gap[pick] > 0 else ""
    span = f"{md(r.days[0])}〜{md(r.days[-1])}" if r.days else ""
    tab = f"""<h2>1件の費用は、どちらの数で割るかで変わります</h2>{say}
<div class="card scroll" tabindex="0" role="region" aria-label="広告ごとの費用"><table class="cost"><tr><th>広告</th><th>費用</th><th>画面の「結果」</th><th>画面での1件の費用</th><th>実際の注文</th><th>実際の1件の費用</th></tr>{body}</table></div>
<p class="note">数字が取れていない日は、費用も注文も除いて比べています。</p>""" if rows else ""
    ok = f'<p class="ok">✓ 問題なし：{e("、".join(r.passed))}</p>' if r.passed else ""
    ok += "".join(f'<p class="hold">まだ判定していない物：{e(u)}</p>' for u in r.unknown)
    return f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>広告の自動化の点検</title><style>{CSS}</style></head><body><main>
<p class="demo">{span}の数字を、{md(today)}に点検しました。{"会社・商品・数字は、すべて仮の物です。" if demo else ""}</p>
<h1>{head}</h1><p class="lead">広告の数字、注文の記録、停止の記録の3つを照らし合わせて、食い違う所だけを出しています。</p>
<h2>直す所</h2><ol>{items}</ol>{ok}{tab}{fig}</main>
<script>document.querySelectorAll('.hit').forEach(h=>['mouseenter','focus','click'].forEach(v=>h.addEventListener(v,()=>{{document.getElementById('tip').textContent=h.dataset.t}})))</script></body></html>
"""
