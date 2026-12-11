"""待機画面のスポンサーロゴ表示

ディレクトリ内の画像を名前順に読み込み、円形に切り抜いてグリッドで並べる。
入りきらないときはページに分け、一定間隔で切り替える。
表示には Pillow (PIL.ImageTk) が必要 (なければロゴは出さない)。
"""

import os
import sys
import tkinter as tk

try:
    from PIL import Image, ImageDraw, ImageTk
except Exception:
    Image = None

EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")
SOURCE_MAX_PX = 512        # 読み込み時にこの大きさまで縮小しておく (タイルはこれより小さい)

SECTION_BG = "#f3f4f6"     # gray-100
HEADER_TEXT = "#6b7280"    # gray-500
RULE = "#d1d5db"           # gray-300
HEADER_LABEL = "スポンサー"


def load_logos(directory):
    """directory 内の画像を名前順に読み込む。読めないファイルは飛ばす"""
    if not directory or not os.path.isdir(directory):
        return []
    names = sorted(n for n in os.listdir(directory)
                   if not n.startswith(".") and n.lower().endswith(EXTENSIONS))
    if names and Image is None:
        print("スポンサーロゴの表示には Pillow が必要です", file=sys.stderr)
        return []
    logos = []
    for name in names:
        try:
            with Image.open(os.path.join(directory, name)) as im:
                im.draft("RGB", (SOURCE_MAX_PX, SOURCE_MAX_PX))   # JPEG は縮小デコードで速く読む
                im = im.convert("RGBA")
            flat = Image.new("RGB", im.size, "white")              # 透過部分は白にする
            flat.paste(im, (0, 0), im)
            flat.thumbnail((SOURCE_MAX_PX, SOURCE_MAX_PX), Image.LANCZOS)
            logos.append(flat)
        except Exception as e:  # noqa: BLE001 - 壊れた画像 1 枚で全体を止めない
            print(f"スポンサーロゴを読み込めません: {name}: {e}", file=sys.stderr)
    return logos


def grid_layout(width, height, count, gap):
    """count 個の正方形を width x height に並べるとき、最も大きくなる (size, cols, rows)"""
    count = max(1, count)
    best = (0, 1, count)
    for cols in range(1, count + 1):
        rows = -(-count // cols)
        size = min((width - gap * (cols - 1)) / cols, (height - gap * (rows - 1)) / rows)
        if size > best[0]:
            best = (size, cols, rows)
    return best


def paginate(count, width, height, gap, min_size):
    """(size, cols, per_page) を返す。min_size 未満になるなら min_size で固定してページに分ける"""
    size, cols, rows = grid_layout(width, height, count, gap)
    if size >= min_size:
        return size, cols, max(1, count)
    cols = max(1, int((width + gap) // (min_size + gap)))
    rows = max(1, int((height + gap) // (min_size + gap)))
    size = min((width - gap * (cols - 1)) / cols, (height - gap * (rows - 1)) / rows)
    return size, cols, cols * rows


def make_tile(logo, size, background=SECTION_BG):
    """ロゴを直径 size の円に切り抜いた画像を返す"""
    size = max(1, int(size))
    big = size * 4                     # 大きく描いてから縮小し、円の縁を滑らかにする
    if logo.width != logo.height:
        ratio = 0.68                   # 横長・縦長: 円の内側に収める
    elif min(logo.getpixel((0, 0))) > 240:
        ratio = 0.9                    # 白地の正方形: 四隅が切れないよう少し縮める
    else:
        ratio = 1.0                    # 色地の正方形: 円いっぱいに広げる
    scale = min(big * ratio / logo.width, big * ratio / logo.height)
    inner = logo.resize((max(1, int(logo.width * scale)), max(1, int(logo.height * scale))),
                        Image.LANCZOS)
    face = Image.new("RGB", (big, big), "white")
    face.paste(inner, ((big - inner.width) // 2, (big - inner.height) // 2))
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, big - 1, big - 1), fill=255)
    tile = Image.new("RGB", (big, big), background)
    tile.paste(face, (0, 0), mask)
    return tile.resize((size, size), Image.LANCZOS)


class SponsorPanel(tk.Canvas):
    """「スポンサー」の見出しと、円形のロゴを並べたエリア"""

    def __init__(self, master, logos, font, pad, page_interval_ms=6000):
        super().__init__(master, bg=SECTION_BG, highlightthickness=0, height=1)
        self.logos = logos
        self.font = font
        self.pad = pad
        self.page = 0
        self.page_count = 1
        self._photos = []
        self._tiles = {}               # (index, size) -> PIL.Image
        self.bind("<Configure>", lambda e: self.draw())
        self._interval = page_interval_ms
        self.after(self._interval, self._next_page)

    def _next_page(self):
        if self.page_count > 1 and self.winfo_ismapped():
            self.page = (self.page + 1) % self.page_count
            self.draw()
        self.after(self._interval, self._next_page)

    def _tile(self, index, size):
        key = (index, int(size))
        if key not in self._tiles:
            if len(self._tiles) > 4 * len(self.logos):   # サイズが変わったら古いものを捨てる
                self._tiles.clear()
            self._tiles[key] = make_tile(self.logos[index], size)
        return self._tiles[key]

    def draw(self):
        self.delete("all")
        self._photos = []
        w, h, p = self.winfo_width(), self.winfo_height(), self.pad
        if not self.logos or w < p * 4 or h < p * 4:
            return

        # 見出し: 左右に細い線を引いた「スポンサー」
        header_y = p * 1.2
        half = self.font.measure(HEADER_LABEL) / 2 + p * 0.6
        self.create_text(w / 2, header_y, text=HEADER_LABEL, fill=HEADER_TEXT, font=self.font)
        self.create_line(p, header_y, w / 2 - half, header_y, fill=RULE)
        self.create_line(w / 2 + half, header_y, w - p, header_y, fill=RULE)

        gap = p * 0.6
        top = header_y + p * 1.1
        area_w, area_h = w - p * 2, h - top - p
        size, cols, per_page = paginate(len(self.logos), area_w, area_h, gap, p * 4.5)
        if per_page < len(self.logos):          # ページ送りの点の分だけ縦を空ける
            area_h -= p * 1.2
            size, cols, per_page = paginate(len(self.logos), area_w, area_h, gap, p * 4.5)
        if size < p:
            return
        self.page_count = -(-len(self.logos) // per_page)
        self.page %= self.page_count

        first = self.page * per_page
        indexes = list(range(first, min(first + per_page, len(self.logos))))
        rows = -(-len(indexes) // cols)
        y0 = top + (area_h - (size * rows + gap * (rows - 1))) / 2
        for r in range(rows):
            row = indexes[r * cols:(r + 1) * cols]
            x0 = (w - (size * len(row) + gap * (len(row) - 1))) / 2   # 端数の行は中央に寄せる
            for c, index in enumerate(row):
                photo = ImageTk.PhotoImage(self._tile(index, size))
                self._photos.append(photo)
                self.create_image(x0 + c * (size + gap) + size / 2,
                                  y0 + r * (size + gap) + size / 2, image=photo)

        if self.page_count > 1:
            radius, step, y = 3, 12, h - p
            x0 = w / 2 - step * (self.page_count - 1) / 2
            for i in range(self.page_count):
                self.create_oval(x0 + step * i - radius, y - radius,
                                 x0 + step * i + radius, y + radius,
                                 fill=HEADER_TEXT if i == self.page else RULE, outline="")
