#!/usr/bin/env python3
"""サムネイル自動生成（concretization-v3 のテンプレートA/Bを Pillow 実装）。
- 3840×2160 で描画（公式推奨）。可読性ゲート用に 320×180 プレビューも出す。
- 配色：視覚言語 B案「深緑黒板・チョーク」（2026-11-19 決定）。黒板地＋木枠、
  主数字はチョーク黄、前提・問いはチョーク白（柱名の下線だけ柱色）。
  差額はチョークピンク。全テキストに黒の縁取り（2026-11-28。左上ラベル・期限バッジは除く）。
  縁の太さは字高比（主階層10%・小階層5%、F-1）。収まりの判定は縁込みの実寸で行い、
  下限でも入らない時は例外で落とす（rev2）。B型でキャラの空きが足りない時は警告して省略。
- サムネ表面に注記類（value_label・出典ライン）を置かない（2026-11-28 統一。出典は概要欄）。
- 数字は numbers.json の value_key 経由でのみ描く（転記防止）。
episode.json の thumbnail: {"template": "A"|"B", "lines": ["主文言1行目", "2行目"],
  "value_key": "...", "value_fmt": "yen",
  "value_label": 廃止（2026-11-28。残っていても無視する）,
  "lines_below": ["主数字の下に置く行"]（A型のみ・任意、2026-11-28 追加。問いを主数字の
     下に置く並び＝見出し→主数字→問い。見出しと同じ字の大きさ・行送り）,
  "pair": {"left_key": "...", "left_label": "...", "right_key": "...", "right_label": "..."}（B用）}
新標準（2026-11-21 夕、オーナー承認）の追加フィールド：
  "pair_arrow": 矢印「→」を対比の間に置く（B、既定 true）
  "pair_pink": "right"|"left" 減少・悪化した側の数字をピンクにする（B）
  "pair_accent": "right"|"left" 増加・改善した側の数字を黄にする（B）
  "show_diff": 差額テキストを出すか（B、既定 true。並びから自明なら false）
  "char_expr": ずんだもんの表情名（例 "exp_laugh"）。run_episode が
    render_thumb_char.py で thumb_char.png を用意し、バストアップで配置する（2026-11-28：
    腰で切って切り口を木枠の下内縁に合わせる。素足を見せない。向きは左向きが標準）
主数字に下線は引かない（2026-11-21 オーナーの指示）。

4型ライブラリ（2026-11-28、PIPELINE.md「4型ライブラリへの改訂」）：
  "type": "P1"|"P2"|"P3"|"P4"  サムネイルの型番号。欄が無い旧仕様は P1 とみなす。
  - P1 標準型：従来の描画そのもの。"template"（A／B／S）は P1 の中の描き分けとして
    従来どおり効く（旧仕様＝type なしは、従来と画素単位で同一の出力）。
  - P2 対比型：板を左右に割り、黄矢印で前→後。
      "lines": [見出し1〜2行],
      "before": {"label": "状態名", "key": "numbers.jsonのキー", "fmt": "yen"等(省略時 value_fmt)},
      "after":  {同上}  ← 後側の数字が主数字（チョーク黄）。前側はチョーク白。
      "show_diff": 差額をピンクで出すか（既定 false。差額＝ピンクは従来の色文法）
  - P3 実物型：書類画像を画面幅の6〜7割に置き、該当欄を黄枠で示す。
      "lines": [見出し], "doc_image": "epdir からの相対パス",
      "doc_crop": [x0,y0,x1,y1]（任意、書類画像の座標）,
      "highlight": [x0,y0,x1,y1]（黄枠で示す欄、書類画像の元座標）,
      "doc_share": 0.65（画面幅に対する書類の幅。0.60〜0.70 を監査）,
      "spotlight": 黄枠の外の書類を板の緑で沈めるか（既定 true）,
      "value_key": 主数字（任意。書類の欄と同じ金額なら重複になるので置かない）
  - P4 対話型：画像生成で作る。本スクリプトは構図モック（参照画像）と
      プロンプト（thumb_p4_prompt_template.md を埋めたもの）を出すだけで、
      （モックのキャラも頭〜胸で切り、切り口は木枠の下内縁。P1 と同じく素足を見せない）
      thumbnail.png は書かない。"bubble": [吹き出しの問い1〜2行],
      "char_expr": 表情名, "char_share": 0.42（キャラの幅÷画面幅、0.38〜0.47。
        画面幅の約4割・頭〜胸＝2026-11-28 オーナー A案、PIPELINE.md 4型ライブラリ節）
  P2／P3 は左上ラベルを描かずに地を空けて描き（thumbnail_raw.png）、
  stamp_thumb_label.py で後付けしたものを thumbnail.png にする。
  左上の空き（ラベル領域）は audit_label_zone で検査する。
使い方: gen_thumbnail.py <epdir> [--no-label]   （--no-label は P1 で左上ラベルを描かない。
        画像生成の参照画像づくりと、stamp 経路との同一性確認用）
        gen_thumbnail.py --check-label-zone <画像>   （生成画像の左上が空いているかの検査）
"""
import json, os, sys
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (FB, load_episode, load_numbers, fmt_value, CHANNEL_NAME,
                    CHALK, CHALK_YELLOW, CHALK_PINK, CHALK_SUB, CHALK_DIM,
                    BOARD, BOARD_PANEL,
                    board_texture, chalk_underline, chalk_line, soft_patch)
from PIL import ImageFont

THUMB_TYPES = ("P1", "P2", "P3", "P4")
# 左上ラベル領域（stamp_thumb_label.py が書く範囲を含む。キャンバス比）。
# P2〜P4 はここを地のまま空ける。ラベル実寸は 3840 基準で x110〜約1900・y64〜約205。
LABEL_ZONE = (0.55, 0.14)

PILLAR_COLORS = {1: (255, 196, 0), 2: (94, 200, 250), 3: (96, 220, 160), 4: (190, 140, 255)}
PILLAR_NAMES = {1: "手取りと社会保険", 2: "税金の壁と手続き", 3: "制度の使い方", 4: "年金の数字"}

from functools import lru_cache

@lru_cache(maxsize=None)
def F(sz):
    return ImageFont.truetype(FB, sz)

_MD = ImageDraw.Draw(Image.new("L", (8, 8)))  # 寸法測定専用（描画しない）

# 文字の縁取り（2026-11-28、オーナーの既存ルール「サムネイルの文字には縁取りが要る」へ描画版を追随）。
# 太さ（rev2、2026-11-28 サン独立レビュー指摘3への対応）：正本 F-1 の階層比に合わせ、
# 「字高」に対する比率で決める。字高＝その文字列の縁なし textbbox の高さ（サンの実測方法）。
#   主階層（見出し・主数字・問い・lines_below・対比の数字・P2 前後の数字・P4 吹き出し）
#     ＝字高×10%（F-1 の 8〜10% の上限側。切り捨てで 10% を超えない）
#   小階層（B型の左右ラベル・差額、P2 の状態名・差額）＝字高×5%（四捨五入）
# rev1 の min(32, 0.15×字の大きさ) は廃止（主数字の上限 32px も廃止＝大きな字は比率どおり太い）。
STROKE_FILL = (0, 0, 0)
STROKE_RATIO = {"main": 0.10, "sub": 0.05}

def glyph_h(text, fs):
    bb = _MD.textbbox((0, 0), text, font=F(fs))
    return bb[3] - bb[1]

def SW(text, fs, tier="main"):
    r = STROKE_RATIO[tier] * glyph_h(text, fs)
    return max(1, int(r) if tier == "main" else int(round(r)))

def sbox(text, fs, tier="main", sw=None, xy=(0, 0)):
    """縁込みのインク bbox（収まり判定用の実寸）。"""
    sw = SW(text, fs, tier) if sw is None else sw
    return _MD.textbbox(xy, text, font=F(fs), stroke_width=sw)

