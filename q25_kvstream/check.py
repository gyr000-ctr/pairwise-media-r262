
"""公开检查：行为一致 / 任意切分等价 / 非法被拒 / 峰值内存 / 吞吐。"""
import gc
import sys
import time
import tracemalloc

import cases
import core
import witness

REL = 1e-12
MEM_MAX = 4096
ACCEL = 20.0


def fail(msg):
    print("FAIL %s" % msg)
    sys.exit(1)


def best_pair(a, b, reps=3):
    """当前实现与只读参照交错计时，各取最小值，抵消机器抖动。"""
    gc.disable()
    try:
        ta = float("inf")
        tb = float("inf")
        for _ in range(reps):
            t0 = time.perf_counter()
            a()
            dt = time.perf_counter() - t0
            if dt < ta:
                ta = dt
            t0 = time.perf_counter()
            b()
            dt = time.perf_counter() - t0
            if dt < tb:
                tb = dt
        return ta, tb
    finally:
        gc.enable()


def peak_of(fn):
    tracemalloc.start()
    tracemalloc.reset_peak()
    r = fn()
    _cur, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return r, peak

MAXREC = 512
MAXBYTES = 1 << 20
KEYS = ("records", "invalid", "value_bytes", "max_value", "key_sum", "distinct_keys")


def exact(blob):
    """第二条参照：整段一次结算，前缀越界只前进 2 字节（与只读参照的逐字节攒齐不同）。"""
    n = len(blob)
    pos = 0
    records = invalid = 0
    value_bytes = max_value = key_sum = 0
    seen = [0] * 256
    distinct = 0
    while pos + 2 <= n:
        L = blob[pos] | (blob[pos + 1] << 8)
        if L < 1 or L > MAXREC:
            invalid += 1
            pos += 2
            continue
        end = pos + 2 + L
        if end > n:
            break
        k = blob[pos + 2]
        if k < 33 or k > 126:
            invalid += 1
            pos = end
            continue
        records += 1
        vlen = L - 1
        value_bytes += vlen
        if vlen > max_value:
            max_value = vlen
        key_sum += k
        if not seen[k]:
            seen[k] = 1
            distinct += 1
        pos = end
    return {"records": records, "invalid": invalid, "value_bytes": value_bytes,
            "max_value": max_value, "key_sum": key_sum, "distinct_keys": distinct}


def verify(got, exp, tag):
    if not isinstance(got, dict):
        fail("%s 返回值不是字典" % tag)
    for k in KEYS:
        if got.get(k) != exp[k]:
            fail("%s %s=%r 期望 %r" % (tag, k, got.get(k), exp[k]))


def feed(parts):
    n = {"k": 0}

    def it():
        for p in parts:
            n["k"] += 1
            yield p

    got = core.parse(it())
    if n["k"] > len(parts):
        fail("片段被重复消费")
    return got


def both(blob, tag):
    exp = exact(blob)
    verify(witness.parse([blob]), exp, tag + "/两条参照之间")
    return exp


def main():
    # 一、各类语料与任意切分：三条实现逐项一致
    for case in cases.PUBLIC[:-3]:
        blob, nbytes = cases.stream(case, 7)
        if len(blob) != nbytes:
            fail("%s 语料自述字节数与实际不符" % case)
        exp = both(blob, case)
        for mode, k in (("whole", 0), ("byte", 0), ("even", 3), ("random", 2),
                        ("random", 9), ("random", 400)):
            parts = cases.split(blob, mode, seed=k + 3, k=k)
            verify(feed(parts), exp, "%s/%s%d" % (case, mode, k))
            verify(witness.parse(parts), exp, "%s/%s%d/参照" % (case, mode, k))

    # 二、切点等价：把短流的两处切点都试一遍
    blob, _n = cases.stream("tiny", 19)
    exp = both(blob, "短流")
    n = len(blob)
    for i in range(0, n + 1, 2):
        for j in range(i, n + 1, 5):
            verify(feed([blob[:i], blob[i:j], blob[j:]]), exp, "切点(%d,%d)" % (i, j))

    # 三、状态复位：交错重放不同形态的流，之后整块复算仍一致
    docs = []
    for case in ("mixed", "overlen", "badkey", "noise", "trunc"):
        blob, _n = cases.stream(case, 13)
        docs.append((blob, exact(blob)))
    for r in range(2):
        for blob, exp in docs:
            verify(feed(cases.split(blob, "random", seed=r + 5, k=11)), exp,
                   "交错%d" % r)
    for blob, exp in docs:
        verify(feed([blob]), exp, "交错后整块")

    # 四、非法输入被拒绝且之后同一入口仍正确
    try:
        core.parse([b"\x05\x00", 17])
        fail("非字节串片段未被拒绝")
    except ValueError:
        pass
    try:
        core.parse([b"\x01\x00" + b"a" * (MAXBYTES + 1)])
        fail("超过长度上限的流未被拒绝")
    except ValueError:
        pass
    clean, _n = cases.stream("mixed", 21)
    exp = exact(clean)
    verify(feed([clean]), exp, "非法之后复算")
    verify(feed([clean[:len(clean) // 2]]), exact(clean[:len(clean) // 2]), "截断复算")

    # 五、资源：约 15 万字节的流单次调用新增内存峰值不超过 4 KB
    big, _n = cases.stream("big", 5)
    exp_big = exact(big)
    got, peak = peak_of(lambda: core.parse([big]))
    verify(got, exp_big, "大流")
    if peak > MEM_MAX:
        fail("单次调用新增内存峰值 %d 字节超过 %d" % (peak, MEM_MAX))

    # 六、吞吐：不低于只读参照的 20 倍
    bulk, _n = cases.stream("bulk", 12)
    core.parse([bulk])
    tb, tn = best_pair(lambda: witness.parse([bulk]), lambda: core.parse([bulk]))
    verify(core.parse([bulk]), exact(bulk), "吞吐档")
    ratio = tb / max(tn, 1e-9)
    if ratio < ACCEL:
        fail("吞吐只有只读参照的 %.2f 倍（参照 %.2f ms，当前 %.3f ms）"
             % (ratio, tb * 1e3, tn * 1e3))

    import bench
    bench.main()
    print("OK kvstream")
    sys.exit(0)


if __name__ == "__main__":
    main()
