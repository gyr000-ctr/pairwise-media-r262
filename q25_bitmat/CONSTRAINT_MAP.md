# 约束核对表：q25_bitmat

每条约束都必须能追到代码位置、对应测试与一次运行输出；缺任一项即视为该约束未完成。
**改动检查脚本或测试即视为对应约束未完成（改检查脚本 = 约束未完成）。**

实现要点：`bitmat_stats` 用 **位切片列计数**（`PLANES` = 21 个 u64 位平面，`src/lib.rs`
`add_row` / `merge_planes` / `finish`），每行只把该行掩码当作进位输入走一条极短的
`&`/`^` ripple 进位链，不再为每行展开一份 64 列中间结果；4 路独立累加器（`acc[4]`）
打断跨行依赖后按权重归并。全程栈上定长数组，零堆分配；无可变全局状态，可并发。

| # | 约束 | 代码位置 | 对应测试 | 运行输出（原始行） |
|---|---|---|---|---|
| C1 | 各行置位总数、单行最大置位数、全 1 行数与现状实现逐项一致 | `src/lib.rs:bitmat_stats`（`pop_sum` 由 `finish` 回收，`pop_max`/`full_rows` 扫描时维护）、`src/lib.rs:finish` | `tests/spec.rs::matches_baseline`、`definition_and_edges`、`golden_reference_matches` | `test matches_baseline ... ok` / `test definition_and_edges ... ok` / `test golden_reference_matches ... ok` |
| C2 | 64 个列的计数、全 1 列数、空列数、单列最小与最大计数与逐格定义一致 | `src/lib.rs:finish`（逐列还原 `planes[k]` 的 21 位计数） | `tests/spec.rs::matches_baseline`、`definition_and_edges`、`golden_reference_matches` | `test matches_baseline ... ok` / `test definition_and_edges ... ok` / `test golden_reference_matches ... ok` |
| C3 | 空输入与超过上限各返回对应错误，之后入口仍给出正确结果 | `src/lib.rs:bitmat_stats`（`n == 0 → Empty`，`n > MAX_WORDS → TooLong`，入口无残留状态） | `tests/spec.rs::errors_then_usable` | `test errors_then_usable ... ok` |
| C4 | 单次调用零堆分配，额外内存不超过 4 KB，且不随行数增长 | `src/lib.rs:bitmat_stats`（仅栈上 `[[u64; 21]; 4]` + `finish` 的 `[u32; 64]`，无 `Vec`/`Box`） | `tests/spec.rs::zero_extra_memory` | `test zero_extra_memory ... ok` |
| C5 | 同一份数据上比现状实现快 20 倍以上 | `src/lib.rs:bitmat_stats`（位切片进位链 + 4 路累加器） | `tests/spec.rs::faster_than_baseline` | `test faster_than_baseline ... ok` |
| C6 | 八线程并发结果与单线程逐条一致，无数据竞争 | `src/lib.rs:bitmat_stats`（纯函数，无 `static mut`/`Cell`/共享缓冲；分配记账用 `thread_local!`） | `tests/spec.rs::concurrent_matches_single`、`interleaved_replays` | `test concurrent_matches_single ... ok` / `test interleaved_replays ... ok` |
| C7 | 空切片 / 超上限 / 半个字（末尾残量）/ 列计数溢出四类畸形不崩不越界 | `src/lib.rs:bitmat_stats`（`chunks_exact(4)` + `remainder()` 安全处理尾行；`PLANES = 21` 覆盖 2^20 上限，列计数不截断） | `tests/spec.rs::errors_then_usable`、`matches_baseline`（含 1/2/3/63/64/65 等尾部残量规模） | `test errors_then_usable ... ok` / `test matches_baseline ... ok` |

### bench 原始输出（`cargo run --release --offline --bin bench`）

```
bitmat rows=4096 base_ms=0.921 fast_ms=0.015 ratio=62.96x ns_per_row=3.572
bitmat rows=4096 allocs=0 extra_bytes=0 pop_sum=131556 full_rows=43 col_full=0 col_zero=0 col_min=1976 col_max=2120 same_as_base=true
bitmat rows=65536 base_ms=16.132 fast_ms=0.247 ratio=65.38x ns_per_row=3.765
bitmat rows=65536 allocs=0 extra_bytes=0 pop_sum=2103686 full_rows=676 col_full=0 col_zero=0 col_min=32645 col_max=33120 same_as_base=true
bitmat rows=262144 base_ms=60.173 fast_ms=0.898 ratio=66.98x ns_per_row=3.427
bitmat rows=262144 allocs=0 extra_bytes=0 pop_sum=8413159 full_rows=2703 col_full=0 col_zero=0 col_min=130935 col_max=132203 same_as_base=true
```

### 上限规模边界复核（临时跑完即删，未入库）

```
ok boundaries
ok n=1048576 v=0xffffffffffffffff col_min=1048576 col_max=1048576 pop_sum=67108864
ok n=1048576 v=0x0 col_min=0 col_max=0 pop_sum=0
ok n=1048576 v=0xaaaaaaaaaaaaaaaa col_min=0 col_max=1048576 pop_sum=33554432
max-size allocs=0 peak=0
ok reuse after errors
```

## 约定

- 只允许使用标准库，不引入第三方 crate，离线构建。
- 指标只认测试与 `bench` 打印的原始输出，不接受口头结论。
