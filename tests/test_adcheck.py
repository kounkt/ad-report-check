import csv
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from adcheck import check, main, read, table  # noqa: E402

S, T0 = ROOT / "sample", date(2026, 12, 1)


def ad(n, name="A", cost=1000, result=2, kind="購入"):
    return {"日付": T0 + timedelta(n), "キャンペーン": name, "費用": cost, "表示": 100, "クリック": 10, "結果": result, "結果の種類": kind}


def buy(n, count, name="A"):
    return [{"日付": T0 + timedelta(n), "キャンペーン": name, "注文番号": f"{name}{n}-{i}"} for i in range(count)]


def week(result=2, real=2, **k):
    return [ad(n, result=result, **k) for n in range(7)], [x for n in range(7) for x in buy(n, real)]


def titles(ads, orders=(), stops=(), today=T0 + timedelta(7)):
    return " ".join(f.title for f in check(ads, orders, stops, today).findings)


def test_clean_week_has_no_findings():
    r = check(*week(), [], T0 + timedelta(7))
    assert r.findings == [] and len(r.passed) == 6


def test_sample_finds_the_five_planted_problems(tmp_path, capsys):
    code = main(["--ads", str(S / "ads.csv"), "--orders", str(S / "orders.csv"), "--stops", str(S / "stops.csv"),
                 "--today", "2026-12-28", "--out", str(tmp_path / "r.html")])
    text = capsys.readouterr().out
    assert code == 1 and "直す所 5件・問題なし 1件・判定していない 1件" in text
    for word in ("2回入って", "12/19", "購入ではありません", "2.0倍", "止めたはず"):
        assert word in text
    assert "5件ありました" in (tmp_path / "r.html").read_text(encoding="utf-8")


def test_missing_day_is_not_zero_yen():
    ads, orders = week()
    ads = [a for a in ads if a["日付"] != T0 + timedelta(3)]
    r = check(ads, orders, [], T0 + timedelta(7))
    assert "取れていません" in r.findings[0].title
    row = table(r)[0]
    assert (row["費用"], row["注文"], row["実際"]) == (6000, 12, 500)  # 欠けた日の注文も除く


def test_same_row_counts_once_and_conflict_is_left_out():
    ads, orders = week()
    assert table(check(ads + [dict(ads[0])], orders, [], T0 + timedelta(7)))[0]["費用"] == 7000
    r = check(ads + [ad(0, cost=9999)], orders, [], T0 + timedelta(7))
    assert "食い違って" in r.findings[0].title and table(r)[0]["費用"] == 6000


def test_double_count_needs_enough_orders():
    assert "2.0倍" in titles(*week(result=4, real=2))
    r = check(*week(result=2, real=1), [], T0 + timedelta(7))  # 注文7件では決めつけず、問題なしとも言わない
    assert r.findings == [] and "10件未満" in r.unknown[0] and "購入の数の食い違い" not in r.passed
    assert "倍です" not in titles(*week(result=2, real=2))


def test_result_that_is_not_a_purchase():
    assert "購入ではありません" in titles(*week(result=100, real=2, kind="LPの表示"))


def test_stop_day_itself_is_allowed():
    ads, orders = week()
    stop = lambda n: [{"日付": T0 + timedelta(n), "キャンペーン": "A"}]
    assert "止めたはず" not in titles(ads, orders, stop(6))
    assert "止めたはず" in titles(ads, orders, stop(5))


def test_old_data_and_empty_data():
    assert "更新が止まって" in titles(*week(), today=T0 + timedelta(9))
    assert "1行もありません" in titles([])


def test_repeated_order_number_counts_once():
    ads, orders = week()
    assert table(check(ads, orders + orders, [], T0 + timedelta(7)))[0]["注文"] == 14


def test_no_orders_does_not_divide_by_zero():
    r = check([ad(n, result=0) for n in range(7)], [], [], T0 + timedelta(7))
    assert table(r)[0]["実際"] is None and table(r)[0]["見かけ"] is None


