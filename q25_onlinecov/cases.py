
"""成对样本流构造（按种子生成；公开检查侧另有未公开的切分构造）。"""
import random

MAXBYTES = 1 << 21
PUBLIC = ("empty", "one", "flat", "corr", "anticorr", "noise", "mid", "big")


def stream(case="noise", seed=7):
    """返回 (字节串, 样本数)。"""
    rnd = random.Random(seed)
    if case == "empty":
        data = b""
    elif case == "one":
        data = b"\x07\x09"
    elif case == "flat":
        data = bytes([5, 5]) * 400
    elif case == "corr":
        data = bytes(b for i in range(600) for b in ((i * 3) & 0xFF, (i * 2 + 1) & 0xFF))
    elif case == "anticorr":
        data = bytes(b for i in range(500) for b in ((i * 5) & 0xFF, 255 - ((i * 5) & 0xFF)))
    elif case == "noise":
        data = bytes(rnd.randrange(0, 256) for _ in range(2 * 2048))
    elif case in ("mid", "big"):
        n = {"mid": 16384, "big": 524288}[case]
        data = rnd.randbytes(2 * n)
    else:
        raise ValueError(case)
    return data, len(data) // 2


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
