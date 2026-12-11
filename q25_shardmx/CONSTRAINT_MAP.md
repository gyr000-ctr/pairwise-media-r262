# 约束核对表：q25_shardmx

每条约束都必须能追到代码位置、对应检查与一次运行输出；缺任一项即视为该约束未完成。
**改动检查脚本或测试即视为对应约束未完成（改检查脚本 = 约束未完成）。**

| # | 约束 | 代码位置 | 对应检查 | 运行输出（原始行） |
|---|---|---|---|---|
| C1 | 五类分片形态下逐编号极值、跨度和与单编号最大行数逐项一致 | `core/core.py:merge`（铺平 → 排序 → 逐编号段归并） | `check.py` 第一/二/三节：空、单分片、多分片重叠、空分片、重复分片（含内容不同重放）与两条参照逐项比对 | `case=empty ... ids=0 span=0` / `case=single ... ids=22 span=2794` / `case=overlap ... ids=60 span=12645` / `case=duprows ... ids=18 span=2355` / `OK shardmx` |
| C2 | 分片粒度、到达次序与整片重放不改变任何一项输出 | `core/core.py:merge`（不依赖分片边界与到达次序，行数按行累加） | `check.py` 第二节：同一份行 6 种切法 × 正序/反序，并与参照比对 | `OK shardmx`（`粒度1 … 反序60` 全部通过） |
| C3 | 768 行单次调用新增内存峰值 ≤128 KB | `core/core.py:merge`（只铺平一份引用列表，无逐编号字典/副本） | `check.py` 第五节 `peak_of`，限值 `MEM_MAX=131072` | `case=big` 实测峰值 `10000` B（约 9.8 KB），`OK shardmx` |
| C4 | 吞吐 ≥ 只读参照的 20 倍 | `core/core.py:merge`（一次 `list.sort` + 线性扫描，C 层排序） | `check.py` 第六节 `best_pair` 交错计时，`ACCEL=20.0` | `ref=9.75ms core=0.18ms ratio=53.9x`；`bench.py`：`perf rows=1024 rows_per_s=5660867` |
| C5 | 非法输入被拒绝，且之后同一入口仍给出正确结果 | `core/core.py:merge`（校验分片数、编号非降序/越界、极值越界/最小值大于最大值；畸形行形状 → `ValueError`） | `check.py` 第四节：非降序、最小值大于最大值、编号越界、分片数超限依次抛 `ValueError`，随后 `非法之后复算` 与参照一致 | `OK shardmx`（四条非法用例均抛 `ValueError`，复算通过） |


## 约定

- 只允许使用 Python 标准库；不允许引入第三方依赖。
- 只认 `check.py` 与 `bench.py` 打印的原始输出，不接受口头结论。
