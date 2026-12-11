"""成对采样的在线协方差（现象：同一批样本换一种切块方式，协方差与方差定点后的末几位
就漂移，负相关还会算成相反符号；样本多的批慢得不成比例）。

样本是两字节一组：(x, y) 各为单字节无符号整数 0..255，按任意分片到达，样本可以跨片段。
记 n 为样本数、sx 与 sy 为两向之和、sxy 为两向乘积之和、sxx 为第一向平方和。
协方差定点值 = 10^6 * (n * sxy - sx * sy) / (n * (n - 1)) 向下取整；
第一向方差定点值 = 10^6 * (n * sxx - sx * sx) / (n * (n - 1)) 向下取整；
向下取整对负数向负无穷方向取整。n < 2 时两个定点值都是 0。
流尾剩下的半个样本静默丢弃，不计入样本数。

返回 {"n", "sx", "sy", "sxx", "sxy", "cov_ppm", "varx_ppm"}（空流各项为 0）。

非法输入：片段不是字节串（bytes/bytearray），或整条流的字节数超过 2097152，抛 ValueError。

实现要点
--------
* 全程只用精确整数累加，定点值在最后用一次 ``//`` 算出（Python 的 ``//`` 对负数向
  负无穷取整，与题设一致），不使用浮点或在线递推，因此任意切分、任意到达顺序结果逐项相同，
  负相关的符号由整数分子自然保留。
* 跨片只缓存至多一个未配对字节（``pending``，用 -1 表示无残留）；每个字节恰好被消费一次，
  不会因切点落在样本中间而重计或漏计。流尾残留的单字节静默丢弃。
* 已对齐的区段按 ``_BLOCK_PAIRS`` 个样本切块，用步长切片得到紧凑的 x/y 字节通道
  （每块至多 ``2 * _BLOCK_PAIRS`` 字节，块结束即释放），再交给
  ``sum(map(...))`` 在 C 层完成求和与乘积归约；平方和查 256 项不可变平方表，
  避免逐样本 Python 循环和大量临时乘积整数。额外峰值内存为 O(块大小) 的常数。
* 除模块级不可变常量外没有任何可变全局状态，``cov`` 是纯函数式入口，可被多线程并发调用。
"""

from operator import mul

__all__ = ("cov",)

MAX_BYTES = 1 << 21  # 2097152：整条流的字节数上限
_PPM_SCALE = 1_000_000
_BLOCK_PAIRS = 768  # 每块处理的样本对数；块内通道副本 ≤ 768 字节/条

# 256 个单字节值的平方，预生成共享整数；只读常量，不随调用分配。
_SQUARES = tuple(i * i for i in range(256))
_square_at = _SQUARES.__getitem__


def cov(chunks):
    """chunks: 可迭代的字节片段（任意切分，每片可为空，样本可跨片段）。"""
    n = 0
    sx = 0
    sy = 0
    sxx = 0
    sxy = 0
    pending = -1  # 跨片残留的首字节；-1 表示当前没有半个样本
    total_bytes = 0

    sq = _square_at
    product = mul
    squares = _SQUARES
    block = _BLOCK_PAIRS
    max_bytes = MAX_BYTES

    for chunk in chunks:
        # 与只读参照一致：只接受 bytes / bytearray，其余类型拒绝。
        if not isinstance(chunk, (bytes, bytearray)):
            raise ValueError("分片不是字节串")

        length = len(chunk)
        total_bytes += length
        if total_bytes > max_bytes:
            raise ValueError("整条流的字节数超过上限 2097152")

        start = 0
        if pending >= 0:
            if length:
                # 上一片流尾剩下的 x 与本片第一个字节 y 配成一对。
                x = pending
                y = chunk[0]
                n += 1
                sx += x
                sy += y
                sxx += squares[x]
                sxy += x * y
                pending = -1
                start = 1
            # 空片段不携带字节，拼对状态保持不变。

        remaining = length - start
        pairs = remaining // 2  # 本片可在对齐网格上完整配出的对数

        # 分块做紧凑通道归约：切片是每块内的小副本，峰值内存与整条流长度无关。
        k = 0
        while k < pairs:
            q = k + block
            if q > pairs:
                q = pairs
            base = start + 2 * k
            xb = chunk[base:start + 2 * q:2]
            yb = chunk[base + 1:start + 2 * q:2]

            count = q - k
            n += count
            sx += sum(xb)
            sy += sum(yb)
            sxx += sum(map(sq, xb))
            sxy += sum(map(product, xb, yb))

            k = q

        # 本片对齐区段后若还剩一个字节，它是下一对的首字节，留到下一片。
        if remaining - 2 * pairs == 1:
            pending = chunk[start + 2 * pairs]

    if n < 2:
        return {"n": n, "sx": sx, "sy": sy, "sxx": sxx, "sxy": sxy,
                "cov_ppm": 0, "varx_ppm": 0}

    denom = n * (n - 1)
    cov_ppm = (_PPM_SCALE * (n * sxy - sx * sy)) // denom
    varx_ppm = (_PPM_SCALE * (n * sxx - sx * sx)) // denom

    return {"n": n, "sx": sx, "sy": sy, "sxx": sxx, "sxy": sxy,
            "cov_ppm": cov_ppm, "varx_ppm": varx_ppm}
