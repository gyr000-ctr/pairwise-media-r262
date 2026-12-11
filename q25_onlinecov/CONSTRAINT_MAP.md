# 约束核对表：q25_onlinecov

每条约束都必须能追到代码位置、对应检查与一次运行输出；缺任一项即视为该约束未完成。
**改动检查脚本或测试即视为对应约束未完成（改检查脚本 = 约束未完成）。**

实现仅改动 `core/core.py`（由 `NotImplementedError` 占位改为完整实现）；`check.py`、
`bench.py`、`cases.py`、`witness.py` 均未修改。下列原始行来自本机
`python check.py`（Python 3.12.16，`/home/gyr/.local/bin/python`）与
`python bench.py` 的真实运行；补充取证脚本在 `/tmp/oc_proto/verify_all.py`
（仓库外临时目录，未引入任何第三方依赖）。

| # | 约束 | 代码位置 | 对应检查 | 运行输出（原始行） |
|---|---|---|---|---|
| C1 | 五类样本形态（空/单样本/两样本/全同值/负相关）与六种切分下样本数、两向和、乘积和与两个定点值逐项一致；任意切点等价 | `core/core.py:42-119` 单遍精确整数累加；跨片拼对状态 `pending` `:49`、`:69-81`；对齐区段分块通道归约 `:88-102`；定点最后一次整数 `//` `:114-115`；n<2 归零 `:109-112` | `check.py:100-110`（`PUBLIC[:-2]` 六语料 × whole/byte/even3/random2/random9/random700，对 `exact` 与 `witness.cov` 三方比对）；`check.py:113-118`（corr 六种切分逐项相同）；`check.py:126-133`（单样本带残量、空流、跨三片） | `python check.py` 三次复跑均 exit 0，原始尾行：`mid n=16384 samples_per_s=32361279` / `done` / `OK onlinecov`；六语料行如 `case=corr n=600 sx=76252 sxy=10091380 cov=1299614468 ms=0.025`、`case=flat n=400 sx=2000 sxy=10000 cov=0 ms=0.018`、`case=empty n=0 ... cov=0`、`case=one n=1 sx=7 sxy=63 cov=0` |
| C2 | 负相关样本的定点值符号与数值正确，奇数长度残量被丢弃 | 符号由整数分子 `n*sxy-sx*sy` 保留、`//` 对负分子向负无穷取整（`core/core.py:114`，无浮点）；流尾单字节留在 `pending` 后静默丢弃 `:103-105`；每字节只消费一次 `:72-78`、`:93-101` | `check.py:119-123`（anticorr 五种切分 + 与 corr 交错调用）；`check.py:126-128`（`b"\x07\x09\x05"` 尾字节 0x05 丢弃，n=1）；C1 全量比对覆盖 anticorr | 官方输出原始行：`case=anticorr n=500 sx=62598 sxy=5446132 cov=-5369416417 ms=0.040`（负号正确，三次运行符号一致）；补充取证原始行：`anticorr cov_ppm=-5369416417 (<0 符号正确), varx_ppm=5369416416`、`special 单样本残量/空流/跨三片 全部逐项一致`、`C2 奇数长度尾残量 111 组全部静默丢弃且计数/统计正确` |
| C3 | 约 100 万字节的流单次调用新增内存峰值 ≤4 KB | 不拼接/不复制整条流；`_BLOCK_PAIRS=768`（`core/core.py:35`），块内步长切片 `xb/yb` 每片 ≤768 字节且块结束即释放 `:93-94`；存活状态只有 5 个累加整数 + 1 个残留字节 `:44-50`；256 项平方表为模块级不可变常量 `:38`（import 期建立，不计入 `peak_of` 调用窗口） | `check.py:149-156`（`cases.stream("big",5)` 1048576 字节，`peak_of` 用 tracemalloc 取峰值并断言 `peak > 4096` 即 FAIL） | `check.py` 三次运行均打印 `OK onlinecov`、无 `FAIL ... 单次调用新增内存峰值`；用 `check.peak_of` 同法实测原始行：`PEAK big whole: 2943 bytes; correct: True ... | <=4096: True | <=8192: True`；补充：`big(1MiB) peak=2943 B；cap(2MiB) peak=2943 B；mid/even5 peak=2927 B`（2 MiB 顶格流峰值不随流长增长） |
| C4 | 吞吐 ≥ 只读参照的 20 倍 | 单遍 O(n) 流式；热路径用紧凑字节通道 + `sum(map(...))` 的 C 层归约（`core/core.py:99-101`），平方和查共享整数表 `:38,:100`，无逐样本 Python 循环、无 `Fraction`/列表攒样本、无 O(n²) | `check.py:158-167`（mid/even k=5，先暖机一次，再用 `best_pair` 让 `witness.cov` 与 `core.cov` 交错各 3 次取最小，`ratio=tb/tn < 20` 即 FAIL）；`bench.py:8-27` 独立打印 | `check.py` 三次运行均 `OK onlinecov`（未触发 `FAIL 吞吐只有只读参照的 20 倍`）；`python bench.py` 原始行：`mid n=16384 samples_per_s=31278223`（另两次 check 内 bench：`33033325`、`32361279`）；用 `check.best_pair` 对已安装模块实测：`GATE best_pair reps=3: witness=18.876 ms core=0.5020 ms ratio=37.60`；8 轮 campaigns 比值区间 37.8–40.8（中位约 39.7） |
| C5 | 非法输入被拒绝，且之后同一入口仍给出正确结果 | 片段类型白名单 `isinstance(chunk,(bytes,bytearray))` 否则 `ValueError`（`core/core.py:60-61`，与 witness 完全同口径，memoryview/str/int/list/None 均拒）；累计字节超限 `:63-66`；全部状态为调用局部变量、无模块级可变状态，异常后下一次调用天然干净 | `check.py:135-146`（`[b"\x01\x02", 17]` 必须 ValueError；`[b"\x01\x02"*(MAXBYTES//2+1)]` 长 2097154 必须 ValueError；随后 `core.cov([data])` 对 corr 语料复算必须等于 base） | `check.py` 三次运行均 `OK onlinecov`（两个 `try/except ValueError` 与非法后复算全部通过，否则 `FAIL`+exit 1）；补充取证原始行：`C1 非字节串（int/str/None/list/memoryview/生成器）均 ValueError，且与 witness 同；bytearray 接受`、`C3 超上限三类形态均 ValueError；恰好 2097152 字节边界接受 n=1048576`、`C5 拒绝后连续复算/残量后复算均与参照一致（无跨调用状态）` |

