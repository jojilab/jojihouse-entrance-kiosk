# 入退室管理 キオスク端末 (Raspberry Pi 用)

`index.html` と同じ API を使う、Chromium 不要の軽量 GUI (Python + Tkinter)。
USB バーコードリーダーでカードを読み取って打刻する。リーダーが壊れたとき用に、ボタンでカメラ読み取りに切り替えられる。

## 使い方

```sh
make dev API=http://localhost:8080   # ウィンドウ表示で起動 (SIZE=800x480 / CAMERA=1 で指定可)
make run                             # 全画面で起動 (kiosk.ini の設定を使用)
```

API の URL は `--api` (`make` では `API=`) > 環境変数 `DAKOKU_API_BASE_URL` > `kiosk.ini` の `api_base_url` の順に優先。
`kiosk.ini` は初回の `make run` で `kiosk.ini.example` からコピーされる。

macOS では標準 Python の Tk 8.5 だと描画が壊れるため、`uv` があれば自動で uv の Python 3.12
(+ opencv / zxing-cpp / pillow) を使う (`PYTHON=` で上書き可)。
初回はターミナルアプリにカメラへのアクセス許可を求められる。

## Raspberry Pi へのセットアップ

```sh
make setup          # python3-tk, 日本語フォント, カメラ関連 (picamera2 / opencv / pyzbar / pillow)
make config         # kiosk.ini を作成 → api_base_url を編集
make autostart      # ログイン時に全画面で自動起動 (解除は make remove-autostart)
```

## 打刻の方法

1. **USB バーコードリーダー (メイン)** (キーボード入力型): 追加設定なしで使える。読み取ると即打刻し、結果は 5 秒で自動的に閉じる。
   - Linux では `/dev/input` から直接読むので、ウィンドウのフォーカスが外れていても打刻できる。実行ユーザーが `input` グループに入っている必要がある (Raspberry Pi OS の初期ユーザーは最初から入っている)。読めないときはウィンドウへのキー入力で受ける。
   - 直接読むときは「100ms 以内の間隔で続いた 4 桁以上の数字 + Enter」だけをバーコードとして扱う。
2. **名前から選んで打刻**: カードを忘れたとき用。選んだ後に確認画面が出る。
3. **カメラ (予備)**: リーダーが壊れたとき用。普段はカメラを閉じており、「カメラで読み取る」ボタンで開く (「カメラを閉じる」で閉じる)。
   - Pi カメラモジュール (picamera2) → USB カメラ (OpenCV) の順に自動で探す。`kiosk.ini` の `camera` で固定も可。
   - 起動時から開いておくなら `kiosk.ini` の `camera_autostart = true`。
   - 同じバーコードは、カメラから外して `scan_cooldown` 秒 (既定 5 秒) 経つまで再打刻しない。
     かざしっぱなしで入室→退室と連続打刻されることはない。
   - カメラが外れた・見つからないときは画面に表示し、5 秒ごとに自動で再接続を試みる。

## スポンサーロゴ

カメラを閉じている間、左側の空いた領域に「スポンサー」としてロゴを並べる。

- `sponsor_logos/` に画像 (png / jpg / gif / webp / bmp) を置くと、ファイル名順に表示する。置き場所は `kiosk.ini` の `sponsor_logo_dir` で変えられる。
- ロゴは円形に切り抜く。正方形・白背景の画像がいちばんきれいに収まる (横長の画像は円の内側に縮小される)。
- 1 画面に入りきらないときはページに分け、`sponsor_page_interval` 秒 (既定 6 秒) ごとに切り替える。
- 画像は起動時に読み込むので、追加・削除したらアプリを再起動する。ロゴがなければ案内文だけを表示する。

## その他

在室者・ログは起動時と打刻のたびに取得する (定期ポーリングはしない)。ユーザー一覧は起動時と「名前から選んで打刻」を開いたときに取得する。
取得に失敗したときだけ 30 秒ごとに再試行する。終了は `Ctrl+Q`。
