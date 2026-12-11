"""补丁重放合并（现象：同一批补丁会重复到达、次序也不固定，重复补丁被当成两条改了两回，
同一行被内容不同的两条改过之后既不生效也不报冲突，最终文档长度与校验值对不上，
补丁多的流慢得不成比例）。

补丁记录：长度前缀 u16 小端 L + L 字节正文。正文第一个字节是操作码（1 替换 / 2 删除），
随后是行号 u16 小端；替换时其余 L-3 字节是新内容，删除时正文必须为空。
长度前缀合法范围 3..1024；行号取 0..2047，即基础文档的行序。
基础文档是字节串，行间以单个换行分隔，共 2048 行。

合并规则：同一行号只留一条规则；先到的那条记下，之后再到达内容完全相同的补丁算一次
重放，内容不同的补丁把该行记成冲突并让该行保持原文（此后再来的补丁一律忽略）。
最终文档 = 未冲突行按规则替换或删除、其余行保持原文，行间仍以单个换行分隔。

返回 {"applied", "replayed", "conflicts", "invalid", "out_len", "out_sig"}：
最终生效的行数、重放条数、冲突行数、被拒条数、结果文档字节数、结果文档的 CRC-32
（与标准库 zlib.crc32 在整个结果上算出的值相同；空文档为 0）。

非法输入：片段或基础文档不是字节串、补丁条数超过 4096，抛 ValueError。
"""
import zlib
from array import array
from struct import unpack_from

_MAXLEN = 1024
_MAXPATCH = 4096

# 每行状态：0 未命中（缺省），1 已记下替换，2 已记下删除，3 已冲突。
_FRESH = 0
_SET = 1
_DEL = 2
_BAD = 3


def apply(chunks, base):
    """chunks: 补丁流的字节片段（任意切分，每片可为空）；base: 基础文档字节串。"""
    if not isinstance(base, (bytes, bytearray)):
        raise ValueError("基础文档不是字节串")
    if isinstance(base, bytearray):
        base = bytes(base)
    nl = base.count(b"\n") + 1

    # 校验片段类型后拼成一条连续字节串：之后按绝对位置解析，切分方式不再影响结果。
    bufs = []
    for c in chunks:
        if not isinstance(c, (bytes, bytearray)):
            raise ValueError("分片不是字节串")
        bufs.append(bytes(c) if isinstance(c, bytearray) else c)
    if len(bufs) == 1:
        blob = bufs[0]
    elif bufs:
        blob = b"".join(bufs)
    else:
        blob = b""
    n = len(blob)

    # 替换正文不复制，只记它在拼好字节串里的 (起, 止) 区间，内存不随正文翻倍。
    state = bytearray(nl)
    span_lo = array("i", bytes(4 * nl))
    span_hi = array("i", bytes(4 * nl))

    invalid = 0
    replayed = 0
    conflicts = 0
    applied = 0
    total = 0
    pos = 0
    while pos + 2 <= n:
        L = blob[pos] | (blob[pos + 1] << 8)
        if L < 3 or L > _MAXLEN:
            invalid += 1
            pos += 2
            continue
        end = pos + 2 + L
        if end > n:
            break  # 末尾被截断的残记录：丢掉，与参照一致
        total += 1
        if total > _MAXPATCH:
            raise ValueError("补丁条数超过上限")
        op = blob[pos + 2]
        line = blob[pos + 3] | (blob[pos + 4] << 8)
        if op < 1 or op > 2 or line >= nl or (op == 2 and L > 3):
            invalid += 1
        else:
            st = state[line]
            if st == _SET or st == _DEL:
                if st == op and (op == _DEL or
                                 blob[span_lo[line]:span_hi[line]] == blob[pos + 5:end]):
                    replayed += 1
                else:
                    state[line] = _BAD
                    applied -= 1  # 该行先到的那条不再生效
                    conflicts += 1
            elif st == _FRESH:
                state[line] = op
                applied += 1
                if op == _SET:
                    span_lo[line] = pos + 5
                    span_hi[line] = end
            # st == _BAD：冲突行已有定论，后续补丁一律忽略
        pos = end

    # 结果文档：改动行原地替换/删除，冲突行与未命中行保持原文。
    # applied 只计最终真正生效的行：冲突行先到的那条会在转冲突时扣掉。
    if not applied and not conflicts:
        doc = base
    else:
        out = bytearray()
        mv = memoryview(base)
        mv_blob = memoryview(blob)
        nl_ = len(base)
        first = True
        run_line = 0      # 尚未落盘的连续未改动行段的起始行
        run_off = 0       # 该行段在 base 中的起始偏移
        cur = 0           # 当前行在 base 中的起始偏移
        for i in range(nl):
            st = state[i]
            eol = base.find(b"\n", cur)
            nxt = nl_ if eol < 0 else eol + 1
            if st == _FRESH or st == _BAD:
                cur = nxt
                continue
            if run_line < i:  # 先把这个改动行之前的未改动行段落盘（不含行尾换行）
                if not first:
                    out += b"\n"
                out += mv[run_off:cur - 1]
                first = False
            if st == _SET:
                if not first:
                    out += b"\n"
                out += mv_blob[span_lo[i]:span_hi[i]]
                first = False
            cur = nxt
            run_line = i + 1
            run_off = cur
        if run_line < nl:  # 末尾剩余的未改动行
            if not first:
                out += b"\n"
            out += mv[run_off:nl_]
        doc = out
        mv.release()
        mv_blob.release()

    return {"applied": applied, "replayed": replayed, "conflicts": conflicts,
            "invalid": invalid, "out_len": len(doc), "out_sig": zlib.crc32(doc)}
