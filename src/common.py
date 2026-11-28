#!/usr/bin/env python3
"""毎日投稿パイプライン共通部品。
第1回制作（youtube-tedori-remake-20261117/work/rebuild の render_rebuild.py 等）から
汎用部品だけを切り出したもの。数値・色・イージングの定義は第1回と同一。"""
import json, math, os, random
from PIL import Image, ImageDraw, ImageFilter, ImageFont

PILOT = os.path.expanduser("~/workspace/experiments/video-craft-skill-20261117/work/pilot")
CAND = os.path.expanduser("~/workspace/experiments/youtube-tedori-remake-20261117/work/candidates")
TRIAL_WORK = os.path.expanduser("~/workspace/experiments/youtube-tedori-trial-20261116/work")

W, H, FPS = 1920, 1080, 30
GAP = 0.22           # 行間ギャップ（秒）。第1回で凍結
# 章の間（2026-11-21 オーナーの目視QAで追加）：章カード行の前後に、行間GAPへ
# 上乗せする無音。切替わり（前）は GAP の約2.3倍、タイトル→解説（後）は
# 約3.2倍で「区切り」として知覚できる長さにし、6章でも総尺への影響は
# +7.2秒程度に収まる。正本は PIPELINE.md「章の間（ポーズ）」節。
CHAPTER_PAUSE_BEFORE = 0.5   # 章カード行の直前に追加する無音（秒）
CHAPTER_PAUSE_AFTER = 0.7    # 章カード行の直後に追加する無音（秒）
SR = 24000           # VOICEVOX 出力サンプルレート
CHANNEL_NAME = "ずんだもんと学ぶお金と制度"  # 2026-11-20 改名（旧名「数字で分かる社会の仕組み」）。表示名の正本はここ
# CREDIT_DUR は削除（2026-11-19：末尾クレジットカードを作らない方針のため）

VOICEVOX_BASE = "http://127.0.0.1:50021"
SPEAKER_IDS = {"ずんだもん": 3, "めたん": 2}
VOICE_PARAMS = {"ずんだもん": {"speed": 1.16, "intonation": 1.15},
                "めたん": {"speed": 1.10, "intonation": 1.05}}

FB = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FR = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"

def font(sz, bold=True):
    return ImageFont.truetype(FB if bold else FR, sz)

# ---- 視覚言語（2026-11-19 決定：B案「深緑黒板・チョーク」） ----
# 正本は PIPELINE.md「視覚言語」節。実測コントラストは調査ファイル
# （files/visual-identity-research.md §6）の値を採用。通常テキストは 4.5:1 以上を維持。
BOARD = (0x0F, 0x4D, 0x2C)          # 黒板の深緑 #0F4D2C（地 60%。決定済みアイコンの深緑と同一系統）
CHALK = (0xF5, 0xF7, 0xF0)          # チョーク白 #F5F7F0（対板 9.18:1）
CHALK_YELLOW = (0xFF, 0xE0, 0x66)   # チョーク黄 #FFE066（対板 7.60:1）
CHALK_PINK = (0xFF, 0x9E, 0xAE)     # チョークピンク #FF9EAE（対板 5.08:1）
CHALK_SUB = (190, 205, 190)         # 薄いチョーク（ラベル用、対板 約6.0:1）
CHALK_BLUE = (120, 205, 245)        # 青チョーク（補助：タグ・ラベル用、対板 約5.6:1）
CHALK_DIM = (140, 165, 148)         # 罫・枠用の淡いチョーク（図形用、テキストには使わない）
WOOD = (107, 68, 35)                # 木枠
BOARD_PANEL = (18, 92, 53)          # 板より少し明るい緑（パネル地）
BOARD_PANEL2 = (23, 110, 64)        # 強調パネル地

