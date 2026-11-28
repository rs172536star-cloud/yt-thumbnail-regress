#!/usr/bin/env python3
"""サムネイル回帰（常設版）：現行コード（src/）で cases/ の全対象を作業ディレクトリに再描画し、
監査 OK ＋ 既知の期待値（expected.json）との一致を判定する。

判定方法は旧 regress.py（thumbnail-fixes-20261128 の版比較版）を踏襲する：
  - ImageDraw.ImageDraw.text をラップし、全テキスト描画（文字列・font size・stroke_width・座標）を記録
  - 縁の字高比は「縁なし textbbox 高さ基準」（common.FB のフォントで textbbox を取る）
  - gen_thumbnail.py の標準出力から監査行（audit／distinct check／char placement／fit FAIL）を抽出
  - 全ケースを同じ親ディレクトリに並べて描く（前回サムネとの distinct check が効くように）

出力（--out、既定 out/）：summary.json と summary.txt のみ。描画画像は作業ディレクトリ（--work）に
置き、成果物・リポジトリには含めない。画素は sha256 と 16x9 タイルごとの短いハッシュだけを記録する
（VM 描画との画素一致の実測用。判定には使わない＝expected に image_sha256 がある時だけ比較する）。
終了コード：全件 PASS なら 0、1件でも NG なら 1。
"""
import argparse, datetime, glob, hashlib, json, os, platform, re, shutil, subprocess, sys
sys.dont_write_bytecode = True  # src/ に __pycache__ を作らない

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "src")
CASES = os.path.join(REPO, "cases")
CASE_FILES = ["episode.json", "numbers.json", "thumb_char.png", "dummy_payslip.png"]
AUDIT_RE = re.compile(r"audit|distinct check|char placement|fit FAIL")

WRAPPER = r'''
import sys, json, os, runpy
from PIL import ImageDraw
LOG = []
_orig = ImageDraw.ImageDraw.text
def text(self, xy, t, fill=None, font=None, *a, **k):
    if font is not None and hasattr(font, "size"):
        LOG.append({"text": t, "fs": font.size, "sw": k.get("stroke_width", 0),
                    "xy": [round(float(xy[0])), round(float(xy[1]))]})
    return _orig(self, xy, t, fill, font, *a, **k)
ImageDraw.ImageDraw.text = text
code = sys.argv[1]; sys.argv = [code] + sys.argv[2:]
sys.path.insert(0, os.path.dirname(code))
try:
    runpy.run_path(code, run_name="__main__")
finally:
    json.dump(LOG, open(os.environ["DRAWLOG"], "w"), ensure_ascii=False)
'''


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def outname(d):
    for f in ("thumbnail.png", "thumbnail_p4_ref.png"):
        if os.path.exists(os.path.join(d, f)):
            return f
    return None


def glyph_ratio(entries):
    from PIL import ImageFont, ImageDraw as D, Image as I
    sys.path.insert(0, SRC)
    from common import FB
    md = D.Draw(I.new("L", (8, 8)))
    out = []
    for e in entries:
        if not e["sw"]:
            continue
        bb = md.textbbox((0, 0), e["text"], font=ImageFont.truetype(FB, e["fs"]))
        h = bb[3] - bb[1]
        out.append({"text": e["text"], "fs": e["fs"], "sw": e["sw"], "glyph_h": h,
                    "ratio_pct": round(e["sw"] / h * 100, 2) if h else None})
    return out