def otext(d, xy, text, fs, fill, tier="main", sw=None):
    """縁取りつきで文字を描き、縁を含むインクの bbox（監査用）を返す。
    座標計算（中央揃え・行送り）は従来どおり縁なし寸法でよいが、収まりの判定は
    sbox（縁込みの実寸）で行う（rev2）。sw を渡すと太さを固定する（矢印を数字に揃える等）。"""
    sw = SW(text, fs, tier) if sw is None else sw
    d.text(xy, text, font=F(fs), fill=fill, stroke_width=sw, stroke_fill=STROKE_FILL)
    return d.textbbox(xy, text, font=F(fs), stroke_width=sw)

def fit_or_fail(ok, msg):
    """収まり判定の結果を捨てて描かない（rev2）：下限でも入らなければ例外で落とす。"""
    if not ok:
        raise SystemExit("thumbnail fit FAIL: " + msg)

# キャラ（thumb_char.png）の切り方（2026-11-28、オーナーの指摘「足が切れてる」への対処）。
# 資産は Live2D の描画窓で太もも途中まで（足先なし）しか無いため全身収納はできない。
# バストアップに統一：資産の上から CHAR_CUT_FRAC（腰＝胸当てのボタンの下）で切り、
# 切り口を木枠の下内縁に一致させる。ショートパンツより下の素足は一切見せない。
CHAR_CUT_FRAC = 0.75
# B型の省略判定（rev2、案 (a) 採用＝統括判断 2026-11-28）：腰で切って下内縁に吸着させた
# 配置で、可視高さが CHAR_MIN_H 未満、または文字要素（縁込み bbox）との離隔が
# CHAR_CLEAR 未満になるなら、キャラを描かず警告を出す（制作は止めない）。
# CHAR_MIN_H＝標準の可視高さ（1380×0.75＝1035px）の約87%。
CHAR_MIN_H, CHAR_CLEAR = 900, 60


def _alpha_components(mask):
    """alpha>0 の画素の連結成分（8近傍）。行ごとの連続区間（run）を union-find でつなぐ
    （numpy だけで済ませ、新しい依存を足さない）。戻り値：(ラベル配列 0=背景, 成分ごとの画素数)"""
    import numpy as np
    h, w = mask.shape
    parent = []

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    rows = []
    for y in range(h):
        m = np.concatenate(([0], mask[y].astype(np.int8), [0]))
        dd = np.diff(m)
        starts, ends = np.nonzero(dd == 1)[0], np.nonzero(dd == -1)[0] - 1
        cur = []
        for s, e in zip(starts, ends):
            i = len(parent)
            parent.append(i)
            for ps, pe, pi in (rows[-1] if rows else []):
                if ps <= e + 1 and s - 1 <= pe:  # 8近傍：斜めの接触も同じ成分
                    ra, rb = find(i), find(pi)
                    if ra != rb:
                        parent[max(ra, rb)] = min(ra, rb)
            cur.append((int(s), int(e), i))
        rows.append(cur)
    roots, lab = {}, np.zeros((h, w), dtype=np.int32)
    for y, cur in enumerate(rows):
        for s, e, i in cur:
            lab[y, s:e + 1] = roots.setdefault(find(i), len(roots) + 1)
    sizes = np.bincount(lab.ravel(), minlength=len(roots) + 1)[1:]
    return lab, sizes


def strip_cut_fragments(ch_cut, ch_full):
    """切り口が生んだ断片の除去（2026-11-28 ticket4、ep12 候補の右下に浮いたしっぽ先端への対処）。
    資産を腰で切ると、切り口より下の行でしか本体とつながっていない部位（しっぽ先端など）が
    本体から離れた島として切り口に残る。除去するのは次の3条件をすべて満たす成分だけ：
      (1) 切り取り後の alpha>0 の連結成分（8近傍）のうち、本体（最大成分）以外
      (2) 切り口（切り取り後の最下行）に接している
      (3) 切る前の資産全体では本体と同じ成分に属する（＝切り口がつながりを断った）
    それ以外の成分・画素には触らない。寸法は変えない（配置の計算は従来どおり）。
    戻り値：(画像, 除去した成分の一覧 [(画素数, bbox)])"""
    import numpy as np
    a = np.array(ch_cut)
    lab, sizes = _alpha_components(a[:, :, 3] > 0)
    if len(sizes) < 2:
        return ch_cut, []
    main = int(np.argmax(sizes)) + 1
    flab, _ = _alpha_components(np.asarray(ch_full)[:, :, 3] > 0)
    flab = flab[:a.shape[0]]
    main_full = set(np.unique(flab[lab == main]).tolist())
    removed = []
    for i in range(1, len(sizes) + 1):
        if i == main:
            continue
        m = lab == i
        if not m[-1].any():
            continue  # (2) 切り口に接していない島は元の資産の形なので残す
        if not set(np.unique(flab[m]).tolist()) <= main_full:
            continue  # (3) 元から本体と離れていた島は切り口のせいではないので残す
        ys, xs = np.nonzero(m)
        removed.append((int(m.sum()), (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))))
        a[m] = 0
    if not removed:
        return ch_cut, []
    return Image.fromarray(a, "RGBA"), removed

def audit_thumbnail(elems, W, H):
    """サムネイルのレイアウト監査（2026-11-21、KAWAI「12のルール」採用 C・D）。
    elems: [(name, ink_bbox, anchor_x, axis)] axis は 'main'=左端110 /
    'sub'=左端120 / None=軸チェック対象外。検査：
    - 外周マージン：全要素のインクが木枠の内縁を 24px より大きく越えない
      こと（原典の「外周5%」は枠なしデザインの初期値。うちは木枠つきの
      ため内縁基準に読み替える。24px はフォントのディセンダ分の余裕で、
      現行テンプレの実測＝バッジ上端が内縁の内側4px・出典下端が内縁を
      17px 越え、を基準にした「現行形状から悪化させない」監査。
      キャンバス比の実測も併記する）
    - 端そろえ：左列の要素のアンカー左端が軸（main 110 / sub 120）に一致
    違反は例外で落とす（描画前監査と同じ「落とす」方式）。"""
    fw = max(14, int(min(W, H) * 0.024))
    problems, margins = [], []
    for name, bb, ax, axis in elems:
        if bb[0] < fw - 24 or bb[1] < fw - 24 or bb[2] > W - fw + 24 or bb[3] > H - fw + 24:
            problems.append(f"{name}: 木枠内縁を24px超えて侵食 bbox={bb}")
        if axis == "main" and ax != 110:
            problems.append(f"{name}: 左端が主軸110からずれている x={ax}")
        if axis == "sub" and ax != 120:
            problems.append(f"{name}: 左端が副軸120からずれている x={ax}")
        margins.append(min(bb[0], bb[1], W - bb[2], H - bb[3]))
    print(f"thumbnail audit: margin min={min(margins)}px "
          f"({min(margins) / W * 100:.1f}% of W), elems={len(elems)}")
    if problems:
        raise SystemExit("thumbnail audit FAIL: " + "; ".join(problems))
    print("thumbnail audit: OK")

