# -*- coding: utf-8 -*-
"""介護サービス（指定事業所）の同梱データを、厚労省の公表データから作り直す。

  python -I tools/update_kaigo.py --check   … 新しい時点が出ているかだけ見る
  python -I tools/update_kaigo.py           … 作り直す（kaigo/*.json を上書き）
  python -I tools/update_kaigo.py --force   … 同じ時点でも作り直す

出典：厚生労働省「介護サービス情報公表システム」オープンデータ
      https://www.mhlw.go.jp/stf/kaigo-kouhyou_opendata.html
年2回（6月末時点・12月末時点）更新。7月ごろと1月ごろに新しい一式が載る。
"""
import io, os, re, csv, sys, json, datetime, subprocess, collections

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(10 ** 7)

TOP = "https://www.mhlw.go.jp/stf/kaigo-kouhyou_opendata.html"
HOST = "https://www.mhlw.go.jp"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "kaigo")
HOWTO = os.path.join(ROOT, "tsukaikata", "index.html")

# 居宅で使う種別だけ。施設入所・居住系と居宅介護支援は入れない。
KINDS = [
    ("110", "訪問介護"), ("120", "訪問入浴介護"), ("130", "訪問看護"),
    ("140", "訪問リハビリテーション"), ("150", "通所介護"), ("155", "療養通所介護"),
    ("160", "通所リハビリテーション"), ("170", "福祉用具貸与"), ("410", "特定福祉用具販売"),
    ("210", "短期入所生活介護"), ("220", "短期入所療養介護（老健）"),
    ("230", "短期入所療養介護（病院等）"), ("551", "短期入所療養介護（介護医療院）"),
    ("710", "夜間対応型訪問介護"), ("720", "認知症対応型通所介護"),
    ("730", "小規模多機能型居宅介護"), ("760", "定期巡回・随時対応型訪問介護看護"),
    ("770", "看護小規模多機能型居宅介護"), ("780", "地域密着型通所介護"),
]
# 定員の欄に意味があるのはこの種別だけ（訪問系にも値が入っているので出さない）
CAP_OK = {"150", "155", "160", "780", "720", "210", "220", "551", "730", "770"}

# 同梱する地域。None なら全国（都道府県ごとにまとまる）。
# 絞るときは下のように書く。都道府県まるごとなら pick を None に、
# 一部の市区町村だけなら市区町村名を見る関数を書く。label は画面の見出しになる。
#   TARGETS = [
#       {"pref": "東京都", "label": "東京都", "pick": None},
#       {"pref": "大阪府", "label": "大阪市", "pick": lambda city: city.startswith("大阪市")},
#   ]
TARGETS = None
SCOPE = "全国" if TARGETS is None else "＋".join(t["label"] for t in TARGETS)
PREFS = None if TARGETS is None else set(t["pref"] for t in TARGETS)


def area_of(pref, city):
    """その事業所をどのまとまりに入れるか。対象外なら None。"""
    if TARGETS is None:
        return pref
    for t in TARGETS:
        if t["pref"] != pref:
            continue
        if t["pick"] is None or t["pick"](city):
            return t["label"]
    return None



def curl(url, dest):
    r = subprocess.run(["curl", "-sS", "-A", "Mozilla/5.0", "-o", dest, url])
    return r.returncode == 0 and os.path.exists(dest) and os.path.getsize(dest) > 0


def newest_links():
    """掲載ページから、種別ごとに一番新しい CSV の URL を拾う。"""
    tmp = os.path.join(OUT, "_top.html")
    if not curl(TOP, tmp):
        raise SystemExit("掲載ページを取れませんでした。")
    html = io.open(tmp, encoding="utf-8", errors="replace").read()
    os.remove(tmp)
    best = {}
    for m in re.finditer(r'href="(/content/\d+/jigyosho_(\d{3})_all_(\d{14})\.csv)"', html):
        path, code, ts = m.group(1), m.group(2), m.group(3)
        if best.get(code, ("", ""))[1] < ts:
            best[code] = (HOST + path, ts)
    return best


def asof_label(ts):
    """ファイル名の日時から「○年○月末時点」を決める。7月ごろ=6月末、1月ごろ=12月末。"""
    y, mo = int(ts[:4]), int(ts[4:6])
    if mo >= 6:
        return "%d年6月末時点" % y
    return "%d年12月末時点" % (y - 1)


def current():
    p = os.path.join(OUT, "index.json")
    if not os.path.exists(p):
        return {}
    return json.load(io.open(p, encoding="utf-8"))


