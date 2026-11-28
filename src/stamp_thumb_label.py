"""画像生成サムネイルへ左上ラベルを合成する（2026-11-25 追加、オーナーの指示）。

生成画像には左上のシリーズラベル（「ずんだもんと学ぶお金と制度｜柱名」＋柱色の下線）が
入らないため、gen_thumbnail.py と同じ幾何・色で後付けする。生成側にラベルを
描かせないのは、日本語テキストの崩れを採用条件の外に置くため。

使い方:
  python3 stamp_thumb_label.py <画像パス> <柱番号1-4> [--out <出力パス>]

座標は gen_thumbnail.py の 3840x2160 基準（ラベル (110,64)、フォント84、
下線 y=196・幅8・chalk_underline seed=21）を、入力画像の実サイズへ比例換算する。
--out を省略すると入力パスへ上書き保存する。
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from common import FB, CHANNEL_NAME, CHALK, chalk_underline  # noqa: E402
from gen_thumbnail import PILLAR_COLORS, PILLAR_NAMES  # noqa: E402

BASE_W, BASE_H = 3840, 2160


def stamp(path: str, pillar: int, out: str | None = None) -> str:
    img = Image.open(path).convert("RGB")
    W, H = img.size
    sx, sy = W / BASE_W, H / BASE_H
    label = f"{CHANNEL_NAME}｜{PILLAR_NAMES[pillar]}"
    font = ImageFont.truetype(FB, int(84 * sy))
    d = ImageDraw.Draw(img)
    x, y = int(110 * sx), int(64 * sy)
    d.text((x, y), label, font=font, fill=CHALK)
    tw = d.textlength(label, font=font)
    # 下線はチョーク質感つきで引くため、一時的に基準サイズで描いて貼る代わりに
    # chalk_underline の呼び出し幾何を実サイズへ換算して直接描く
    seg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    chalk_underline(seg, x, x + tw, int(196 * sy), PILLAR_COLORS[pillar],
                    width=max(2, int(8 * sy)), seed=21)
    img = Image.alpha_composite(img.convert("RGBA"), seg).convert("RGB")
    out = out or path
    img.save(out)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("pillar", type=int, choices=[1, 2, 3, 4])
    ap.add_argument("--out")
    a = ap.parse_args()
    print(stamp(a.path, a.pillar, a.out))
