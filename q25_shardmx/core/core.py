
"""分片极值归并（现象：分片数与到达次序一变，逐参数的最小值、最大值与跨度就对不上，
同一编号散落在多个分片时被少算一次，分片一多就慢得不成比例）。

一次归并的输入是若干分片；每个分片是按参数编号非降序排列的 (编号, 局部最小值, 局部最大值)
序列，局部最小值与最大值取 0..255 的整数且最小值不大于最大值；编号取 0..65534。
同一编号可以出现在多个分片里，同一分片可以被重放（内容相同），分片次序任意。

返回 {"rows", "ids", "min_sum", "max_sum", "span_sum", "max_rows"}：
被接受的行数（含重复）、不同编号数、逐编号全局最小值之和、全局最大值之和、
逐编号跨度（全局最大值 - 全局最小值）之和、单编号出现行数的最大值
（空输入各项为 0）。

非法输入：分片数超过 64、某分片未按编号非降序、编号越界、最小值大于最大值、
取值超出 0..255，抛 ValueError。
"""

MAX_SHARDS = 64
MAX_ID = 65534
MAX_VAL = 255
_BAD_SHAPE = TypeError


def merge(shards):
    """shards: 分片序列，每片是按编号非降序的 (编号, 局部最小值, 局部最大值) 序列。

    实现：先逐片校验并把行铺平成一份引用列表，再一次排序后线性扫描归并。
    只读输入、不留下逐编号字典，新增内存只有铺平列表本身；重放/乱序天然被排序抹平，
    同一编号散落在多少片里都只按行累加，不会漏算。
    """
    try:
        n = len(shards)
    except TypeError:
        # 允许分片序列是任意一次性可迭代对象
        shards = list(shards)
        n = len(shards)
    if n > MAX_SHARDS:
        raise ValueError("分片数超过上限")

    flat = []
    try:
        for sh in shards:
            if not isinstance(sh, (list, tuple)):
                sh = list(sh)
            prev = -1
            for row in sh:
                k = row[0]
                # 编号：非降序且落在 0..65534
                if k < prev or k < 0 or k > MAX_ID:
                    raise ValueError("分片未按编号非降序或编号越界")
                a = row[1]
                b = row[2]
                # 局部极值：0..255 且最小值不大于最大值
                if a < 0 or a > b or b > MAX_VAL:
                    raise ValueError("局部极值越界或最小值大于最大值")
                prev = k
            flat.extend(sh)
    except _BAD_SHAPE:
        # 碎片本身不可迭代，或某行不是三元组
        raise ValueError("分片或行形状不合法") from None
    except IndexError:
        raise ValueError("行不是 (编号, 最小值, 最大值)") from None

    if not flat:
        return {"rows": 0, "ids": 0, "min_sum": 0, "max_sum": 0,
                "span_sum": 0, "max_rows": 0}

    flat.sort()

    # 排序后同一编号的行必然相邻：逐段归并极值并数行数。
    rows = len(flat)
    ids = 0
    min_sum = 0
    max_sum = 0
    span_sum = 0
    max_rows = 0
    i = 0
    while i < rows:
        row = flat[i]
        key = row[0]
        lo = row[1]
        hi = row[2]
        j = i + 1
        while j < rows:
            nxt = flat[j]
            k = nxt[0]
            if k != key:
                break
            v = nxt[1]
            if v < lo:
                lo = v
            v = nxt[2]
            if v > hi:
                hi = v
            j += 1
        cnt = j - i
        ids += 1
        min_sum += lo
        max_sum += hi
        span_sum += hi - lo
        if cnt > max_rows:
            max_rows = cnt
        i = j

    return {"rows": rows, "ids": ids, "min_sum": min_sum, "max_sum": max_sum,
            "span_sum": span_sum, "max_rows": max_rows}
