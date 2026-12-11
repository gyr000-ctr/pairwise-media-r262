
"""公开检查：行为一致 / 任意切分等价 / 非法被拒 / 峰值内存 / 吞吐。"""
import gc
import sys
import time
import tracemalloc
from operator import mul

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

MAXBYTES = 1 << 21
KEYS = ("n", "sx", "sy", "sxx", "sxy", "cov_ppm", "varx_ppm")


def exact(blob):
    """第二条参照：两向整段切片求和后一次取整（与只读参照的逐样本有理数累加不同）。"""
    n = len(blob) // 2
    data = blob[:2 * n]
    a = data[0::2]
    b = data[1::2]
    sx = sum(a)
    sy = sum(b)
    sxx = sum(map(mul, a, a))
    sxy = sum(map(mul, a, b))
    if n < 2:
        return {"n": n, "sx": sx, "sy": sy, "sxx": sxx, "sxy": sxy,
                "cov_ppm": 0, "varx_ppm": 0}
    d = n * (n - 1)
    return {"n": n, "sx": sx, "sy": sy, "sxx": sxx, "sxy": sxy,
            "cov_ppm": (1000000 * (n * sxy - sx * sy)) // d,
            "varx_ppm": (1000000 * (n * sxx - sx * sx)) // d}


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

    got = core.cov(it())
    if n["k"] > len(parts):
        fail("片段被重复消费")
    return got


def main():
    # 一、形态与任意切分：三条实现逐项一致
    for case in cases.PUBLIC[:-2]:
        data, n = cases.stream(case, 7)
        exp = exact(data)
        if exp["n"] != n:
            fail("%s 语料自述样本数与参照不符" % case)
        verify(witness.cov([data]), exp, case + "/两条参照之间")
        for mode, k in (("whole", 0), ("byte", 0), ("even", 3), ("random", 2),
                        ("random", 9), ("random", 700)):
            parts = cases.split(data, mode, seed=k + 4, k=k)
            verify(feed(parts), exp, "%s/%s%d" % (case, mode, k))
            verify(witness.cov(parts), exp, "%s/%s%d/参照" % (case, mode, k))

    # 二、分片粒度无关与交错：同一批样本换六种切法结果逐项相同
    data, _n = cases.stream("corr", 5)
    base = exact(data)
    for mode, k in (("whole", 0), ("even", 2), ("even", 7), ("even", 61),
                    ("random", 3), ("random", 40)):
        verify(core.cov(cases.split(data, mode, seed=5, k=k)), base,
               "粒度/%s%d" % (mode, k))
    other, _n = cases.stream("anticorr", 9)
    eo = exact(other)
    for r in range(2):
        verify(core.cov([data]), base, "交错%d/a" % r)
        verify(core.cov([other]), eo, "交错%d/b" % r)

    # 三、奇数长度与单样本
    verify(core.cov([b"\x07\x09\x05"]),
           {"n": 1, "sx": 7, "sy": 9, "sxx": 49, "sxy": 63, "cov_ppm": 0,
            "varx_ppm": 0}, "单样本带残量")
    verify(core.cov([]),
           {"n": 0, "sx": 0, "sy": 0, "sxx": 0, "sxy": 0, "cov_ppm": 0,
            "varx_ppm": 0}, "空流")
    verify(core.cov([b"\x02", b"\x04\x03", b"\x05"]), exact(b"\x02\x04\x03\x05"),
           "跨三片成对")

    # 四、非法输入被拒绝且之后同一入口仍正确
    try:
        core.cov([b"\x01\x02", 17])
        fail("非字节串片段未被拒绝")
    except ValueError:
        pass
    try:
        core.cov([b"\x01\x02" * (MAXBYTES // 2 + 1)])
        fail("超过长度上限的流未被拒绝")
    except ValueError:
        pass
    verify(core.cov([data]), base, "非法之后复算")

    # 五、资源：约 100 万字节的流单次调用新增内存峰值不超过 4 KB
    big, bn = cases.stream("big", 5)
    exp_big = exact(big)
    got, peak = peak_of(lambda: core.cov([big]))
    verify(got, exp_big, "大流")
    if got["n"] != bn:
        fail("大流样本数 %r 期望 %d" % (got["n"], bn))
    if peak > MEM_MAX:
        fail("单次调用新增内存峰值 %d 字节超过 %d" % (peak, MEM_MAX))

    # 六、吞吐：不低于只读参照的 20 倍
    mid, _n = cases.stream("mid", 12)
    parts = cases.split(mid, "even", k=5)
    core.cov(parts)
    tb, tn = best_pair(lambda: witness.cov(parts), lambda: core.cov(parts))
    verify(core.cov(parts), exact(mid), "吞吐档")
    ratio = tb / max(tn, 1e-9)
    if ratio < ACCEL:
        fail("吞吐只有只读参照的 %.2f 倍（参照 %.2f ms，当前 %.3f ms）"
             % (ratio, tb * 1e3, tn * 1e3))

    import bench
    bench.main()
    print("OK onlinecov")
    sys.exit(0)


if __name__ == "__main__":
    main()