BG = BOARD
# 全画面が1枚の黒板：章で地の色は変えない（scenes.json の bg インデックスは互換のため残す）
CH_BG = [BOARD] * 7
PANEL = BOARD_PANEL; PANEL2 = BOARD_PANEL2
WHITE = CHALK; SUB = CHALK_SUB
ACCENT = CHALK_YELLOW; ACCENT2 = CHALK_BLUE
GREEN = (96, 220, 160)              # データ色（Okabe-Ito 系）は維持
RED = CHALK_PINK                    # 旧・赤は黒板上ではチョークピンクに置換（対板 5.08:1）
BAR_BLUE = (0x56, 0xB4, 0xE9)    # Okabe-Ito Sky Blue（通常バーのデータ色として維持）
VERMILLION = (0xD5, 0x5E, 0x00)  # Okabe-Ito Vermillion。黒板地ではコントラスト不足のため
                                 # 画面の注意表示には使わない（注意行はピンク＋▼。fix3 の
                                 # 「色だけで意味を担わせない」原則は ▼ と位置で維持）

def clamp01(x): return max(0.0, min(1.0, x))
def ease_out(p): p = clamp01(p); return 1 - (1 - p) ** 3
def ease_in(p): p = clamp01(p); return p ** 3
def ease_io(p): p = clamp01(p); return p * p * (3 - 2 * p)
def back_out(p, s=1.70158):
    p = clamp01(p); q = p - 1
    return 1 + (s + 1) * q ** 3 + s * q ** 2

def yen(n): return f"{int(round(n)):,}"
def man(n):
    v = n / 10000
    return f"{v:,.1f}".rstrip("0").rstrip(".") + "万円"

_TCACHE = {}
def text_img(text, f, fill, stroke_w=0, stroke_fill=(0, 0, 0)):
    key = (text, f.size, fill, stroke_w)
    if key in _TCACHE: return _TCACHE[key]
    tmp = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    tw = d.textlength(text, font=f)
    im = Image.new("RGBA", (int(tw) + 8, int(f.size * 1.35) + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((4, 2), text, font=f, fill=fill, stroke_width=stroke_w, stroke_fill=stroke_fill)
    _TCACHE[key] = im
    return im

def paste_center(img, elem, cx, cy, scale=1.0, alpha=1.0):
    if scale != 1.0:
        elem = elem.resize((max(1, int(elem.width * scale)), max(1, int(elem.height * scale))), Image.BILINEAR)
    if alpha < 1.0:
        elem = elem.copy()
        a = elem.split()[3].point(lambda v: int(v * alpha))
        elem.putalpha(a)
    img.paste(elem, (int(cx - elem.width / 2), int(cy - elem.height / 2)), elem)

def reveal(img, elem, cx, cy, lt, t0, kind="pop"):
    """要素の出現：pop=back_out拡縮 / fade=α / slide=下から。"""
    if lt < t0: return
    p = clamp01((lt - t0) / 0.4)
    if kind == "pop":
        s = 0.6 + 0.4 * back_out(p)
        paste_center(img, elem, cx, cy, scale=s, alpha=clamp01((lt - t0) / 0.2))
    elif kind == "slide":
        paste_center(img, elem, cx, cy + int(34 * (1 - ease_out(p))), alpha=ease_out(p))
    else:
        paste_center(img, elem, cx, cy, alpha=ease_out(p))

# ---------- 黒板の地とチョーク描画（B案の部品） ----------
_TEXCACHE = {}
def board_texture(w, h, seed=20261119):
    """黒板の地：深緑＋チョークの粉ノイズ＋消し跡のムラ＋木枠。
    シード固定で全フレーム・全セグメント同一の地にする。サイズごとにキャッシュ。"""
    key = (w, h, seed)
    if key in _TEXCACHE: return _TEXCACHE[key].copy()
    rnd = random.Random(seed)
    img = Image.new("RGBA", (w, h), BOARD + (255,))
    # 粉のノイズ（弱くブレンド）
    noise = Image.effect_noise((w, h), 11).convert("RGBA")
    img = Image.blend(img, noise, 0.05)
    # 消し跡のムラ（ぼかした淡い楕円を数か所）
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for _ in range(9):
        cx, cy = rnd.uniform(0, w), rnd.uniform(0, h)
        rx, ry = rnd.uniform(w * 0.10, w * 0.26), rnd.uniform(h * 0.03, h * 0.08)
        od.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(245, 247, 240, rnd.randint(7, 15)))
    img.alpha_composite(ov.filter(ImageFilter.GaussianBlur(45)))
    # 木枠
    fw = max(14, int(min(w, h) * 0.024))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w - 1, fw - 1], fill=WOOD + (255,))
    d.rectangle([0, h - fw, w - 1, h - 1], fill=WOOD + (255,))
    d.rectangle([0, 0, fw - 1, h - 1], fill=WOOD + (255,))
    d.rectangle([w - fw, 0, w - 1, h - 1], fill=WOOD + (255,))
    d.rectangle([fw - 2, fw - 2, w - fw + 1, h - fw + 1], outline=(60, 38, 18, 255), width=3)
    _TEXCACHE[key] = img
    return img.copy()

