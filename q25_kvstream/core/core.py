"""长度前缀键值流的切分统计。

线上格式：每条记录 = 长度前缀 u16 小端 L + L 字节正文；正文第一个字节是键，
其余 L-1 字节是值。长度前缀合法范围 1..512，键合法范围 33..126。

扫描规则：顺序读 2 字节长度前缀；前缀不在合法范围时该条被拒（被拒计数加一），丢弃这
2 字节，从下一字节重新读前缀；前缀合法时凑齐 L 字节正文，键不在合法范围时该条被拒
（同理加一）并整条丢弃；流尾凑不齐的记录与前缀是残量，静默丢弃，不计入任何计数。

chunks 是可迭代的字节片段，片段可为空、可任意切分，同一条记录可以跨片段。
返回 {"records", "invalid", "value_bytes", "max_value", "key_sum", "distinct_keys"}：
计入记录数、被拒条数、计入记录的值总字节、最长值字节、键之和、不同键的个数
（空流各项为 0）。

非法输入：片段不是字节串，或整条流的字节数超过 1048576，抛 ValueError。

实现要点：跨片段状态机只缓存至多一条不完整记录（长度前缀 + 未凑齐的正文，≤513 字节），
其余字节直接在调用方给出的片段上流式扫描，不复制、不拼接整条流；不同键的个数用 256 位
位图累计。因此峰值新增内存为常数（数十字节量级），与流长、切法无关。全部为纯函数式
局部状态，无全局可变对象，多线程并发调用互不影响。
"""

_MAXREC = 512
_MAXBYTES = 1 << 20
_MINKEY = 33
_MAXKEY = 126


def parse(chunks):
    """chunks: 可迭代的字节片段（任意切分，每片可为空）。"""
    records = 0
    invalid = 0
    value_bytes = 0
    max_value = 0
    key_sum = 0
    keys = 0

    total = 0
    # 跨片段缓存：只有一条不完整记录（或一个尚未配对的长度前缀低字节）。
    pend = bytearray()
    need = 0  # pend 已含合法前缀时，正文还差的字节数

    maxrec = _MAXREC
    minkey = _MINKEY
    maxkey = _MAXKEY
    for chunk in chunks:
        if not isinstance(chunk, (bytes, bytearray)):
            raise ValueError("片段不是字节串")
        n = len(chunk)
        total += n
        if total > _MAXBYTES:
            raise ValueError("流长度超过上限")
        pos = 0

        # 先把上一片段遗留的不完整记录补齐。
        while pend and pos < n:
            if need:
                take = need
                avail = n - pos
                if take > avail:
                    take = avail
                pend += chunk[pos:pos + take]
                pos += take
                need -= take
                if need == 0:
                    k = pend[2]
                    if minkey <= k <= maxkey:
                        records += 1
                        vl = len(pend) - 3
                        value_bytes += vl
                        if vl > max_value:
                            max_value = vl
                        key_sum += k
                        keys |= 1 << k
                    else:
                        invalid += 1
                    pend.clear()
            else:
                # pend 里只有上片残留的 1 个前缀低字节，补上高字节。
                pend.append(chunk[pos])
                pos += 1
                L = pend[0] | (pend[1] << 8)
                if 1 <= L <= maxrec:
                    need = L
                else:
                    invalid += 1
                    pend.clear()

        # 其余字节直接在片段上扫描，不复制。
        while pos + 2 <= n:
            L = chunk[pos] | (chunk[pos + 1] << 8)
            if 1 <= L <= maxrec:
                end = pos + 2 + L
                if end > n:
                    break
                k = chunk[pos + 2]
                if minkey <= k <= maxkey:
                    records += 1
                    vl = L - 1
                    value_bytes += vl
                    if vl > max_value:
                        max_value = vl
                    key_sum += k
                    keys |= 1 << k
                else:
                    invalid += 1
                pos = end
            else:
                invalid += 1
                pos += 2

        # 片段尾部残留：未配对的前缀低字节（1 字节），或前缀 + 未凑齐的正文
        # （共 2+512 字节以内）。整段拷进 pend，need 记正文还差多少。
        if pos < n:
            rem = n - pos
            pend += chunk[pos:]
            if rem >= 2:
                need = (pend[0] | (pend[1] << 8)) + 2 - rem

    try:
        distinct = keys.bit_count()
    except AttributeError:  # Python < 3.10
        distinct = bin(keys).count("1")

    return {
        "records": records,
        "invalid": invalid,
        "value_bytes": value_bytes,
        "max_value": max_value,
        "key_sum": key_sum,
        "distinct_keys": distinct,
    }
