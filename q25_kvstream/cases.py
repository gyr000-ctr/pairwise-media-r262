
"""键值记录流构造（按种子生成；公开检查侧另有未公开的畸形与切分构造）。

线上格式：长度前缀 u16 小端 + 正文；正文第一个字节是键（33..126），其余为值。
"""
import random
import struct

MAXREC = 512
PUBLIC = ("empty", "one", "tiny", "maxrec", "reclen0", "overlen", "badkey",
          "noise", "mixed", "trunc", "bulk", "big", "mid")


def record(key, value=b""):
    body = bytes([key]) + bytes(value)
    return struct.pack("<H", len(body)) + body


def bad_len(n):
    """长度前缀越界：后面没有正文。"""
    return struct.pack("<H", n)


def badkey(rnd, size):
    """前缀合法但键不在 33..126。"""
    body = bytes([0x1F]) + bytes(rnd.randrange(0x21, 0x7F) for _ in range(size))
    return struct.pack("<H", len(body)) + body


def stream(case="mixed", seed=7):
    """返回 (字节串, 字节数)。"""
    rnd = random.Random(seed)
    if case == "empty":
        blob = b""
    elif case == "one":
        blob = record(65, b"hello")
    elif case == "tiny":
        blob = b"".join([record(33, b""), record(65, b"ab"), record(126, b"xyz")])
    elif case == "maxrec":
        blob = b"".join(record((33, 126, 65)[i % 3], b"\x41" * 511) for i in range(4))
    elif case == "reclen0":
        blob = bad_len(0) + record(65, b"ok1") + record(70, b"ok2")
    elif case == "overlen":
        blob = bad_len(513) + record(65, b"ok") + bad_len(65535) + record(66, b"ok")
    elif case == "badkey":
        blob = badkey(rnd, 9) + record(65, b"a") + badkey(rnd, 3) + record(66, b"bb")
    elif case == "noise":
        blob = (bytes(rnd.randrange(0x21, 0x7F) for _ in range(16))
                + record(65, b"z") + b"\x00\x00")
    elif case == "mixed":
        parts = []
        for i in range(30):
            m = i % 10
            if m == 3:
                parts.append(bad_len(0))
            elif m == 7:
                parts.append(badkey(rnd, (i * 13) % 200))
            else:
                key = 33 + (i * 7) % 94
                parts.append(record(key, bytes(rnd.randrange(0x21, 0x7F)
                                               for _ in range((i * 37) % 300))))
        blob = b"".join(parts)
    elif case == "trunc":
        good = b"".join(record(65 + i, b"\x41" * (30 + i)) for i in range(3))
        blob = good + record(66, b"\x42" * 40)[:10]
    elif case in ("bulk", "big", "mid"):
        n, size = {"bulk": (600, 480), "big": (400, 380), "mid": (200, 60)}[case]
        parts = []
        for i in range(n):
            key = 33 + (i * 11) % 94
            parts.append(record(key, bytes([0x41 + (i % 26)]) * size))
        blob = b"".join(parts)
    else:
        raise ValueError(case)
    return blob, len(blob)


def split(data, mode="whole", seed=7, k=2):
    """把字节串切成片段列表（whole / byte / even / random）。"""
    n = len(data)
    if mode == "whole":
        return [data]
    if mode == "byte":
        return [data[i:i + 1] for i in range(n)] or [b""]
    if mode == "even":
        step = max(1, n // max(k, 1))
        return [data[i:i + step] for i in range(0, n, step)] or [b""]
    if mode == "random":
        rnd = random.Random(seed)
        m = min(k, max(n - 1, 0))
        cuts = sorted(rnd.sample(range(1, n), m)) if n > 1 else []
        out = []
        prev = 0
        for c in cuts:
            out.append(data[prev:c])
            prev = c
        out.append(data[prev:])
        return out or [b""]
    raise ValueError(mode)
