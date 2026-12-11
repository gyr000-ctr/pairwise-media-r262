
"""公开检查：行为一致 / 任意切分与重放等价 / 非法被拒 / 峰值内存 / 吞吐。"""
import gc
import sys
import time
import tracemalloc
import zlib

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
MAXPATCH = 4096
KEYS = ("applied", "replayed", "conflicts", "invalid", "out_len", "out_sig")


def exact(blob, base):
    """第二条参照：按行号分组落表后再决定每行去留（与只读参照的逐行重扫不同）。"""
    nl = base.count(b"\n") + 1
    groups = {}
    invalid = 0
    count = 0
    pos = 0
    n = len(blob)
    while pos + 2 <= n:
        L = blob[pos] | (blob[pos + 1] << 8)
        if L < 3 or L > 1024:
            invalid += 1
            pos += 2
            continue
        end = pos + 2 + L
        if end > n:
            break
        count += 1
        if count > MAXPATCH:
            raise ValueError("补丁条数超过上限")
        op = blob[pos + 2]
        line = blob[pos + 3] | (blob[pos + 4] << 8)
        body = blob[pos + 5:end]
        pos = end
        if op < 1 or op > 2 or line >= nl or (op == 2 and body):
            invalid += 1
            continue
        groups.setdefault(line, []).append(bytes([op]) + body)
    lines = base.split(b"\n")
    replayed = 0
    conflicts = 0
    applied = 0
    out = []
    for i in range(nl):
        seq = groups.get(i)
        if not seq:
            out.append(lines[i])
            continue
        first = seq[0]
        bad = False
        for s in seq[1:]:
            if s == first:
                replayed += 1
            else:
                bad = True
                conflicts += 1
                break
        if bad:
            out.append(lines[i])
            continue
        if first[0] == 2:
            applied += 1
        else:
            out.append(first[1:])
            applied += 1
    doc = b"\n".join(out)
    return {"applied": applied, "replayed": replayed, "conflicts": conflicts,
            "invalid": invalid, "out_len": len(doc), "out_sig": zlib.crc32(doc)}


def verify(got, exp, tag):
    if not isinstance(got, dict):
        fail("%s 返回值不是字典" % tag)
    for k in KEYS:
        if got.get(k) != exp[k]:
            fail("%s %s=%r 期望 %r" % (tag, k, got.get(k), exp[k]))


def main():
    base, nl = cases.base_doc(7)
    if base.count(b"\n") + 1 != nl:
        fail("语料自述行数与基础文档不符")

    # 一、形态与任意切分：三条实现逐项一致
    for case in cases.PUBLIC[:-2]:
        blob, npat = cases.stream(case, 7)
        exp = exact(blob, base)
        verify(witness.apply([blob], base), exp, case + "/两条参照之间")
        for mode, k in (("whole", 0), ("byte", 0), ("even", 3), ("random", 2),
                        ("random", 9), ("random", 500)):
            parts = cases.split(blob, mode, seed=k + 6, k=k)
            verify(core.apply(parts, base), exp, "%s/%s%d" % (case, mode, k))

    # 二、重放与次序无关：同一批补丁重复到达、次序打乱，结果逐项相同
    blob, _n = cases.stream("mixed", 5)
    base_exp = exact(blob, base)
    tripled = exact(blob * 3, base)
    doubled = cases.split(blob, "whole") * 3
    verify(core.apply(doubled, base), tripled, "整体重放三遍")
    for mode, k in (("even", 2), ("even", 17), ("random", 4), ("random", 61)):
        verify(core.apply(cases.split(blob, mode, seed=5, k=k), base), base_exp,
               "次序/%s%d" % (mode, k))

    # 三、冲突与删除的边界
    def one(parts):
        return core.apply(parts, base)

    if one([cases.patch(1, 0, b"zz")])["applied"] != 1:
        fail("单行替换的生效行数不对")
    if one([cases.patch(2, 0)])["conflicts"] != 0:
        fail("单行删除被记成冲突")
    if one([cases.patch(2, 0)])["out_len"] != len(base) - 9:
        fail("单行删除后的结果长度不对")
    if one([cases.patch(1, 0, b"a"), cases.patch(1, 0, b"b")])["conflicts"] != 1:
        fail("同行冲突未被记下")
    if one([cases.patch(1, 0, b"a"), cases.patch(1, 0, b"a")])["replayed"] != 1:
        fail("同行重放未被记下")
    verify(one([]), exact(b"", base), "空补丁流")

    # 四、非法输入被拒绝且之后同一入口仍正确
    try:
        core.apply([b"\x03\x00", 17], base)
        fail("非字节串片段未被拒绝")
    except ValueError:
        pass
    try:
        core.apply([b"\x03\x00\x01\x00"], "not-bytes")
        fail("非字节串基础文档未被拒绝")
    except ValueError:
        pass
    try:
        core.apply([cases.patch(1, i % nl, b"q") for i in range(MAXPATCH + 1)], base)
        fail("补丁条数超过上限未被拒绝")
    except ValueError:
        pass
    clean, _n = cases.stream("mixed", 11)
    exp_clean = exact(clean, base)
    verify(core.apply([clean], base), exp_clean, "非法之后复算")

    # 五、资源：160 条长正文补丁单次调用新增内存峰值不超过 128 KB
    big, _n = cases.stream("big", 5)
    exp_big = exact(big, base)
    core.apply([big], base)
    got, peak = peak_of(lambda: core.apply([big], base))
    verify(got, exp_big, "大补丁流")
    if peak > MEM_MAX:
        fail("单次调用新增内存峰值 %d 字节超过 %d" % (peak, MEM_MAX))

    # 六、吞吐：不低于只读参照的 20 倍
    full, _n = cases.stream("full", 12)
    parts = cases.split(full, "even", k=8)
    exp_full = exact(full, base)
    core.apply(parts, base)
    tb, tn = best_pair(lambda: witness.apply(parts, base),
                       lambda: core.apply(parts, base))
    verify(core.apply(parts, base), exp_full, "吞吐档")
    ratio = tb / max(tn, 1e-9)
    if ratio < ACCEL:
        fail("吞吐只有只读参照的 %.2f 倍（参照 %.2f ms，当前 %.3f ms）"
             % (ratio, tb * 1e3, tn * 1e3))

    import bench
    bench.main()
    print("OK patchmerge")
    sys.exit(0)


if __name__ == "__main__":
    main()
