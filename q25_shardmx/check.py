
"""公开检查：行为一致 / 分片粒度无关 / 非法被拒 / 峰值内存 / 吞吐。"""
import gc
import random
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

MEM_MAX = 131072
KEYS = ("rows", "ids", "min_sum", "max_sum", "span_sum", "max_rows")
MAXSH = 64


def exact(shards):
    """第二条参照：按编号落表逐片累积极值（与只读参照的逐编号重扫不同）。"""
    lo = {}
    hi = {}
    cnt = {}
    for sh in shards:
        for k, a, b in sh:
            c = cnt.get(k)
            if c is None:
                cnt[k] = 1
                lo[k] = a
                hi[k] = b
            else:
                cnt[k] = c + 1
                if a < lo[k]:
                    lo[k] = a
                if b > hi[k]:
                    hi[k] = b
    rows = 0
    for c in cnt.values():
        rows += c
    min_sum = 0
    max_sum = 0
    span_sum = 0
    for k in cnt:
        min_sum += lo[k]
        max_sum += hi[k]
        span_sum += hi[k] - lo[k]
    max_rows = 0
    for c in cnt.values():
        if c > max_rows:
            max_rows = c
    return {"rows": rows, "ids": len(cnt), "min_sum": min_sum, "max_sum": max_sum,
            "span_sum": span_sum, "max_rows": max_rows}


def verify(got, exp, tag):
    if not isinstance(got, dict):
        fail("%s 返回值不是字典" % tag)
    for k in KEYS:
        if got.get(k) != exp[k]:
            fail("%s %s=%r 期望 %r" % (tag, k, got.get(k), exp[k]))


def main():
    # 一、形态矩阵：三条实现逐项一致
    for case in cases.PUBLIC[:-2]:
        sh = cases.shards(case, 7)
        exp = exact(sh)
        verify(core.merge(sh), exp, case)
        verify(witness.merge(sh), exp, case + "/两条参照之间")

    # 二、分片粒度与次序无关：同一份行换六种切法、正序与反序各算一遍
    rows = cases.rowset(random.Random(5), 300, 0, 500)
    base = exact([rows])
    for k in (1, 2, 5, 11, 20, 60):
        cut = cases.cut(rows, k)
        verify(core.merge(cut), base, "粒度%d" % k)
        verify(core.merge(list(reversed(cut))), base, "反序%d" % k)
        verify(witness.merge(cut), base, "粒度%d/参照" % k)

    # 三、空与单行
    verify(core.merge([]),
           {"rows": 0, "ids": 0, "min_sum": 0, "max_sum": 0, "span_sum": 0,
            "max_rows": 0}, "空输入")
    verify(core.merge([[(4, 7, 9)], [(4, 2, 3)], [(4, 7, 9)]]),
           {"rows": 3, "ids": 1, "min_sum": 2, "max_sum": 9, "span_sum": 7,
            "max_rows": 3}, "单编号")

    # 四、非法输入被拒绝且之后同一入口仍正确
    try:
        core.merge([[(9, 1, 2), (3, 4, 5)]])
        fail("未按编号非降序的分片未被拒绝")
    except ValueError:
        pass
    try:
        core.merge([[(1, 5, 4)]])
        fail("最小值大于最大值的行未被拒绝")
    except ValueError:
        pass
    try:
        core.merge([[(1 << 16, 0, 1)]])
        fail("编号越界的分片未被拒绝")
    except ValueError:
        pass
    try:
        core.merge([[] for _ in range(MAXSH + 1)])
        fail("分片数超限未被拒绝")
    except ValueError:
        pass
    clean = cases.shards("mixed", 7)
    verify(core.merge(clean), exact(clean), "非法之后复算")

    # 五、资源：768 行单次调用新增内存峰值不超过 128 KB
    big = cases.shards("big", 5)
    exp_big = exact(big)
    core.merge(big)
    got, peak = peak_of(lambda: core.merge(big))
    verify(got, exp_big, "大剖面")
    if peak > MEM_MAX:
        fail("单次调用新增内存峰值 %d 字节超过 %d" % (peak, MEM_MAX))

    # 六、吞吐：不低于只读参照的 20 倍
    perf = cases.shards("perf", 12)
    exp_perf = exact(perf)
    core.merge(perf)
    tb, tn = best_pair(lambda: witness.merge(perf), lambda: core.merge(perf))
    verify(core.merge(perf), exp_perf, "吞吐档")
    ratio = tb / max(tn, 1e-9)
    if ratio < ACCEL:
        fail("吞吐只有只读参照的 %.2f 倍（参照 %.2f ms，当前 %.3f ms）"
             % (ratio, tb * 1e3, tn * 1e3))

    import bench
    bench.main()
    print("OK shardmx")
    sys.exit(0)


if __name__ == "__main__":
    main()
