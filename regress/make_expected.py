#!/usr/bin/env python3
"""期待値ファイル（expected.json）を回帰サマリから作る。

入力は2形式に対応：
  - VM 版比較 regress の summary.json（rows[].new_rc / new_audits / strokes_new / char_new）＝初版の生成元
  - 本リポジトリの Actions サマリ（rows[].rc / audits / strokes / char）＝期待値更新時の生成元
判定項目は rc・監査行・縁付き描画の（文字列・字の大きさ・縁の太さ・縁なし字高・字高比）・キャラ配置行。
画素（image_sha256）は既定では入れない（--with-image で Actions サマリから入れられる。README 参照）。

使い方: python3 regress/make_expected.py <summary.json> [--source-label TEXT] [--with-image] > expected.json
"""
import argparse, hashlib, json, os, sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("summary")
    ap.add_argument("--source-label", default="")
    ap.add_argument("--with-image", action="store_true")
    a = ap.parse_args()
    s = json.load(open(a.summary, encoding="utf-8"))
    cases = {}
    for r in s["rows"]:
        if "new_rc" in r:  # VM 版比較 regress 形式（new＝現行コード）
            c = {"rc": r["new_rc"], "audits": r["new_audits"], "strokes": r["strokes_new"], "char": r["char_new"]}
        else:
            c = {"rc": r["rc"], "audits": r["audits"], "strokes": r["strokes"], "char": r["char"]}
            if a.with_image and r.get("image"):
                c["image_sha256"] = r["image"]["rgb_sha256"]
        if c["rc"] != 0 or not any("audit: OK" in x for x in c["audits"]):
            sys.exit(f"STOP: {r['name']} が rc!=0 または監査 OK 行なし。NG の結果を期待値にしない")
        cases[r["name"]] = c
    src = os.path.join(REPO, "src")
    meta = {"source": a.source_label or os.path.basename(a.summary),
            "source_summary_sha256": hashlib.sha256(open(a.summary, "rb").read()).hexdigest(),
            "source_generated": s.get("meta", {}).get("generated"),
            "repo_code_sha256": {f: hashlib.sha256(open(os.path.join(src, f), "rb").read()).hexdigest()
                                 for f in sorted(os.listdir(src)) if os.path.isfile(os.path.join(src, f))},
            "checks": ["rc", "audits", "strokes(text/fs/sw/glyph_h/ratio_pct)", "char placement"]
                      + (["image_sha256"] if a.with_image else [])}
    json.dump({"meta": meta, "cases": cases}, sys.stdout, ensure_ascii=False, indent=1)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