## 题面额外要求的本地补充验证（非 check.py 输出，脚本 `/tmp/oc_proto/verify_all.py`）

- **任意切分等价**：短流全部单切点/双切点组合 + 4 条中流的每个单切点，共 **7380** 个用例逐项等于 `check.exact`；另有 **4000** 轮随机切分（whole/byte/even/random，随机切点、随机 k、随机空片、
  `bytes`/`bytearray` 包装、一半走生成器；混入 `memoryview` 片段确认按 witness 同口径拒绝）；
  **400** 轮随机语料 × 随机切分与 `witness.cov` 三向一致。汇总原始行：
  `穷举/逐切点用例数=7380，全部与 exact 一致`、`随机切分 fuzz=4000 ...；witness 三向 parity=400`、
  `== 汇总：PASS=11838 FAIL=0 ==` / `ALL LOCAL VERIFICATIONS PASSED`。
- **四类畸形不崩不越界且可继续**：① 非字节串 6 种探针（int/str/None/list/object/memoryview 及生成器内坏片）全部 `ValueError` 且与 witness 拒绝行为一致，`bytearray` 正常接受；
  ② 111 组奇数长度流尾半个样本静默丢弃；③ 单批 2097153/2097154 字节与三片累计 3 MiB 均拒绝，
  恰好 2097152 字节边界接受（n=1048576）；④ 跨三片/四片拼对定向序列与全部逐切点证明每字节只计一次。
  每次拒绝后连续 20 轮以上对同一入口复算好流，结果始终正确。
- **双内存/吞吐档**：峰值 tracemalloc 实测 big(1 MiB)=**2943 B**、2 MiB 顶格流=**2943 B**、
  mid/even5=**2927 B**，同时满足 ≤4096 与放宽一倍的 ≤8192；mid/even5 对 witness 的交错最小比值
  5 轮为 `39.1 / 38.9 / 37.5 / 39.1 / 38.6`（要求 20，余量约 1.9 倍），best-of-9 为 `38.3`；
  更大的 `big/even5`（524288 样本）实测 `ratio= 40.5 (w 660.71 ms / c 16.317 ms)`，
  即内存已远低于 4 KB 时，放宽档对应的大流量吞吐超过 40 倍线。`mid/byte`（32768 个单字节片段）
  比值 6.6，属调用方传入海量小片段的开销，不在 `check.py` 吞吐档（even k=5）内，但其正确性仍在
  上述穷举/fuzz 中逐项一致。
- **八线程并发**：8 线程 × 6 轮，每线程处理 48 份随机语料（共 2304 次 `cov`）并各加 3 次
  mid 轰炸，所有结果与单线程基线/`exact` 逐项相同；另起 8 线程各跑一份独立 1 MiB big 流，
  8/8 正确。原始行：`threads=8 rounds=6 corpora=48 ... errors=0 mismatch=0 (14.35s)`、
  `8 线程各跑一份 1MiB big：8/8 与 exact 一致`。实现无任何可变模块状态（仅只读常量），
  不存在数据竞争面。

## 复跑方式

```bash
cd q25_onlinecov && python check.py     # 期望末行 OK onlinecov，exit 0（已连续 3 次复现）
cd q25_onlinecov && python bench.py     # 期望打印 mid n=16384 samples_per_s=... 与 done
```

## 约定

- 只允许使用 Python 标准库；不允许引入第三方依赖（实现仅用 `operator.mul` 与内置类型/函数）。
- 只认 `check.py` 与 `bench.py` 打印的原始输出，不接受口头结论。
