# yt-thumbnail-regress

YouTube チャンネル「ずんだもんと学ぶお金と制度」のサムネイル描画コード（`gen_thumbnail.py`）の回帰テスト。
GitHub Actions 上で現行コードを使い、全対象（公開済み回 ep02〜ep12 ＋ 4型サンプル P1〜P4）を再描画する。そのうえで、
**監査 OK ＋ 既知の期待値（`expected.json`）との一致**を判定する。NG ならジョブが fail する。

## 構成

| パス | 内容 |
| --- | --- |
| `src/` | 回帰対象コードの最小集合（import を辿って決定）：`gen_thumbnail.py`・`common.py`・`stamp_thumb_label.py`・`thumb_p4_prompt_template.md` |
| `cases/` | 入力素材。公開済み回 ep02〜ep12 と架空サンプル sample-p1〜p4（`episode.json` は描画に使うフィールドだけ／`numbers.json`／`thumb_char.png`／架空の見本書類 `dummy_payslip.png`） |
| `expected.json` | 期待値（rc・監査行・縁付き文字の 字の大きさ／縁の太さ／縁なし字高／字高比・キャラ配置行） |
| `regress/run_regress.py` | 回帰本体 |
| `regress/make_expected.py` | サマリから期待値を作るツール |
| `PROVENANCE.json` | 同期元ファイルの sha256 と、episode.json から落としたフィールド名 |
| `.github/workflows/regress.yml` | workflow_dispatch で起動。成果物は `regress-summary`（summary.json / summary.txt）のみ |

描画結果の画像はコミットしない。成果物にも含めない（`.gitignore` で `*.png` を除外し、入力素材だけを例外にしている）。
summary には画素の sha256 と 16×9 タイルごとの短いハッシュだけを記録する。

## 判定項目（ケースごと）

1. `rc`：gen_thumbnail.py の終了コード（0）
2. `audits`：標準出力の監査行（`audit`／`distinct check`／`char placement`／`fit FAIL`）が期待値と完全一致
3. `strokes`：縁付きテキスト描画ごとの（文字列・font size・stroke_width・縁なし textbbox 字高・字高比%）が完全一致
4. `char`：キャラ配置行が完全一致
5. （任意）`image_sha256`：期待値にこの項目がある場合だけ、画素の完全一致を見る（初版では未使用）

## 実行方法（VM からは gh だけで）

```sh
gh workflow run regress.yml -R rs172536star-cloud/yt-thumbnail-regress
```

もしくは、案件フォルダにある `run-regress.sh` を使う（起動→待機→サマリ取得→合否表示まで1手順）。

## 描画環境

ランナーは `ubuntu-24.04` に固定する。Python・Pillow・numpy・フォントは pip ではなく apt の `python3-pil`・`python3-numpy`・`fonts-noto-cjk` を使い、制作 VM（Ubuntu 24.04）と同じ版にそろえる。
フォントは `common.py` が `/usr/share/fonts/opentype/noto/NotoSansCJK-{Bold,Regular}.ttc` を絶対パスで参照している。