def main():
    check = "--check" in sys.argv
    links = newest_links()
    missing = [c for c, _ in KINDS if c not in links]
    newest_ts = max(links[c][1] for c, _ in KINDS if c in links)
    asof = asof_label(newest_ts)
    have = current()
    same = (have.get("asof") == asof and have.get("ts") == newest_ts
            and have.get("scope") == SCOPE and "--force" not in sys.argv)
    print("掲載の最新 :", newest_ts, "→", asof)
    print("いま同梱中 :", have.get("ts", "（なし）"), "→", have.get("asof", "（なし）"))
    print("同梱する地域:", SCOPE, "（いまは", have.get("scope", "（なし）"), "）")
    if missing:
        print("見つからない種別 :", ",".join(missing))
    if same:
        print("RESULT=NOCHANGE  入れ替えるものはありません。")
        return 0
    if check:
        print("RESULT=NEW  新しい一式が出ています。--check を外して走らせてください。")
        return 0

    out = collections.defaultdict(list)
    nm, grp = {}, {}
    tmp = os.path.join(OUT, "_tmp.csv")
    for code, label in KINDS:
        if code not in links:
            continue
        if not curl(links[code][0], tmp):
            print("落とせませんでした", code, label)
            continue
        n = 0
        with io.open(tmp, encoding="utf-8-sig", errors="replace", newline="") as f:
            rd = csv.reader(f)
            next(rd, None)
            for row in rd:
                if len(row) < 20:
                    continue
                if PREFS is not None and row[2] not in PREFS:
                    continue
                city = row[3].strip()
                area = area_of(row[2], city)
                if area is None:
                    continue
                jis = (row[0] or "").strip()[:5]
                if not jis.isdigit():
                    continue
                nm[jis] = city
                grp[jis] = area
                addr = (row[7] or "").strip()
                bld = (row[8] or "").strip()
                if bld and not addr.endswith(bld):
                    addr += " " + bld
                rec = {"name": row[4].strip(), "svc": label, "code": code,
                       "city": row[3].strip(), "addr": addr,
                       "tel": row[11].strip(), "no": row[15].strip()}
                if row[16].strip():
                    rec["days"] = row[16].strip()
                c = row[18].strip()
                if c and c != "0" and code in CAP_OK:
                    rec["cap"] = c
                if row[19].strip().startswith("http"):
                    rec["url"] = row[19].strip()
                out[jis].append(rec)
                n += 1
        os.remove(tmp)
        print("  ", code, label, n, flush=True)

    if not out:
        print("RESULT=FAIL  1件も取れませんでした。何も書き替えていません。")
        return 1

    today = datetime.date.today().isoformat()
    for f in os.listdir(OUT):
        if re.match(r"^\d{5}\.json$", f):
            os.remove(os.path.join(OUT, f))
    byarea = collections.OrderedDict()
    if TARGETS is not None:
        for t in TARGETS:
            byarea[t["label"]] = []
    total, ncity = 0, 0
    for jis in sorted(out):
        v = out[jis]
        v.sort(key=lambda r: (r["code"], r["name"]))
        json.dump({"city": nm[jis], "jis": jis, "area": grp[jis], "got": today,
                   "asof": asof, "src": TOP, "res": v},
                  io.open(os.path.join(OUT, jis + ".json"), "w", encoding="utf-8"),
                  ensure_ascii=False, separators=(",", ":"))
        byarea.setdefault(grp[jis], []).append({"k": jis, "nm": nm[jis], "n": len(v)})
        total += len(v)
        ncity += 1
    areas = [{"nm": k, "cities": v} for k, v in byarea.items() if v]
    if TARGETS is None:  # 全国は都道府県コード順
        areas.sort(key=lambda a: min(c["k"] for c in a["cities"]))
    # 索引は二段。index.json はまとまりの一覧だけ（軽い）、
    # 市区町村の一覧は選ばれたまとまりのぶんだけ pref-<キー>.json から読む。
    for f in os.listdir(OUT):
        if f.startswith("pref-") and f.endswith(".json"):
            os.remove(os.path.join(OUT, f))
    heads = []
    for i, a in enumerate(areas):
        n = sum(c["n"] for c in a["cities"])
        print("  ", a["nm"], len(a["cities"]), "市区町村", n, "件")
        key = min(c["k"] for c in a["cities"])[:2] if TARGETS is None else str(i)
        json.dump({"nm": a["nm"], "cities": a["cities"]},
                  io.open(os.path.join(OUT, "pref-" + key + ".json"), "w", encoding="utf-8"),
                  ensure_ascii=False, separators=(",", ":"))
        heads.append({"k": key, "nm": a["nm"], "c": len(a["cities"]), "n": n})
    idx = {"areas": heads, "scope": SCOPE, "got": today, "asof": asof, "ts": newest_ts, "src": TOP,
           "note": "厚生労働省『介護サービス情報公表システム』のオープンデータから、居宅で使うサービス19種別を抜き出したもの。年2回（6月末・12月末時点）更新。",
           "svc": [[c, l] for c, l in KINDS]}
    json.dump(idx, io.open(os.path.join(OUT, "index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    # 使い方のページに書いてある時点も合わせる
    if os.path.exists(HOWTO):
        h = io.open(HOWTO, encoding="utf-8").read()
        h2 = re.sub(r"\d{4}年(6|12)月末時点", asof, h)
        if h2 != h:
            io.open(HOWTO, "w", encoding="utf-8", newline="\n").write(h2)
            print("使い方のページの時点も直しました。")

    print("RESULT=UPDATED  %s／%s／%d市区町村／%d件" % (asof, SCOPE, ncity, total))
    return 0


if __name__ == "__main__":
    sys.exit(main())
