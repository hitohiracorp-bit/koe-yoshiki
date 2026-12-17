# -*- coding: utf-8 -*-
"""kaigo/ の市区町村ファイルを、都道府県ごと1本（計48ファイル）に束ね直す。

「居宅の管理ボード」のArtifactは外部へのfetchがCSPで止められるので、
データはArtifact自身のファイルとして持たせている。Artifactは
1回のpublishで256ファイルまでなので、市区町村ごと1,888ファイルではなく
都道府県ごと47ファイル＋index.json の48ファイルにまとめる。

    python tools/board_bundle.py <出力フォルダ>

出力：<出力フォルダ>/index.json と 01.json 〜 47.json
Artifactには kaigo/index.json、kaigo/01.json … の名前で載せる。
"""
import io, json, os, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kaigo")


def main():
    if len(sys.argv) < 2:
        print("使い方: python tools/board_bundle.py <出力フォルダ>")
        return 2
    out = sys.argv[1]
    if not os.path.isdir(SRC):
        print("RESULT=FAIL kaigo/ がありません: " + SRC)
        return 1
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        if f.endswith(".json"):
            os.remove(os.path.join(out, f))

    idx = json.load(io.open(os.path.join(SRC, "index.json"), encoding="utf-8"))
    total = 0
    for a in idx["areas"]:
        pf = json.load(io.open(os.path.join(SRC, "pref-" + a["k"] + ".json"), encoding="utf-8"))
        res = []
        for c in pf["cities"]:
            res.extend(json.load(io.open(os.path.join(SRC, c["k"] + ".json"), encoding="utf-8"))["res"])
        p = os.path.join(out, a["k"] + ".json")
        json.dump({"nm": a["nm"], "asof": idx["asof"], "got": idx["got"], "src": idx["src"],
                   "cities": pf["cities"], "res": res},
                  io.open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        total += os.path.getsize(p)

    json.dump({"scope": idx["scope"], "asof": idx["asof"], "got": idx["got"], "ts": idx["ts"],
               "src": idx["src"], "note": idx["note"], "svc": idx["svc"], "areas": idx["areas"]},
              io.open(os.path.join(out, "index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    n = len([f for f in os.listdir(out) if f.endswith(".json")])
    print("RESULT=OK files=%d bytes=%d asof=%s" % (n, total, idx["asof"]))
    print("out=" + os.path.abspath(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
