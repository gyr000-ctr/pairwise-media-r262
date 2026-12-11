
"""分片极值剖面构造（按种子生成；公开检查侧另有未公开的分片切法）。

每个分片是按参数编号非降序排列的 (编号, 局部最小值, 局部最大值) 序列。
"""
import random

MAXSH = 64
MAXID = 65534
PUBLIC = ("empty", "single", "overlap", "duprows", "multi", "mixed", "perf", "big")


def rowset(rnd, n, lo, hi):
    ids = sorted(rnd.randrange(lo, hi) for _ in range(n))
    out = []
    for k in ids:
        a = rnd.randrange(0, 256)
        b = rnd.randrange(0, 256)
        out.append((k, a if a <= b else b, b if a <= b else a))
    return out


def cut(rows_, k):
    """把一份有序行按连续区间切成不超过 k 片（每片仍有序）。"""
    n = len(rows_)
    if k <= 1 or n == 0:
        return [list(rows_)]
    step = -(-n // k)
    return [list(rows_[i:i + step]) for i in range(0, n, step)]


def shards(case="multi", seed=7):
    """返回分片列表。"""
    rnd = random.Random(seed)
    if case == "empty":
        return []
    if case == "single":
        return cut(rowset(rnd, 40, 0, 30), 1)
    if case == "overlap":
        out = []
        for i in range(8):
            out.extend(cut(rowset(rnd, 50, 0, 60), 1))
        return out
    if case == "duprows":
        base = rowset(rnd, 30, 0, 25)
        out = []
        for i in range(6):
            out.extend(cut(base, 1))
        return out
    if case == "multi":
        out = []
        for i in range(10):
            out.extend(cut(rowset(rnd, 45, i * 20, 220), 2))
        return out
    if case == "mixed":
        out = []
        for i in range(6):
            out.extend(cut(rowset(rnd, 40, 0, 90), 3))
        out.extend(cut(rowset(rnd, 20, 0, 12), 1))
        return out
    if case == "perf":
        out = []
        for i in range(16):
            out.extend(cut(rowset(rnd, 64, 0, 60000), 1))
        return out
    if case == "big":
        out = []
        for i in range(24):
            out.extend(cut(rowset(rnd, 32, 0, 50000), 1))
        return out
    raise ValueError(case)


def flatten(shards_):
    out = []
    for sh in shards_:
        out.extend(sh)
    return out