def soft_patch(img, cx, cy, rx, ry, color=(52, 138, 88), alpha=70):
    """消し跡状の柔らかい明るいパッチ（キャラの緑衣装が板に沈む対策）。"""
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=color + (alpha,))
    img.alpha_composite(ov.filter(ImageFilter.GaussianBlur(60)))

def _chalk_pts(x0, y0, x1, y1, amp, rnd):
    n = max(6, int(math.hypot(x1 - x0, y1 - y0) / 26))
    pts = []
    for i in range(n + 1):
        t = i / n
        x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        if 0 < i < n:
            x += rnd.uniform(-amp, amp); y += rnd.uniform(-amp, amp)
        pts.append((x, y))
    return pts

def chalk_line(img, seg, fill, width=3, jitter=1.6, seed=7, alpha=235):
    """ジッター付きチョーク線。2回なぞって粉のムラを出す。seg=(x0,y0,x1,y1)。"""
    rnd = random.Random(seed)
    d = ImageDraw.Draw(img, "RGBA")
    pts = _chalk_pts(seg[0], seg[1], seg[2], seg[3], jitter, rnd)
    d.line(pts, fill=fill + (alpha,), width=width, joint="curve")
    pts2 = [(x + rnd.uniform(-1.2, 1.2), y + rnd.uniform(-1.2, 1.2)) for x, y in pts]
    d.line(pts2, fill=fill + (int(alpha * 0.45),), width=max(1, width - 1), joint="curve")

def chalk_underline(img, x0, x1, y, fill=CHALK_YELLOW, width=5, seed=11, alpha=235):
    chalk_line(img, (x0, y, x1, y), fill, width=width, jitter=2.0, seed=seed, alpha=alpha)

def chalk_dashed(img, x0, y, x1, fill=CHALK, width=3, dash=16, gap=11, seed=7, alpha=220):
    """チョークの破線（表の罫に使う）。"""
    rnd = random.Random(seed)
    x = x0
    while x < x1:
        chalk_line(img, (x, y, min(x + dash, x1), y), fill, width=width,
                   jitter=1.1, seed=rnd.random(), alpha=alpha)
        x += dash + gap

def chalk_circle(img, box, fill=CHALK_PINK, width=6, seed=13):
    """手書き丸囲み：楕円を2回、少しずらしてなぞる（結論・注釈の強調）。"""
    rnd = random.Random(seed)
    d = ImageDraw.Draw(img, "RGBA")
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    rx, ry = (box[2] - box[0]) / 2, (box[3] - box[1]) / 2
    for k in range(2):
        dx, dy = rnd.uniform(-3, 3), rnd.uniform(-3, 3)
        pts = []
        for i in range(41):
            a = 2 * math.pi * i / 40
            wob = 1 + rnd.uniform(-0.03, 0.03)
            pts.append((cx + dx + rx * math.cos(a) * wob, cy + dy + ry * math.sin(a) * wob))
        d.line(pts, fill=fill + (235 if k == 0 else 130,), width=width if k == 0 else width - 2,
               joint="curve")