def audit_distinct_from_prev(epdir, ep, NUM):
    """前回サムネイルとの見分けチェック（2026-11-23 追加、オーナーの指摘）。
    ep06 と ep07 が同一テンプレート・同一の見出し型（「〜は○円から？」）・
    同一の主数字（100,000円）で、棚に並ぶと見分けがつかなかった事故への
    対策。主数字の値／見出しの型／テンプレートの3点で前回と比較し、
    重なりを警告する（制作は止めない。最終判断は目視の shelf test）。
    - 主数字：value_key の値と pair 左右の値の集合が前回と交わるか
    - 見出しの型：数字を # に置換した見出し文の一致、または末尾の型
      （「円から？」等、末尾4文字）の一致
    - テンプレート：A／B の一致"""
    import re
    m = re.fullmatch(r"ep(\d+)", os.path.basename(epdir))
    if not m or int(m.group(1)) <= 1:
        return
    prev_dir = os.path.join(os.path.dirname(epdir), f"ep{int(m.group(1)) - 1:02d}")
    if not os.path.exists(os.path.join(prev_dir, "episode.json")):
        return
    pep = load_episode(prev_dir)
    pnum = load_numbers(prev_dir)
    def values(th, num):
        vs = set()
        if th.get("value_key") in num:
            vs.add(num[th["value_key"]])
        pr = th.get("pair") or {}
        for k in ("left_key", "right_key"):
            if pr.get(k) in num:
                vs.add(num[pr[k]])
        for side in ("before", "after"):  # P2
            k = (th.get(side) or {}).get("key")
            if k in num:
                vs.add(num[k])
        return vs
    def headline(th):
        lines = th.get("lines", []) + th.get("lines_below", [])  # 主数字の下の行（A型）も見出し文に含める
        norm = [re.sub(r"[0-9][0-9,]*", "#", ln) for ln in lines]
        tail = re.sub(r"[0-9][0-9,]*", "#", lines[-1])[-4:] if lines else ""
        return norm, tail
    th, pth = ep["thumbnail"], pep.get("thumbnail", {})
    dup = []
    if values(th, NUM) & values(pth, pnum):
        dup.append("主数字の値が前回と重複")
    n1, t1 = headline(th)
    n2, t2 = headline(pth)
    if n1 and n1 == n2:
        dup.append("見出し文が前回と同一型")
    elif t1 and t1 == t2:
        dup.append(f"見出しの末尾の型が前回と同一（…{t1}）")
    # 型（P1〜P4）→ P1 の中ではテンプレート（A/B/S）の順に比較（2026-11-28）
    ty1, ty2 = th.get("type", "P1"), pth.get("type", "P1")
    if ty1 == ty2 == "P1":
        if th.get("template", "A") == pth.get("template", "A"):
            dup.append("テンプレートが前回と同一")
    elif ty1 == ty2:
        dup.append(f"型（{ty1}）が前回と同一")
    if len(dup) >= 2:
        print(f"thumbnail distinct check [WARN-STRONG]: 前回と重なる要素 "
              f"{len(dup)}点（棚で見分けがつかない恐れ）: " + "／".join(dup))
    elif dup:
        print(f"thumbnail distinct check [WARN]: 前回と重なる要素: " + "／".join(dup))
    else:
        print("thumbnail distinct check: OK（主数字・見出し型・テンプレートとも前回と非重複）")

