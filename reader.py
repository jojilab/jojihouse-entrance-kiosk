"""USB バーコードリーダー (キーボード入力型) の読み取り (Linux)

ウィンドウのキーイベントはフォーカスが外れると届かないため、/dev/input/event* を直接読む。
リーダーの機種名には頼らず、すべてのキーボードを監視して
「短い間隔で続いた数字 + Enter」だけをバーコードとして扱う (手入力や文字を含む入力は無視する)。
デバイスは占有しないので、普通のキーボードもそのまま使える。
"""

import fcntl
import glob
import os
import select
import struct
import sys
import threading

KEY_INTERVAL_SEC = 0.1   # これ以上キー入力が空いたら、読み取り中の文字列を捨てる
MIN_LENGTH = 4           # これより短い入力はバーコードとみなさない (カードは EAN-8 の 8 桁)
RESCAN_SEC = 2           # 抜き差しされたデバイスを探す間隔

# linux/input-event-codes.h
EV_SYN, EV_KEY = 0, 1
SYN_DROPPED = 3
KEY_ENTER, KEY_KPENTER = 28, 96
DIGITS = {2: "1", 3: "2", 4: "3", 5: "4", 6: "5", 7: "6", 8: "7", 9: "8", 10: "9", 11: "0",
          79: "1", 80: "2", 81: "3", 75: "4", 76: "5", 77: "6", 71: "7", 72: "8", 73: "9", 82: "0"}
IGNORED = {42, 54, 69}   # 左右 Shift, NumLock

EVENT = struct.Struct("llHHi")   # struct input_event (秒, マイクロ秒, type, code, value)


class ScanDecoder:
    """1 台分のキー入力からバーコードを取り出す"""

    def __init__(self):
        self.buffer = ""
        self.last_key = 0.0

    def reset(self):
        self.buffer = ""

    def press(self, code, now):
        """キーが押されるたびに呼ぶ。読み取りが完了したらバーコードを返す"""
        if now - self.last_key > KEY_INTERVAL_SEC:
            self.buffer = ""
        self.last_key = now
        if code in (KEY_ENTER, KEY_KPENTER):
            scanned, self.buffer = self.buffer, ""
            if len(scanned) >= MIN_LENGTH and scanned.isdigit():
                return scanned
        elif code not in IGNORED:
            self.buffer += DIGITS.get(code, "?")   # 数字以外が混ざった入力は Enter で捨てる
        return None


def _is_keyboard(fd):
    """数字キーと Enter を持つデバイスか"""
    bits = bytearray(96)
    fcntl.ioctl(fd, (2 << 30) | (len(bits) << 16) | (ord("E") << 8) | (0x20 + EV_KEY), bits)   # EVIOCGBIT
    return all(bits[code // 8] >> (code % 8) & 1 for code in (*range(2, 12), KEY_ENTER))


def _device_name(path):
    try:
        with open(f"/sys/class/input/{os.path.basename(path)}/device/name", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "?"


class Reader(threading.Thread):
    def __init__(self, on_scan):
        super().__init__(daemon=True)
        self.on_scan = on_scan
        self.devices = {}      # fd -> (path, ScanDecoder)
        self.known = {}        # 確認済みの path -> inode (差し直すと inode が変わる)
        self.denied = False

    @property
    def active(self):
        """キーボードを直接読めているか (False の間はウィンドウのキーイベントを使う)"""
        return bool(self.devices)

    def run(self):
        while True:
            self._rescan()
            # 読み取りが続いても抜き差しを検出できるよう、イベントが来たら読むだけ読んで戻る
            for fd in select.select(list(self.devices), [], [], RESCAN_SEC)[0]:
                self._read(fd)

    def _rescan(self):
        paths = glob.glob("/dev/input/event*")
        self.known = {p: ino for p, ino in self.known.items() if p in paths}
        for path in paths:
            try:
                inode = os.stat(path).st_ino
                if self.known.get(path) == inode:
                    continue
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            except PermissionError:
                # 接続直後は udev が権限を付ける前のことがあるので、次回また試す
                if not self.denied and not self.devices:
                    self.denied = True
                    print("/dev/input を読む権限がないため、フォーカスが外れるとバーコードを読めません"
                          " (sudo usermod -aG input $USER で追加し、再起動してください)", file=sys.stderr)
                continue
            except OSError:
                continue
            self.known[path] = inode
            try:
                keyboard = _is_keyboard(fd)
            except OSError:
                keyboard = False
            if not keyboard:
                os.close(fd)
                continue
            self.devices[fd] = (path, ScanDecoder())
            print(f"キー入力の監視を開始: {path} ({_device_name(path)})", file=sys.stderr)

    def _read(self, fd):
        path, decoder = self.devices[fd]
        try:
            data = os.read(fd, EVENT.size * 64)
        except BlockingIOError:
            return
        except OSError:   # 抜かれた
            del self.devices[fd]
            self.known.pop(path, None)
            os.close(fd)
            print(f"キー入力の監視を終了 (切断): {path}", file=sys.stderr)
            return
        for sec, usec, kind, code, value in EVENT.iter_unpack(data):
            if kind == EV_SYN and code == SYN_DROPPED:
                decoder.reset()
            elif kind == EV_KEY and value == 1:
                barcode = decoder.press(code, sec + usec / 1e6)
                if barcode:
                    self.on_scan(barcode)