# ---------- 字幕の折り返し（2026-11-20 オーナーの指摘で追加。正本は PIPELINE.md「字幕ルール」節） ----------
# - 改行は文節の区切り（読点・句読点・助詞や文末表現の後）でのみ行う。文節の途中では切らない
# - 数字＋単位（例：1,796,000円、104万円、2.1%）は1つの塊として分割しない
# - 最大2行。収まらなければフォントを段階的に縮小し、最終手段はさらに縮小して
#   文字単位で折り返す＝どの行も maxw を超えない（はみ出しゼロ）を構造的に保証する
import re as _re
_NUM_RE = _re.compile(r"[0-9０-９]+(?:[,，.．][0-9０-９]+)*")
_UNIT_CHARS = set("円万円億兆％%")  # 数字の直後で単位として数字に付着させる文字
_BREAK_PUNCT = set("、。，．？！・：；」』）)】〜…")
_SMALL_KANA = set("っッゃゅょャュョァィゥェォゎヵヶ")
_PARTICLES = set("はがをにへとのもでやかねよ")
# 文末・接続の表現（長い順に照合する）。この直後では改行してよい
_ENDINGS = ("ください", "でしょう", "まして", "ました", "ません", "なので", "なのに",
            "けれど", "から", "まで", "ので", "のに", "けど", "ます", "です",
            "した", "して", "なる", "なり", "ある", "あり", "する", "され")

def subtitle_atoms(text):
    """字幕テキストを「途中で切ってはいけない塊（atom）」の列に分解する。
    atom の境界（＝句読点・助詞・文末表現の直後）が改行可能位置になる。
    数字＋単位は直前の塊に付着させ、塊の内部では絶対に切らない。"""
    atoms, cur, i, n = [], "", 0, len(text)
    while i < n:
        m = _NUM_RE.match(text, i)
        if m:  # 数字＋単位は1つの塊として直前の塊に付着させる（前後で切らない）
            j = m.end()
            while j < n and text[j] in _UNIT_CHARS:
                j += 1
            cur += text[i:j]; i = j; continue
        end = next((e for e in _ENDINGS if text.startswith(e, i)), None)
        if end:  # 文末・接続表現の直後で塊を閉じる
            cur += end; i += len(end)
            atoms.append(cur); cur = ""; continue
        ch = text[i]
        cur += ch; i += 1
        if ch in _BREAK_PUNCT or ch in _PARTICLES:  # 句読点・助詞の直後で塊を閉じる
            atoms.append(cur); cur = ""
    if cur: atoms.append(cur)
    # 禁則・助詞連続の処理：句読点や小さい仮名で始まる塊と、助詞・句読点だけの塊
    # （「は、」等）は前の塊に付ける（行頭に来ない／助詞の連なりを割らないように）
    merged = []
    for a in atoms:
        if merged and (a[0] in _BREAK_PUNCT or a[0] in _SMALL_KANA
                       or all(c in _BREAK_PUNCT or c in _PARTICLES for c in a)):
            merged[-1] += a
        else:
            merged.append(a)
    return merged

_MEASURE_DRAW = None
def _measure_draw():
    global _MEASURE_DRAW
    if _MEASURE_DRAW is None:
        _MEASURE_DRAW = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    return _MEASURE_DRAW

def wrap_subtitle(text, maxw, sizes):
    """字幕の折り返し。戻り値 (font_size, lines)。lines は最大2行で、
    連結すると元の text と一致し、どの行のピクセル幅も maxw を超えない。"""
    d = _measure_draw()
    atoms = subtitle_atoms(text)
    for fs in sizes:
        f = font(fs)
        ws = [d.textlength(a, font=f) for a in atoms]
        total = sum(ws)
        if total <= maxw:
            return fs, [text]
        best = None  # 2行に割る位置：長い方の行が最小になる位置＝バランス優先
        acc = 0.0
        for i in range(len(atoms) - 1):
            acc += ws[i]
            rest = total - acc
            if acc <= maxw and rest <= maxw:
                score = max(acc, rest)
                # 最終行に1つの塊だけが短く残る割り方（straggler）は避ける
                # （ai-design-check の no-straggler 読み替え、2026-11-21）。
                # 他に割り方がある場合にだけペナルティが効く
                if len(atoms) - (i + 1) == 1 and rest <= 0.35 * acc:
                    score += maxw
                if best is None or score < best[0]:
                    best = (score, i)
        if best is not None:
            i = best[1]
            return fs, ["".join(atoms[:i + 1]), "".join(atoms[i + 1:])]
    # 最終手段：最小サイズからさらに縮小し、文字単位で2行に収める（はみ出しゼロの保証）
    fs = min(sizes)
    lines = [text]
    while fs > 8:
        fs -= 2
        f = font(fs)
        lines, cur = [], ""
        for ch in text:
            if cur and d.textlength(cur + ch, font=f) > maxw:
                lines.append(cur); cur = ch
            else:
                cur += ch
        if cur: lines.append(cur)
        if len(lines) <= 2:
            return fs, lines
    return fs, lines[:2]