def main():
    args = sys.argv[1:]
    if args and args[0] == "--check-label-zone":
        img = Image.open(args[1])
        audit_label_zone(img)
        return
    no_label = "--no-label" in args
    epdir = os.path.abspath([a for a in args if not a.startswith("--")][0])
    ep = load_episode(epdir)
    NUM = load_numbers(epdir)
    th = ep["thumbnail"]
    ttype = th.get("type", "P1")  # 型欄の無い旧仕様は P1（従来描画）
    if ttype not in THUMB_TYPES:
        raise SystemExit(f"thumbnail.type が不正: {ttype!r}（P1〜P4）")
    if ttype != "P1":
        if "template" in th:
            print(f"note: thumbnail.template={th['template']!r} は P1 専用の欄のため {ttype} では無視します")
        {"P2": render_p2, "P3": render_p3, "P4": render_p4}[ttype](epdir, ep, NUM, th)
        return
    W, H = 3840, 2160
    img = board_texture(W, H)  # 黒板地＋木枠
    d = ImageDraw.Draw(img)
    if th.get("template") == "S":
        # 単一要素型（2026-11-24、ep08申し送り項目1＋デザイン試行2）：
        # 主数字だけを中央に置く。見出し・ラベル・出典・キャラは置かない
        # （出典表示は概要欄が担う）。要素を絞った案の実測用テンプレート
        v = NUM[th["value_key"]]
        txt = fmt_value(v, th.get("value_fmt", "yen"))
        fs = 920
        def s_w(fs):  # 縁込みの実寸幅（rev2）
            b = sbox(txt, fs)
            return b[2] - b[0]
        while fs > 200 and s_w(fs) > W - 360:
            fs -= 20
        fit_or_fail(s_w(fs) <= W - 360, f"S の主数字が {W - 360}px に収まらない（{fs}px・縁込み）")
        bb = d.textbbox((0, 0), txt, font=F(fs))
        tw_, th_ = bb[2] - bb[0], bb[3] - bb[1]
        x, y = (W - tw_) // 2 - bb[0], (H - th_) // 2 - bb[1]
        vb = otext(d, (x, y), txt, fs, CHALK_YELLOW)  # 縁取り（2026-11-28）。位置・大きさは従来どおり
        audit_thumbnail([("value", vb, None, None)], W, H)
        audit_distinct_from_prev(epdir, ep, NUM)
        img.convert("RGB").save(os.path.join(epdir, "thumbnail.png"))
        img.resize((320, 180), Image.LANCZOS).save(
            os.path.join(epdir, "thumbnail_preview_320.png"))
        print("thumbnail.png (single-element) + 320 preview written")
        return
    pcol = PILLAR_COLORS[ep.get("pillar", 1)]
    elems = []  # 監査用：(名前, インクbbox, アンカーx, 軸)
    # 左上：シリーズ＋柱名（チョーク白、下線だけ柱色のチョーク線）
    label = f"{CHANNEL_NAME}｜{PILLAR_NAMES[ep.get('pillar', 1)]}"
    if not no_label:  # --no-label：左上を空ける（stamp_thumb_label.py で後付けする経路）
        d.text((110, 64), label, font=F(84), fill=CHALK)
        elems.append(("label", d.textbbox((110, 64), label, font=F(84)), 110, "main"))
        tw = d.textlength(label, font=F(84))
        chalk_underline(img, 110, 110 + tw, 196, pcol, width=8, seed=21)
        d = ImageDraw.Draw(img)
    # バッジ（期限など）：チョーク黄の枠＋黄文字
    badge = ep.get("badge", "")
    if badge:
        tw = d.textlength(badge, font=F(110))
        d.rounded_rectangle([W - tw - 190, 56, W - 90, 236], radius=24,
                            outline=CHALK_YELLOW + (255,), width=7)
        d.text((W - tw - 140, 92), badge, font=F(110), fill=CHALK_YELLOW)
        elems.append(("badge", (W - tw - 190, 56, W - 90, 236), None, None))
    y = 420
    last_line_bottom = None
    fw = max(14, int(min(W, H) * 0.024))
    for ln in th.get("lines", []):
        # 幅の収まり（rev2・縁込み）：見出しの右端インクが右の余白 W-110 を越えない
        fit_or_fail(sbox(ln, 215, xy=(110, y))[2] <= W - 110, f"見出し「{ln}」が幅超過（215px・縁込み）")
        elems.append(("line", otext(d, (110, y), ln, 215, CHALK), 110, "main"))
        last_line_bottom = d.textbbox((110, y), ln, font=F(215))[3]
        y += 265
    below = th.get("lines_below") or []
    if below and th.get("template", "A") != "A":
        print(f"note: thumbnail.lines_below は A型専用の欄のため template={th.get('template')!r} では無視します")
        below = []
    if th.get("template", "A") == "A":
        v = NUM[th["value_key"]]
        txt = fmt_value(v, th.get("value_fmt", "yen"))
        # 主数字に下線は引かない（2026-11-21 夕、オーナーの指示で標準化。
        # 経緯：ep05 試作で「意味のない線」と判断され、A型の確定下線も廃止）。
        # value_label（「〜の前提額」等の注記）は描かない（2026-11-28、注記の統一。
        # episode.json に残っていても無視する）。
        # lines_below（任意）：主数字の下に置く行（問いなど）。見出しと同じ字の大きさ・
        # 行送りで、主数字との間隔は「見出し最終行と主数字の間隔」と同じにする。
        # 全体（縁込み）が木枠の内縁に収まらない時は主数字のフォントを段階的に下げる
        # （旧：出典の破線 H-190 基準 → 出典廃止により木枠内縁基準に読み替え）
        def a_layout(fs):
            vb_ = d.textbbox((110, y + 60), txt, font=F(fs))
            gap = vb_[1] - last_line_bottom if last_line_bottom is not None else 80
            pos, by = [], vb_[3] + gap
            for ln in below:
                top_off = d.textbbox((0, 0), ln, font=F(215))[1]
                pos.append((by - top_off, ln))
                by += 265
            # 収まり（rev2）：縁込みの実寸で、最下端 ≤ 木枠内縁、右端 ≤ W-110
            boxes = [sbox(txt, fs, xy=(110, y + 60))] + [sbox(ln, 215, xy=(110, py)) for py, ln in pos]
            return pos, max(b[3] for b in boxes), max(b[2] for b in boxes)
        fs = 560
        while True:
            pos, need, right = a_layout(fs)
            if (need <= H - fw and right <= W - 110) or fs <= 440:
                break
            fs -= 40
        # 下限 440px でも入らない時は黙って描かず落とす（rev2。旧：判定結果を捨てて描いていた）
        fit_or_fail(need <= H - fw and right <= W - 110,
                    f"A型の主数字・lines_below が木枠内縁に収まらない（主数字 {fs}px・縁込み "
                    f"下端 {need} / 内縁 {H - fw}、右端 {right} / {W - 110}）。lines_below か見出しを減らす")
        elems.append(("value", otext(d, (110, y + 60), txt, fs, CHALK_YELLOW), 110, "main"))
        for py, ln in pos:
            elems.append(("line_below", otext(d, (110, py), ln, 215, CHALK), 110, "main"))
    else:  # B: 対比・格差型（新標準：矢印つき・減少側ピンク・差額は任意）
        pair = th["pair"]
        lv, rv = NUM[pair["left_key"]], NUM[pair["right_key"]]
        fmt = th.get("value_fmt", "yen")
        ltxt, rtxt = fmt_value(lv, fmt), fmt_value(rv, fmt)
        pink = th.get("pair_pink")
        use_arrow = th.get("pair_arrow", True)
        def b_layout(fs):
            # 座標（左右の数字・矢印の位置）は従来どおり縁なしの textlength で決める。
            lw = d.textlength(ltxt, font=F(fs)); rw = d.textlength(rtxt, font=F(fs))
            aw = d.textlength("→", font=F(int(fs * 0.8))) if use_arrow else 0
            gap = 180 + aw + 180 if aw else 360
            rx = 110 + lw + gap
            # 収まり（rev2）は縁込みの実寸：右の数字の右端 ≤ W-110、矢印が両数字と重ならない
            lb = sbox(ltxt, fs, xy=(110, y + 80)); rb = sbox(rtxt, fs, xy=(rx, y + 80))
            ok = rb[2] <= W - 110 and lb[2] < rb[0]
            uppers = [lb, rb]
            if aw:
                ab = sbox("→", int(fs * 0.8), xy=(110 + lw + 90, y + 140))
                ok = ok and lb[2] < ab[0] and ab[2] < rb[0]
                uppers.append(ab)
            # 縦方向の重なり（rev3、サンのレビュー2 指摘1）：数字・矢印の縁込み bbox が、
            # その下の左右ラベル・差額の縁込み bbox と重ならないこと（ラベル・差額の位置は
            # 字の大きさに依らず固定なので、重なれば対比の数字を縮めて離す）
            lowers = [sbox(pair["left_label"], 130, "sub", xy=(120, y + 580)),
                      sbox(pair["right_label"], 130, "sub", xy=(rx + 10, y + 580))]
            if th.get("show_diff", True):
                dt_ = "差 " + fmt_value(abs(lv - rv), fmt)
                lowers.append(sbox(dt_, 300, "sub", xy=((W - d.textlength(dt_, font=F(300))) / 2, y + 820)))
            hits = [(u, l) for u in uppers for l in lowers
                    if u[0] < l[2] and l[0] < u[2] and u[1] < l[3] and l[1] < u[3]]
            return lw, rw, aw, gap, rx, ok and not hits, hits
        fs = 430
        while True:
            lw, rw, aw, gap, rx, ok, hits = b_layout(fs)
            if ok or fs <= 300:
                break
            fs -= 20
        fit_or_fail(ok, f"B型の対比の数字が幅に収まらない／下のラベル・差額と重なる（{fs}px・縁込み"
                        + (f"、数字・矢印の下端 {max(u[3] for u, _ in hits)} / ラベル・差額の上端 "
                           f"{min(l[1] for _, l in hits)}" if hits else "") + "）")
        accent = th.get("pair_accent")
        def side_color(side):
            if pink == side:
                return CHALK_PINK
            if accent == side:
                return CHALK_YELLOW
            return CHALK
        # 小階層（左右ラベル・差額）の収まり（rev2・縁込み）：左ラベルは右の数字の列に、
        # 右ラベルは右の余白に、差額は内縁に入ること。入らなければ落とす（文言を短くする）
        llb = sbox(pair["left_label"], 130, "sub", xy=(120, y + 580))
        rlb = sbox(pair["right_label"], 130, "sub", xy=(rx + 10, y + 580))
        fit_or_fail(llb[2] < rlb[0] and rlb[2] <= W - 110,
                    f"B型の左右ラベルが幅に収まらない／重なる（縁込み 左右端 {llb[2]}・{rlb[0]}・{rlb[2]}）")
        elems.append(("pair_left", otext(d, (110, y + 80), ltxt, fs, side_color("left")), 110, "main"))
        if aw:  # 矢印「→」も主階層の文字として、自身の字高×10%（対比の数字と同じ規則）
            elems.append(("arrow", otext(d, (110 + lw + 90, y + 140), "→", int(fs * 0.8), CHALK_YELLOW),
                          None, None))
        elems.append(("pair_right", otext(d, (rx, y + 80), rtxt, fs, side_color("right")), None, None))
        elems.append(("pair_left_label",
                      otext(d, (120, y + 580), pair["left_label"], 130, CHALK_SUB, "sub"), 120, "sub"))
        elems.append(("pair_right_label",
                      otext(d, (rx + 10, y + 580), pair["right_label"], 130, CHALK_SUB, "sub"), None, None))
        if th.get("show_diff", True):
            diff = abs(lv - rv)
            dtxt = "差 " + fmt_value(diff, fmt)
            tw = d.textlength(dtxt, font=F(300))
            db = sbox(dtxt, 300, "sub", xy=((W - tw) / 2, y + 820))
            fit_or_fail(db[0] >= 110 and db[2] <= W - 110 and db[3] <= H - fw,
                        f"B型の差額が内縁に収まらない（縁込み bbox={db}）")
            elems.append(("diff", otext(d, ((W - tw) / 2, y + 820), dtxt, 300, CHALK_PINK, "sub"), None, None))
    # ずんだもん（thumb_char.png があれば）：バストアップ（2026-11-28 改訂）。
    # 資産を腰（CHAR_CUT_FRAC）で切り、切り口を木枠の下内縁に一致させる。横位置と
    # 大きさは「下内縁に接する、インクのない矩形」のうち、キャラを最も大きく置ける
    # ものの中央（旧：余白の最大矩形の中央に全身資産を置く → 太もも途中で切れて見えた）。
    # 大きさの上限は旧版と同じ縮尺（資産1pxあたり 1380/資産高さ）＝顔の大きさは従来どおり
    # B型（rev2、案 (a)）：空きの探索で文字要素から CHAR_CLEAR の離隔を取り、可視高さが
    # CHAR_MIN_H に届かない／離隔が取れない時はキャラを省略して警告（制作は止めない）。
    # A型の配置規則は rev1 のまま（離隔・下限の判定を足さない）。
    char_path = os.path.join(epdir, "thumb_char.png")
    is_b = th.get("template", "A") == "B"
    if os.path.exists(char_path):
        import numpy as np
        board = board_texture(W, H).convert("RGB")
        arr = np.asarray(img.convert("RGB"), dtype=np.int16)
        ink = (np.abs(arr - np.asarray(board, dtype=np.int16)).max(axis=2) > 24)
        X0, X1, Y0, STEP = 1400, 3720, 230, 10
        sub = ink[Y0:H - fw:STEP, X0:X1:STEP]
        if is_b:  # 描画済みインク（縁込み）を離隔ぶん膨らませてから空きを測る
            r = -(-CHAR_CLEAR // STEP)
            dil = sub.copy()
            for k in range(1, r + 1):
                dil[k:, :] |= sub[:-k, :]; dil[:-k, :] |= sub[k:, :]
            sub2 = dil.copy()
            for k in range(1, r + 1):
                sub2[:, k:] |= dil[:, :-k]; sub2[:, :-k] |= dil[:, k:]
            sub = sub2
        # 各列の「下内縁から上へ連続して空いている高さ」
        free = np.argmax(sub[::-1], axis=0)
        free = np.where(sub.any(axis=0), free, sub.shape[0])
        ch = Image.open(char_path).convert("RGBA")
        ch = ch.crop(ch.getbbox())
        full_h = ch.height
        cut = int(round(full_h * CHAR_CUT_FRAC))
        ch_full = ch
        ch = ch.crop((0, 0, ch.width, cut))
        # 切り口が生んだ断片（本体から離れて切り口に接する島）を除く（ticket4、一般規則）
        ch, frags = strip_cut_fragments(ch, ch_full)
        for npx, fb in frags:
            print(f"char placement: removed cut fragment {npx}px at asset bbox {fb} "
                  f"(detached from body within rows 0..{cut - 1}, touches cut row)")
        aspect = ch.width / ch.height
        best = (0, 0, 0)
        cols = len(free)
        for c0 in range(cols):
            mh = 10 ** 9
            for c1 in range(c0, cols):
                mh = min(mh, int(free[c1]))
                if mh == 0:
                    break
                score = min(mh * STEP, (c1 - c0 + 1) * STEP / aspect)
                if score > best[0]:
                    best = (score, c0, c1 + 1)
        score, c0, c1 = best
        hh = int(min(score * 0.97, 1380 * CHAR_CUT_FRAC))
        ww = int(ch.width * hh / ch.height) if hh > 0 else 0
        cx = X0 + (c0 + c1) * STEP // 2
        top = H - fw - hh
        box = (cx - ww // 2, top, cx - ww // 2 + ww, H - fw)
        skip = None
        if hh < 1 or ww < 1:  # 空きゼロ・負：resize にゼロ寸法を渡さない（A・B 共通のガード）
            skip = f"空きが無い（score={score}）"
        elif is_b:
            # 離隔の確認（縁込み bbox で再検査）。探索で膨張済みなので通常は満たす
            near = [n for n, bb, _, _ in elems
                    if bb[0] - CHAR_CLEAR < box[2] and box[0] < bb[2] + CHAR_CLEAR
                    and bb[1] - CHAR_CLEAR < box[3] and box[1] < bb[3] + CHAR_CLEAR]
            if hh < CHAR_MIN_H:
                skip = f"可視高さ {hh}px < 下限 {CHAR_MIN_H}px（{ww}x{hh} @ x={box[0]}）"
            elif near:
                skip = f"文字要素との離隔 {CHAR_CLEAR}px 未満: {','.join(near)}"
        if skip:
            print(f"char placement [WARN]: キャラを省略（{'B' if is_b else 'A'}型）: {skip}。"
                  "制作は続行。キャラが必要なら文言・型を見直す")
        else:
            ch_r = ch.resize((ww, hh), Image.LANCZOS)
            img.paste(ch_r, (box[0], top), ch_r)
            gapmin = min([max(bb[0] - box[2], box[0] - bb[2], bb[1] - box[3], box[1] - bb[3])
                          for n, bb, _, _ in elems] or [0])
            elems.append(("char", box, None, None))
            print(f"char placement: visible(vertical)={CHAR_CUT_FRAC:.3f} of asset "
                  f"(rows 0..{cut}/{full_h}), box=({box[0]},{top})-"
                  f"({box[2]},{H - fw}) {ww}x{hh}px, bottom={H - fw} = frame inner edge {H - fw} (diff 0), "
                  f"min clearance to text={gapmin}px")
        d = ImageDraw.Draw(img)
    # 出典ライン（draw_source）は描かない（2026-11-28、注記の統一。出典は概要欄が担当）
    audit_thumbnail(elems, W, H)
    audit_distinct_from_prev(epdir, ep, NUM)
    if no_label:
        audit_label_zone(img)
        img.convert("RGB").save(os.path.join(epdir, "thumbnail_raw.png"))
        print("thumbnail_raw.png (P1, no label) written")
        return
    out = os.path.join(epdir, "thumbnail.png")
    img.convert("RGB").save(out)
    img.resize((320, 180), Image.LANCZOS).save(os.path.join(epdir, "thumbnail_preview_320.png"))
    print("thumbnail.png + 320 preview written")


# ---------- 4型ライブラリ（2026-11-28）：共通部品 ----------

def draw_source(img, ep, W, H, elems):
    """【未使用（2026-11-28〜）】サムネ表面に注記類を置かない統一（オーナー「出典もあったり
    なかったりで統一されてない」）により、P1〜P3 のどこからも呼ばない。出典は概要欄が担当。
    旧仕様：下部に破線＋薄チョークで出典を直接書く（右下は再生時間バッジ回避ゾーン）。"""
    chalk_line(img, (110, H - 190, W - 110, H - 190), CHALK_DIM, width=4, seed=41)
    d = ImageDraw.Draw(img)
    src = "出典：" + "／".join(s["name"].split("「")[0] for s in ep["sources"][:3]) + f"（{ep['source_date']}確認）"
    sfs = 96  # 出典が長い回は収まるまで段階的に下げる（右端の欠け防止、2026-11-21）
    while sfs > 60 and d.textlength(src, font=F(sfs)) > W - 220:
        sfs -= 6
    d.text((110, H - 158), src, font=F(sfs), fill=CHALK_SUB)
    elems.append(("source", d.textbbox((110, H - 158), src, font=F(sfs)), 110, "main"))


def audit_label_zone(img):
    """左上ラベル領域が空いているかの検査（2026-11-28、4型ライブラリ）。
    stamp_thumb_label.py はラベルを地の上に直接書くため、領域に文字・キャラ・
    吹き出しなど明るいインクがあると重なる。木枠の内側の LABEL_ZONE（幅55%×高さ14%）で
    輝度140超の画素が0.2%を超えたら落とす（黒板地の輝度は粉ノイズ込みで約60〜90）。
    プログラム描画・画像生成のどちらの画像にも使える。"""
    import numpy as np
    W, H = img.size
    fw = max(14, int(min(W, H) * 0.024))
    zx, zy = int(W * LABEL_ZONE[0]), int(H * LABEL_ZONE[1])
    a = np.asarray(img.convert("L"), dtype=np.int16)[fw + 4:zy, fw + 4:zx]
    frac = float((a > 140).mean())
    msg = f"label zone audit: bright={frac * 100:.3f}% (zone {zx}x{zy}px)"
    if frac > 0.002:
        raise SystemExit(msg + " FAIL（左上のラベル領域に明るいインクがある）")
    print(msg + " OK")


def ink_w(text, fs, tier="main", mode="right"):
    """縁込みの実寸幅（rev2）。mode="right"：左アンカーからインク右端まで（左揃えの列用）、
    "width"：インク全幅（中央揃え用）。"""
    b = sbox(text, fs, tier)
    return b[2] if mode == "right" else b[2] - b[0]


def ink_h(text, fs, tier="main"):
    b = sbox(text, fs, tier)
    return b[3] - b[1]


def fit_font(d, text, maxw, start, floor, step=10, tier="main", mode="right"):
    """縁込みの実寸で maxw に入る最大の字の大きさ（rev2。旧：縁なし textlength）。
    下限 floor でも入らないことがあるので、呼び出し側で fit_or_fail すること。"""
    fs = start
    while fs > floor and ink_w(text, fs, tier, mode) > maxw:
        fs -= step
    return fs


def text_at(d, xy, text, fs, fill, elems, name, anchor_x=None, axis=None, tier="main"):
    """縁取りつきで描き、縁込みの bbox を監査に積んで返す（P2／P3／P4 の全テキスト）。"""
    bb = otext(d, xy, text, fs, fill, tier)
    elems.append((name, bb, anchor_x, axis))
    return bb


def draw_headline(d, lines, x, y, maxw, elems, start=215, floor=150, step_ratio=1.23):
    """見出し行（チョーク白、左端＝主軸）。全行を同じ字の大きさにそろえて収める。"""
    fs = min([fit_font(d, ln, maxw, start, floor) for ln in lines] or [start])
    for ln in lines:
        # 幅の判定は縁込みの実寸（rev2。旧版は SW を差し引いて縁の分の超過を見逃していた）
        fit_or_fail(sbox(ln, fs, xy=(x, y))[2] <= x + maxw,
                    f"見出し「{ln}」が {maxw}px に収まらない（{fs}px・縁込みでも幅超過）。文言を短くする")
        text_at(d, (x, y), ln, fs, CHALK, elems, "line", x, "main" if x == 110 else None)
        y += int(fs * step_ratio)
    return y, fs


def chalk_arrow(img, x0, y, x1, fill=CHALK_YELLOW, width=26, head=120, seed=61):
    """チョークの矢印（左→右）。軸1本＋矢じり2本。"""
    import math
    chalk_line(img, (x0, y, x1, y), fill, width=width, jitter=2.0, seed=seed)
    for k, sgn in enumerate((-1, 1)):
        a = math.radians(32)
        chalk_line(img, (x1, y, x1 - head * math.cos(a), y + sgn * head * math.sin(a)),
                   fill, width=width, jitter=1.5, seed=seed + 1 + k)


def finish_stamped(img, epdir, ep, NUM, elems, W, H, raw_name="thumbnail_raw.png",
                   out_name="thumbnail.png", preview_name="thumbnail_preview_320.png"):
    """P2／P3 の仕上げ：監査 → ラベルなしの raw を保存 → stamp_thumb_label で
    左上ラベルを後付けした完成版と 320px プレビューを保存。"""
    from stamp_thumb_label import stamp
    audit_thumbnail(elems, W, H)
    audit_label_zone(img)
    audit_distinct_from_prev(epdir, ep, NUM)
    raw = os.path.join(epdir, raw_name)
    img.convert("RGB").save(raw)
    out = stamp(raw, ep.get("pillar", 1), os.path.join(epdir, out_name))
    if preview_name:
        Image.open(out).resize((320, 180), Image.LANCZOS).save(os.path.join(epdir, preview_name))
    print(f"{raw_name} + {out_name}（左上ラベルは stamp_thumb_label で後付け）"
          + (f" + {preview_name}" if preview_name else "") + " written")


# ---------- P2 対比型 ----------

def render_p2(epdir, ep, NUM, th):
    """板を左右に割り、黄矢印で前→後を示す。後側の数字＝主数字（チョーク黄）、
    前側＝チョーク白、状態名＝チョーク白、差額（任意）＝チョークピンク。
    左右の板は板より少し明るい緑（BOARD_PANEL）＋淡いチョークの枠で「割る」。"""
    W, H = 3840, 2160
    img = board_texture(W, H)
    d = ImageDraw.Draw(img)
    elems = []
    lines = th.get("lines", [])
    if len(lines) > 2:
        raise SystemExit("P2 の見出しは2行まで（板の左右に面積を回す）")
    y, _ = draw_headline(d, lines, 110, 300, W - 220, elems, start=200, floor=150)
    show_diff = th.get("show_diff", False)
    top = y + 50 if lines else 320
    bottom = H - 190 - 60 - (300 if show_diff else 0)
    gap = 420
    pw = (W - 220 - gap) // 2
    panels = {"before": (110, top, 110 + pw, bottom),
              "after": (W - 110 - pw, top, W - 110, bottom)}
    vals = {}
    for side, (x0, y0, x1, y1) in panels.items():
        spec = th[side]
        fmt = spec.get("fmt", th.get("value_fmt", "yen"))
        if "key" in spec:
            vals[side] = (NUM[spec["key"]], fmt_value(NUM[spec["key"]], fmt))
        else:  # 数字でない状態（例：扶養内／扶養外）。数字は numbers.json 経由のみ
            import re
            if re.search(r"[0-9０-９]", spec["text"]):
                raise SystemExit(f"P2 {side}.text に数字がある。数字は key（numbers.json）で渡す")
            vals[side] = (None, spec["text"])
        d.rounded_rectangle([x0, y0, x1, y1], radius=36, fill=BOARD_PANEL + (255,))
        for seg in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
            chalk_line(img, seg, CHALK_DIM, width=5, seed=71 + int(seg[0] + seg[1]) % 97)
    d = ImageDraw.Draw(img)
    # 状態名（各板の上部・中央ぞろえ）と数字（残りの中央）。左右で同じ字の大きさにそろえる
    # 収まり（rev2）：状態名・数字とも縁込みの実寸幅・実寸高で判定し、下限でも入らなければ落とす
    lab_fs = min(fit_font(d, th[s]["label"], pw - 120, 150, 96, 6, "sub", "width") for s in panels)
    val_fs = min(fit_font(d, vals[s][1], pw - 140, 560, 220, 20, "main", "width") for s in panels)
    for s in panels:
        fit_or_fail(ink_w(th[s]["label"], lab_fs, "sub", "width") <= pw - 120,
                    f"P2 状態名「{th[s]['label']}」が板に収まらない（{lab_fs}px・縁込み）")
        fit_or_fail(ink_w(vals[s][1], val_fs, "main", "width") <= pw - 140,
                    f"P2 数字「{vals[s][1]}」が板の幅に収まらない（{val_fs}px・縁込み）")
    lab_h = max(sbox(th[s]["label"], lab_fs, "sub")[3] for s in panels)  # 縁込みの下端
    centers = []
    for side, (x0, y0, x1, y1) in panels.items():
        lab = th[side]["label"]
        lw = d.textlength(lab, font=F(lab_fs))
        text_at(d, ((x0 + x1 - lw) / 2, y0 + 60), lab, lab_fs, CHALK, elems, f"{side}_label", tier="sub")
        area_top = y0 + 60 + lab_h + 40
        fs = val_fs
        while True:
            if ink_h(vals[side][1], fs) <= (y1 - 50) - area_top or fs <= 200:
                break
            fs -= 20
        fit_or_fail(ink_h(vals[side][1], fs) <= (y1 - 50) - area_top,
                    f"P2 数字「{vals[side][1]}」が板の高さに収まらない（{fs}px・縁込み）")
        val_fs = min(val_fs, fs)
    for side, (x0, y0, x1, y1) in panels.items():
        area_top = y0 + 60 + lab_h + 40
        txt = vals[side][1]
        bb = d.textbbox((0, 0), txt, font=F(val_fs))
        tx = (x0 + x1) / 2 - (bb[0] + bb[2]) / 2
        ty = (area_top + y1 - 50) / 2 - (bb[1] + bb[3]) / 2
        col = CHALK_YELLOW if side == "after" else CHALK
        vb = text_at(d, (tx, ty), txt, val_fs, col, elems, f"{side}_value")
        centers.append((vb[1] + vb[3]) / 2)
    # 黄矢印：前の板の右端→後の板の左端を、数字の高さで結ぶ
    ay = int(sum(centers) / 2)
    chalk_arrow(img, panels["before"][2] + 50, ay, panels["after"][0] - 50)
    elems.append(("arrow", (panels["before"][2] + 50, ay - 70, panels["after"][0] - 40, ay + 70), None, None))
    d = ImageDraw.Draw(img)
    if show_diff:
        if None in (vals["before"][0], vals["after"][0]):
            raise SystemExit("show_diff は前後とも数字（key）の時だけ使える")
        fmt = th["after"].get("fmt", th.get("value_fmt", "yen"))
        dtxt = "差 " + fmt_value(abs(vals["after"][0] - vals["before"][0]), fmt)
        tw = d.textlength(dtxt, font=F(230))
        db = sbox(dtxt, 230, "sub", xy=((W - tw) / 2, bottom + 40))
        fw = max(14, int(min(W, H) * 0.024))
        fit_or_fail(db[0] >= 110 and db[2] <= W - 110 and db[3] <= H - fw,
                    f"P2 差額が内縁に収まらない（縁込み bbox={db}）")
        text_at(d, ((W - tw) / 2, bottom + 40), dtxt, 230, CHALK_PINK, elems, "diff", tier="sub")
    # 出典ライン（draw_source）は描かない（2026-11-28、注記の統一）。板の下端位置は従来のまま
    finish_stamped(img, epdir, ep, NUM, elems, W, H)


# ---------- P3 実物型 ----------

def render_p3(epdir, ep, NUM, th):
    """書類画像を画面幅の6〜7割で右に置き、該当欄を黄枠で示す。左列は見出し
    （チョーク白）と任意の主数字（チョーク黄）。黄（#FFE066）は白い紙の上では
    コントラストが約1.3:1しかないため、枠の内外に板の緑の縁を付け、枠の外の
    書類を板の緑で沈める（spotlight）。使う色は板の緑と黄だけ（装飾色を足さない）。"""
    W, H = 3840, 2160
    img = board_texture(W, H)
    elems = []
    doc = Image.open(os.path.join(epdir, th["doc_image"])).convert("RGB")
    hx0, hy0, hx1, hy1 = th["highlight"]
    cx0, cy0, cx1, cy1 = th.get("doc_crop", [0, 0, doc.width, doc.height])
    if not (cx0 <= hx0 < hx1 <= cx1 and cy0 <= hy0 < hy1 <= cy1):
        raise SystemExit("P3 highlight が書類（doc_crop）の外にある")
    doc = doc.crop((cx0, cy0, cx1, cy1))
    share = th.get("doc_share", 0.65)
    top, bottom, right = 300, H - 190 - 60, W - 110
    s = min(W * share / doc.width, (bottom - top) / doc.height)
    dw, dh = int(doc.width * s), int(doc.height * s)
    real_share = dw / W
    print(f"P3 doc: width share={real_share:.3f}, area share={dw * dh / (W * H):.3f}")
    if not 0.60 <= real_share <= 0.70 + 1e-9:
        raise SystemExit(f"P3 書類の幅が画面の {real_share:.0%}（基準 60〜70%）。"
                         "doc_crop で横長に切り出すか doc_share を見直す")
    doc = doc.resize((dw, dh), Image.LANCZOS)
    dx0, dy0 = right - dw, top + (bottom - top - dh) // 2
    # 枠の位置（キャンバス座標）
    fx0, fy0 = dx0 + (hx0 - cx0) * s, dy0 + (hy0 - cy0) * s
    fx1, fy1 = dx0 + (hx1 - cx0) * s, dy0 + (hy1 - cy0) * s
    pad = 4  # 枠が隣の欄の文字を隠さないよう、余白と線幅は欄の外側に最小限だけ取る
    fx0, fy0, fx1, fy1 = int(fx0 - pad), int(fy0 - pad), int(fx1 + pad), int(fy1 + pad)
    if th.get("spotlight", True):
        board_rgb = Image.new("RGB", doc.size, BOARD)
        dim = Image.blend(doc, board_rgb, 0.42)
        mask = Image.new("L", doc.size, 255)
        ImageDraw.Draw(mask).rectangle([fx0 - dx0, fy0 - dy0, fx1 - dx0, fy1 - dy0], fill=0)
        doc = Image.composite(dim, doc, mask)
    img.paste(doc, (dx0, dy0))
    elems.append(("doc", (dx0, dy0, dx0 + dw, dy0 + dh), None, None))
    d = ImageDraw.Draw(img)
    # 黄枠：板の緑の縁（外・内）で白い紙の上でも形が読めるようにする
    fwid, edge = 18, 5
    d.rounded_rectangle([fx0 - fwid - edge, fy0 - fwid - edge, fx1 + fwid + edge, fy1 + fwid + edge],
                        radius=30, outline=BOARD + (255,), width=fwid + 2 * edge)
    d.rounded_rectangle([fx0 - fwid, fy0 - fwid, fx1 + fwid, fy1 + fwid],
                        radius=24, outline=CHALK_YELLOW + (255,), width=fwid)
    elems.append(("frame", (fx0 - fwid - edge, fy0 - fwid - edge,
                            fx1 + fwid + edge, fy1 + fwid + edge), None, None))
    # 左列：見出し＋任意の主数字
    colw = dx0 - 90 - 110
    y, fs = draw_headline(d, th.get("lines", []), 110, 420, colw, elems)
    if th.get("value_key"):
        txt = fmt_value(NUM[th["value_key"]], th.get("value_fmt", "yen"))
        vfs = fit_font(d, txt, colw, 420, 200, 20)  # 縁込みの右端（rev2）
        vb = sbox(txt, vfs, xy=(110, y + 40))
        fit_or_fail(vb[2] <= 110 + colw and vb[3] <= H - max(14, int(min(W, H) * 0.024)),
                    f"P3 主数字が左列 {colw}px／内縁に収まらない（{vfs}px・縁込み bbox={vb}）")
        text_at(d, (110, y + 40), txt, vfs, CHALK_YELLOW, elems, "value", 110, "main")
    # 出典ライン（draw_source）は描かない（2026-11-28、注記の統一）。書類の配置範囲は従来のまま
    finish_stamped(img, epdir, ep, NUM, elems, W, H)


# ---------- P4 対話型（構図モック＋生成プロンプト） ----------

P4_TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "thumb_p4_prompt_template.md")


def render_p4(epdir, ep, NUM, th):
    """P4 は画像生成で作る型。ここでは (1) 構図モック（生成時の参照画像）と
    (2) 埋め込み済みプロンプトを出す。thumbnail.png は書かない（モックが誤って
    公開されないようにするため）。構図：キャラが右側で画面幅の約4割（char_share
    既定 0.42・許容 0.38〜0.47、頭〜胸、下端は木枠で切る。2026-11-28 オーナー A案）、左に吹き出し（チョーク白の線と文字）で問い、左上は空ける。"""
    W, H = 3840, 2160
    fw = max(14, int(min(W, H) * 0.024))
    img = board_texture(W, H)
    elems = []
    bubble = th["bubble"]
    if not 1 <= len(bubble) <= 2:
        raise SystemExit("P4 の吹き出しは1〜2行")
    share = th.get("char_share", 0.42)
    if not 0.38 <= share <= 0.47:
        raise SystemExit("P4 char_share は 0.38〜0.47（画面幅の約4割）")
    # キャラ：幅＝share×W、上端 y=230、下端は木枠の内縁で切る（頭〜胸）
    cw = int(W * share)
    cx1 = W - fw
    ctop = 230
    ch_path = os.path.join(epdir, "thumb_char.png")
    char_box = (cx1 - cw, ctop, cx1, H - fw)
    if os.path.exists(ch_path):
        ch = Image.open(ch_path).convert("RGBA")
        bb = ch.getbbox()
        ch = ch.crop(bb)
        sc = cw / ch.width
        import math
        keep = math.ceil((H - fw - ctop) / sc)  # 切り口がちょうど下内縁に来るよう切り上げ
        full_h = ch.height
        cut_to_edge = keep < full_h
        ch = ch.crop((0, 0, ch.width, min(ch.height, keep)))
        # 切り方の基準（2026-11-28）：P1 と同じバストアップ＝素足を見せない。切り口は木枠の下内縁
        vis = ch.height / full_h
        if vis > CHAR_CUT_FRAC + 1e-9:
            raise SystemExit(f"P4 キャラの可視割合 {vis:.3f} が腰（{CHAR_CUT_FRAC}）を超え、脚が見える。char_share を見直す")
        # 旧版は int 切り捨てで下端が内縁の 4px 上に浮いていた（2026-11-28 実測）→ 内縁に一致させる
        ch = ch.resize((cw, (H - fw - ctop) if cut_to_edge else int(ch.height * sc)), Image.LANCZOS)
        soft_patch(img, cx1 - cw // 2, ctop + ch.height // 2, int(cw * 0.42), int(ch.height * 0.45))
        img.alpha_composite(ch, (cx1 - cw, ctop))
        print(f"char placement (P4): visible(vertical)={vis:.3f} of asset (rows 0..{min(full_h, keep)}/{full_h}), "
              f"box=({cx1 - cw},{ctop})-({cx1},{ctop + ch.height}), bottom={ctop + ch.height} "
              f"vs frame inner edge {H - fw} (diff {ctop + ch.height - (H - fw)})")
    else:  # キャラ素材が無い時は占有範囲を淡いチョークの破線で示す
        x0, y0, x1, y1 = char_box
        for seg in ((x0, y0, x1, y0), (x0, y0, x0, y1)):
            chalk_line(img, seg, CHALK_DIM, width=5, seed=81)
    elems.append(("char", char_box, None, None))
    d = ImageDraw.Draw(img)
    # 吹き出し：左側（ラベル領域の下）。チョーク白の線、尾はキャラの口元へ
    # 楕円の吹き出しに文字の矩形が内接するよう、楕円の半径＝文字ブロック×1.32/1.55
    region_x0, region_x1 = 110, char_box[0] + int(cw * 0.10)
    region_y0, region_y1 = int(H * LABEL_ZONE[1]) + 60, H - fw - 120
    fs = 260
    while True:
        # 吹き出しの寸法は縁込みの実寸から決める（rev2）：行の幅＝縁込みインク幅、
        # 行の高さ＝行送りと縁込みインク高の大きい方
        lh = max(int(fs * 1.22), max(ink_h(ln, fs) for ln in bubble))
        tw_max = max(ink_w(ln, fs, "main", "width") for ln in bubble)
        th_blk = lh * len(bubble)
        rx, ry = tw_max / 2 * 1.32, th_blk / 2 * 1.55
        if 2 * rx <= region_x1 - region_x0 and 2 * ry <= region_y1 - region_y0 or fs <= 170:
            break
        fs -= 10
    if 2 * rx > region_x1 - region_x0:
        raise SystemExit("吹き出しの文言が長すぎて収まらない（170px でも幅超過・縁込み）。1行7字程度に短くする")
    fit_or_fail(2 * ry <= region_y1 - region_y0, f"P4 吹き出しが高さに収まらない（{fs}px・縁込み）")
    bcx = (region_x0 + region_x1) / 2
    bcy = region_y0 + ry + 40
    box = (bcx - rx, bcy - ry, bcx + rx, bcy + ry)
    # 楕円はチョーク線で滑らかに（chalk_circle の40分割は大きな楕円で角が出るため細かく分割）
    import math, random
    rnd = random.Random(91)
    gd_ = ImageDraw.Draw(img, "RGBA")
    for k in range(2):
        ox, oy = rnd.uniform(-4, 4), rnd.uniform(-4, 4)
        pts = [(bcx + ox + rx * math.cos(2 * math.pi * i / 180) * (1 + rnd.uniform(-0.004, 0.004)),
                bcy + oy + ry * math.sin(2 * math.pi * i / 180) * (1 + rnd.uniform(-0.004, 0.004)))
               for i in range(181)]
        gd_.line(pts, fill=CHALK + ((235, 120)[k],), width=(12, 8)[k], joint="curve")
    # 尾：楕円の右下からキャラの口元の方向へ
    tail_tip = (int(bcx + rx + 300), int(bcy + ry * 0.95))
    for k, ang in enumerate((-12, 22)):
        a = math.radians(ang)
        sx, sy = bcx + rx * math.cos(a) * 0.98, bcy + ry * math.sin(a) * 0.98
        chalk_line(img, (sx, sy, *tail_tip), CHALK, width=12, seed=92 + k)
    elems.append(("bubble", (int(box[0]) - 10, int(box[1]) - 10,
                             max(int(box[2]), tail_tip[0]) + 10, max(int(box[3]), tail_tip[1]) + 10),
                  None, None))
    d = ImageDraw.Draw(img)
    ty = bcy - th_blk / 2
    for ln in bubble:
        bb0 = d.textbbox((0, 0), ln, font=F(fs))
        tw = bb0[2] - bb0[0]
        text_at(d, (bcx - tw / 2 - bb0[0], ty + (lh - (bb0[3] + bb0[1])) / 2), ln, fs,
                CHALK, elems, "bubble_text")
        ty += lh
    audit_thumbnail(elems, W, H)
    audit_label_zone(img)
    audit_distinct_from_prev(epdir, ep, NUM)
    ref = os.path.join(epdir, "thumbnail_p4_ref.png")
    img.convert("RGB").save(ref)
    # 構図ガイド（参照用の注記つき。生成側には渡さない）
    guide = img.convert("RGB").copy()
    gd = ImageDraw.Draw(guide)
    zx, zy = int(W * LABEL_ZONE[0]), int(H * LABEL_ZONE[1])
    gd.rectangle([fw, fw, zx, zy], outline=CHALK_PINK, width=10)
    gd.text((fw + 30, zy - 110), "左上：空ける（ラベル後付け）", font=F(80), fill=CHALK_PINK)
    gd.rectangle(char_box, outline=CHALK_PINK, width=10)
    gd.text((char_box[0] + 30, H - fw - 120), f"キャラ：幅{share:.0%}・頭〜胸", font=F(80), fill=CHALK_PINK)
    guide.save(os.path.join(epdir, "thumbnail_p4_guide.png"))
    # プロンプトの埋め込み
    with open(P4_TEMPLATE, encoding="utf-8") as f:
        tpl = f.read()
    body = tpl.split("<!-- PROMPT START -->")[1].split("<!-- PROMPT END -->")[0].strip()
    filled = body.format(
        BUBBLE_LINES="／".join(f"「{ln}」" for ln in bubble),
        BUBBLE_LINE_COUNT=len(bubble),
        CHAR_EXPR=th.get("char_expr", "exp_surprise"),
        CHAR_EXPR_JA=P4_EXPR_JA.get(th.get("char_expr", "exp_surprise"), th.get("char_expr", "")),
        CHAR_SHARE=int(round(share * 100)),
        LABEL_ZONE_W=int(LABEL_ZONE[0] * 100), LABEL_ZONE_H=int(LABEL_ZONE[1] * 100))
    with open(os.path.join(epdir, "thumbnail_p4_prompt.txt"), "w", encoding="utf-8") as f:
        f.write(filled + "\n")
    print("P4: thumbnail_p4_ref.png（構図モック＝生成の参照画像）＋ thumbnail_p4_guide.png ＋ "
          "thumbnail_p4_prompt.txt written（thumbnail.png は画像生成後に作る）")


P4_EXPR_JA = {"exp_surprise": "驚いた", "exp_laugh": "うれしそうに笑った",
              "exp_smile": "にこやかに案内する", "exp_sad2": "困った"}

if __name__ == "__main__":
    main()