@pytest.mark.parametrize("line,word", [(["2026-12-01", "A", "abc"], "2行目"), (["12月1日", "A", "10"], "2行目"), (["2026-12-01", "A", "-5"], "2行目")])
def test_bad_value_names_the_line(tmp_path, line, word):
    p = tmp_path / "x.csv"
    with open(p, "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([["日付", "キャンペーン", "費用"], line])
    with pytest.raises(ValueError, match=word):
        read(p, ["日付", "キャンペーン", "費用"])


def test_missing_column_and_file_stop_with_code_2(tmp_path, capsys):
    p = tmp_path / "x.csv"
    p.write_text("日付,費用\n2026-12-01,1\n", encoding="utf-8")
    a = ["--orders", str(S / "orders.csv"), "--stops", str(S / "stops.csv"), "--out", str(tmp_path / "r.html")]
    assert main(["--ads", str(p), *a]) == 2 and "列がありません" in capsys.readouterr().err
    assert main(["--ads", str(tmp_path / "none.csv"), *a]) == 2
    assert not (tmp_path / "r.html").exists()


def test_names_are_escaped(tmp_path):
    from report import html
    ads, orders = [ad(n, name="<b>x", kind="LPの表示") for n in range(7)], []
    r = check(ads, orders, [], T0 + timedelta(7))
    assert "<b>x" not in html(r, table(r), T0)


def test_costly_findings_come_first():
    r = check(read(S / "ads.csv", ["費用", "表示", "クリック", "結果"]), read(S / "orders.csv", []), read(S / "stops.csv", []), date(2026, 12, 28))
    assert "止めたはず" in r.findings[0].title and "2回入って" in r.findings[-1].title


def test_demo_note_only_when_asked():
    from report import html
    r = check(*week(), [], T0 + timedelta(7))
    assert "仮の物" not in html(r, table(r), T0) and "仮の物" in html(r, table(r), T0, True)


def test_huge_gap_is_reported_even_with_few_orders():
    assert "実際の注文は0件" in titles(*week(result=3, real=0))
    ads, orders = week(result=6, real=0)
    assert "21.0倍" in titles(ads, orders + buy(0, 2))


def test_gap_in_one_ad_only():
    a, orders = week()
    b = [ad(n, name="B") for n in range(5)]
    orders += [x for n in range(5) for x in buy(n, 2, "B")]
    r = check(a + b, orders, [], T0 + timedelta(7))
    assert "「B」だけ、2日分" in r.findings[0].title and "取れていない日" not in r.passed
    assert "だけ、" not in titles(a + b, orders, [{"日付": T0 + timedelta(4), "キャンペーン": "B"}])  # 止めた後は欠けではない
    late = [ad(n, name="C") for n in range(3, 7)]
    assert "だけ、" not in titles(a + late, orders)  # 途中から始めた広告も欠けではない


def test_restart_and_second_stop():
    ads, orders = week()
    s = lambda a, b=None: {"日付": T0 + timedelta(a), "キャンペーン": "A", "再開日": b and T0 + timedelta(b)}
    assert "止めたはず" not in titles(ads, orders, [s(1, 2), s(6)])
    text = titles(ads, orders, [s(1, 4), s(5)])  # 止めていたのは 2・3日目と6日目
    assert text.count("止めたはず") == 1
    assert "その後3日で3,000円" in check(ads, orders, [s(1, 4), s(5)], T0 + timedelta(7)).findings[0].what


def test_stop_with_unknown_name_is_not_called_ok():
    r = check(*week(), [{"日付": T0, "キャンペーン": "名前違い"}], T0 + timedelta(7))
    assert "停止の効き" not in r.passed and "名前違い" in r.unknown[0]


def test_excel_dates_and_shift_jis(tmp_path):
    p = tmp_path / "x.csv"
    p.write_bytes("日付,キャンペーン,費用\r\n2026/12/1,美容液,\"1,200\"\r\n".encode("cp932"))
    row = read(p, ["日付", "キャンペーン", "費用"])[0]
    assert (row["日付"], row["費用"]) == (date(2026, 12, 1), 1200)