def subtitle_has_straggler(text, maxw, sizes):
    """折り返し結果の最終行に、1つの塊だけが短く残っていないか（validator用）。
    wrap_subtitle は代替の割り方があれば回避するので、True になるのは
    回避不能だったケースのみ。"""
    fs, lines = wrap_subtitle(text, maxw, sizes)
    if len(lines) < 2:
        return False
    if len(subtitle_atoms(lines[1])) != 1:
        return False
    d = _measure_draw()
    f = font(fs)
    w1 = d.textlength(lines[0], font=f)
    w2 = d.textlength(lines[1], font=f)
    return w1 > 0 and w2 <= 0.35 * w1


def load_episode(epdir):
    with open(os.path.join(epdir, "episode.json"), encoding="utf-8") as f:
        return json.load(f)

def load_scenes(epdir):
    p = os.path.join(epdir, "scenes.json")
    if not os.path.exists(p): return {}
    with open(p, encoding="utf-8") as f:
        return {int(k): v for k, v in json.load(f).items()}

def load_numbers(epdir):
    """検証済み数値の正本（calc.py が出力する numbers.json）。
    画面・台本に出してよい数字はここの値だけ。"""
    p = os.path.join(epdir, "numbers.json")
    if not os.path.exists(p): return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)

# 図解カバー率（規則B）の定義。PIPELINE.md「図解システム」節の図解シーン一覧が正本で、
# qa_gate の G8 と validate_script の規則B表示が共用する。hero／panel／card／plain は数えない
# 2026-11-28：図解語彙の拡張4型（ring／line／dot／nodes）を追加（render.py の DIAGRAM_TYPES と同じ集合）
COVERAGE_TYPES = {"steps", "timeline", "branch", "threshold", "bars", "table", "flow", "recap", "photo", "stack",
                  "ring", "line", "dot", "nodes"}
_SPAN_SCENE_TYPES = {"steps", "timeline", "branch", "threshold", "recap", "photo", "stack",
                     "ring", "line", "dot", "nodes"}
_SINGLE_VISUAL_TYPES = {"hero", "bars", "table", "flow", "panel"}

def scene_span(sc, start):
    """シーンの担当行数。render.py の scene_span と同じ規則。"""
    if sc.get("span"):
        return int(sc["span"])
    if sc.get("type") == "flow":
        ls = [st.get("line") for st in sc.get("steps", []) if st.get("line")]
        if ls:
            return max(ls) - start + 1
    return 1

def shown_scene_types(line_numbers, scenes):
    """各行に表示されるシーン型を返す（持続を含む。何も出ない行は None）。
    render.py の build_plans と同じ順序で判定する。"""
    shown = {}
    last_visual = active = None
    for no in line_numbers:
        sc = scenes.get(no, {"type": "plain"})
        t = sc.get("type", "plain")
        if active and no <= active[1] and t == "plain":
            shown[no] = active[0]
            continue
        if active and no > active[1]:
            last_visual = active[0]
            active = None
        if t in _SPAN_SCENE_TYPES or (t == "flow" and scene_span(sc, no) > 1):
            active = (t, no + scene_span(sc, no) - 1)
            shown[no] = last_visual = t
        elif t in _SINGLE_VISUAL_TYPES:
            shown[no] = last_visual = t
            active = None
        elif t == "card":
            shown[no] = None
            last_visual = active = None
        else:
            shown[no] = last_visual
    return shown

def fmt_value(v, fmt="yen"):
    if fmt == "yen": return yen(v) + "円"
    if fmt == "man": return man(v)
    if fmt == "pct": return f"{v:.2f}".rstrip("0").rstrip(".") + "%"
    if fmt == "ipct": return f"{int(round(v))}%"
    if fmt == "num": return f"{int(round(v)):,}"
    return str(v)