def pixel_fingerprint(p, gx=16, gy=9):
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(p).convert("RGB"))
    H, W = a.shape[:2]
    tiles = []
    for j in range(gy):
        tiles.append([hashlib.sha256(a[j * H // gy:(j + 1) * H // gy, i * W // gx:(i + 1) * W // gx].tobytes())
                      .hexdigest()[:10] for i in range(gx)])
    return {"size": [W, H], "rgb_sha256": hashlib.sha256(a.tobytes()).hexdigest(), "tiles_16x9": tiles}


def env_info():
    import numpy, PIL
    from PIL import features
    sys.path.insert(0, SRC)
    from common import FB, FR
    return {"python": platform.python_version(), "pillow": PIL.__version__, "numpy": numpy.__version__,
            "freetype2": features.version("freetype2"), "raqm": features.version("raqm"),
            "os": platform.platform(),
            "font_sha256": {os.path.basename(f): (sha(f) if os.path.exists(f) else None) for f in (FB, FR)}}


def compare(exp, got):
    """期待値との差分（人間可読の文字列リスト）。空なら一致。"""
    diffs = []
    if got["rc"] != exp["rc"]:
        diffs.append(f"rc: expected {exp['rc']} got {got['rc']}")
    if got["audits"] != exp["audits"]:
        diffs.append(f"audits: expected {exp['audits']} got {got['audits']}")
    if got["strokes"] != exp["strokes"]:
        es, gs = exp["strokes"], got["strokes"]
        for i in range(max(len(es), len(gs))):
            e = es[i] if i < len(es) else None
            g = gs[i] if i < len(gs) else None
            if e != g:
                diffs.append(f"stroke[{i}]: expected {e} got {g}")
    if got["char"] != exp["char"]:
        diffs.append(f"char placement: expected {exp['char']} got {got['char']}")
    if "image_sha256" in exp and got.get("image", {}).get("rgb_sha256") != exp["image_sha256"]:
        diffs.append("image_sha256 不一致")
    return diffs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--expected", default=os.path.join(REPO, "expected.json"))
    ap.add_argument("--work", default=os.path.join(REPO, "_work"))
    ap.add_argument("--out", default=os.path.join(REPO, "out"))
    ap.add_argument("--only", nargs="*", help="指定ケースだけ描く（単体確認用）")
    a = ap.parse_args()

    expected = json.load(open(a.expected, encoding="utf-8"))
    all_names = sorted(os.listdir(CASES))
    names = list(all_names)
    if a.only:
        names = [n for n in names if n in a.only]
    shutil.rmtree(a.work, ignore_errors=True)
    cdir = os.path.join(a.work, "cases")
    os.makedirs(cdir)
    os.makedirs(a.out, exist_ok=True)
    wrap = os.path.join(a.work, "wrap.py")
    open(wrap, "w").write(WRAPPER)

    rows = []
    # 入力は --only 指定時も全ケースを作業コピーに置く（描くのは names だけ）。
    # distinct check は前回（epNN-1）の episode.json／numbers.json を読むため、
    # 選んだケースだけ置くと前回比較の監査行が消えて偽の NG になる（2026-11-28 ep11 で実測）。
    for name in all_names:
        d = os.path.join(cdir, name)
        os.makedirs(d)
        for f in CASE_FILES:
            if os.path.exists(os.path.join(CASES, name, f)):
                shutil.copy(os.path.join(CASES, name, f), d)
    for name in names:
        d = os.path.join(cdir, name)
        dl = os.path.join(a.work, f"{name}.draw.json")
        r = subprocess.run([sys.executable, "-B", wrap, os.path.join(SRC, "gen_thumbnail.py"), d],
                           capture_output=True, text=True, cwd=a.work, env=dict(os.environ, DRAWLOG=dl))
        log = (r.stdout + r.stderr).strip().splitlines()
        draws = json.load(open(dl)) if os.path.exists(dl) else []
        got = {"name": name, "rc": r.returncode,
               "audits": [l for l in log if AUDIT_RE.search(l)],
               "char": [l for l in log if "char placement" in l],
               "strokes": glyph_ratio(draws),
               "draws": draws,
               "warn": [l for l in log if re.search(r"WARN|FAIL", l)],
               "err_tail": [] if r.returncode == 0 else log[-5:]}
        fn = outname(d)
        if fn:
            got["out_file"] = fn
            got["image"] = pixel_fingerprint(os.path.join(d, fn))
        exp = expected["cases"].get(name)
        if exp is None:
            got["diffs"] = ["expected.json にこのケースの期待値がない"]
        else:
            got["diffs"] = compare(exp, got)
        got["pass"] = not got["diffs"]
        rows.append(got)
        print(f"{'PASS' if got['pass'] else 'NG  '} {name} rc={got['rc']} strokes={len(got['strokes'])} "
              f"audits={len(got['audits'])}", flush=True)
    missing = [n for n in expected["cases"] if n not in names and not a.only]

    code_sha = {f: sha(os.path.join(SRC, f)) for f in sorted(os.listdir(SRC)) if os.path.isfile(os.path.join(SRC, f))}
    exp_code = expected.get("meta", {}).get("repo_code_sha256", {})
    meta = {"generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "git_sha": os.environ.get("GITHUB_SHA"), "run_url": (
                f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
                if os.environ.get("GITHUB_RUN_ID") else None),
            "env": env_info(), "code_sha256": code_sha,
            "code_matches_expected_source": (code_sha.get("gen_thumbnail.py") == exp_code.get("gen_thumbnail.py")) if exp_code else None,
            "expected_meta": expected.get("meta", {})}
    ok = all(r["pass"] for r in rows) and not missing and bool(rows)
    summary = {"pass": ok, "n_cases": len(rows), "n_pass": sum(r["pass"] for r in rows),
               "missing_cases": missing, "meta": meta, "rows": rows}
    json.dump(summary, open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    L = [f"thumbnail regress: {'PASS' if ok else 'FAIL'}  {summary['n_pass']}/{len(rows)} cases",
         f"generated {meta['generated']}  git {meta['git_sha']}",
         f"env python {meta['env']['python']} Pillow {meta['env']['pillow']} numpy {meta['env']['numpy']} "
         f"freetype {meta['env']['freetype2']} raqm {meta['env']['raqm']}",
         f"fonts {meta['env']['font_sha256']}"]
    if meta["code_matches_expected_source"] is False:
        L.append("NOTE: gen_thumbnail.py が期待値作成時のコードと異なる（挙動の一致は下の判定で確認済み／不一致なら期待値の更新要否を判断）")
    if missing:
        L.append(f"MISSING cases (expected にあるが cases/ に無い): {missing}")
    for r in rows:
        L.append(f"{'PASS' if r['pass'] else 'NG  '} {r['name']:10s} rc={r['rc']} out={r.get('out_file')} "
                 f"strokes={len(r['strokes'])} rgb_sha256={r.get('image', {}).get('rgb_sha256', '-')[:16]}")
        for x in r["audits"]:
            L.append(f"      {x}")
        for x in r["diffs"]:
            L.append(f"   !! {x}")
        for x in r["err_tail"]:
            L.append(f"   ERR {x}")
    open(os.path.join(a.out, "summary.txt"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(L[0])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
