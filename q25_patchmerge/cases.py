
"""补丁流与基础文档构造（按种子生成；公开检查侧另有未公开的重放与切分构造）。

补丁记录：长度前缀 u16 小端 L + L 字节正文；正文第一个字节是操作码（1 替换 / 2 删除），
随后是行号 u16 小端，替换时其余 L-3 字节是新内容，删除时正文必须为空。
"""
import random
import struct

NLINES = 2048
MAXPATCH = 4096
MAXBODY = 64
PUBLIC = ("empty", "single", "replace", "delete", "conflict", "replay",
          "badop", "badlen", "mixed", "full", "big")


def base_doc(seed=7):
    """基础文档：2048 行，行间以换行分隔，行内不含换行。"""
    lines = []
    for i in range(NLINES):
        n = 8 + (i % 13)
        lines.append(bytes([0x61 + (i % 26)]) * n)
    return b"\n".join(lines), NLINES


def patch(op, line, body=b""):
    payload = bytes([op]) + struct.pack("<H", line) + bytes(body)
    return struct.pack("<H", len(payload)) + payload


def bad_len(n):
    return struct.pack("<H", n)


def stream(case="mixed", seed=7):
    """返回 (补丁流字节串, 条数)。"""
    rnd = random.Random(seed)
    parts = []
    if case == "empty":
        pass
    elif case == "single":
        parts.append(patch(1, 3, b"one"))
    elif case == "replace":
        for i in range(20):
            parts.append(patch(1, i * 7, bytes([0x30 + i]) * (4 + i)))
    elif case == "delete":
        for i in range(20):
            parts.append(patch(2, 900 + i))
    elif case == "conflict":
        parts.append(patch(1, 5, b"aaa"))
        parts.append(patch(1, 5, b"bbb"))
        parts.append(patch(1, 6, b"ccc"))
        parts.append(patch(2, 6))
        parts.append(patch(2, 7))
    elif case == "replay":
        for i in range(5):
            parts.append(patch(1, 11, b"same"))
            parts.append(patch(1, 11, b"same"))
            parts.append(patch(2, 12))
            parts.append(patch(2, 12))
    elif case == "badop":
        parts.append(patch(3, 4, b"zz"))
        parts.append(patch(1, 4, b"ok"))
        parts.append(patch(9, 5))
        parts.append(patch(1, 5, b"ok2"))
    elif case == "badlen":
        parts.append(bad_len(0))
        parts.append(bad_len(1025))
        parts.append(patch(1, 8, b"fine"))
        parts.append(patch(1, 2000, b"oob"))
    elif case == "mixed":
        for i in range(40):
            m = i % 8
            line = (i * 13) % NLINES
            if m == 3:
                parts.append(patch(3, line, b"x"))
            elif m == 6:
                parts.append(patch(2, line, b"no"))
            else:
                parts.append(patch(1, line, bytes([0x41 + (i % 26)]) * (2 + i % 9)))
    elif case == "full":
        for i in range(MAXPATCH):
            line = i % NLINES
            parts.append(patch(1, line, bytes([0x41 + (line % 26)]) * (2 + line % 7)))
    elif case == "big":
        for i in range(160):
            parts.append(patch(1, (i * 3) % NLINES, bytes([0x41 + (i % 26)]) * MAXBODY))
    else:
        raise ValueError(case)
    blob = b"".join(parts)
    return blob, len(parts)


def split(data, mode="whole", seed=7, k=2):
    """把补丁流切成片段列表（whole / byte / even / random）。"""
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
