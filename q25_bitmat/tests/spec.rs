use std::time::Instant;

use q25_bitmat::{baseline, bitmat_stats, measure, MatError, Stats, MAX_WORDS};

// ---- 造数据（只给测试与基准脚本用） ----

fn fill(n: usize) -> Vec<u64> {
    let mut s: u64 = 0x9E37_79B9_7F4A_7C15;
    let mut out = Vec::with_capacity(n);
    for i in 0..n {
        s ^= s << 13;
        s ^= s >> 7;
        s ^= s << 17;
        if i % 97 == 0 {
            out.push(u64::MAX);
        } else if i % 131 == 0 {
            out.push(0);
        } else {
            out.push(s);
        }
    }
    out
}

/// 逐格定义：每行 64 位一个一个数，列计数直接累加。
fn naive(words: &[u64]) -> Stats {
    let n = words.len();
    let mut cols = [0u32; 64];
    let mut pop_sum: u64 = 0;
    let mut pop_max: u32 = 0;
    let mut full_rows: u64 = 0;
    for &w in words {
        let mut pc = 0u32;
        for c in 0..64 {
            if (w >> c) & 1 == 1 {
                cols[c] += 1;
                pc += 1;
            }
        }
        pop_sum += pc as u64;
        if pc > pop_max {
            pop_max = pc;
        }
        if pc == 64 {
            full_rows += 1;
        }
    }
    let mut col_full: u32 = 0;
    let mut col_zero: u32 = 0;
    let mut col_min: u32 = u32::MAX;
    let mut col_max: u32 = 0;
    for c in 0..64 {
        let v = cols[c];
        if v as u64 == n as u64 {
            col_full += 1;
        }
        if v == 0 {
            col_zero += 1;
        }
        if v < col_min {
            col_min = v;
        }
        if v > col_max {
            col_max = v;
        }
    }
    Stats {
        rows: n as u64,
        pop_sum,
        pop_max,
        full_rows,
        col_full,
        col_zero,
        col_min,
        col_max,
    }
}

// ---- 一、各规模下与现状实现逐项一致 ----

#[test]
fn matches_baseline() {
    for n in [1usize, 2, 3, 63, 64, 65, 127, 1024, 4096, 65536] {
        let src = fill(n);
        let got = bitmat_stats(&src).unwrap();
        let want = baseline(&src).unwrap();
        assert_eq!(got, want, "行数 {} 的统计与现状实现不一致", n);
        assert_eq!(got, naive(&src), "行数 {} 的统计与逐格定义不一致", n);
        assert_eq!(got.rows, n as u64, "行数不对");
    }
}

// ---- 二、逐格定义与全 0 / 全 1 的边界 ----

#[test]
fn definition_and_edges() {
    let ones = vec![u64::MAX; 128];
    let s = bitmat_stats(&ones).unwrap();
    assert_eq!(s.rows, 128);
    assert_eq!(s.pop_sum, 128 * 64);
    assert_eq!(s.pop_max, 64);
    assert_eq!(s.full_rows, 128);
    assert_eq!(s.col_full, 64);
    assert_eq!(s.col_zero, 0);
    assert_eq!(s.col_min, 128);
    assert_eq!(s.col_max, 128);

    let zeros = vec![0u64; 77];
    let z = bitmat_stats(&zeros).unwrap();
    assert_eq!(z.rows, 77);
    assert_eq!(z.pop_sum, 0);
    assert_eq!(z.pop_max, 0);
    assert_eq!(z.full_rows, 0);
    assert_eq!(z.col_full, 0);
    assert_eq!(z.col_zero, 64);
    assert_eq!(z.col_min, 0);
    assert_eq!(z.col_max, 0);

    // 单列置位：第 0 列全 1，其余列为 0
    let col0 = vec![1u64; 9];
    let c = bitmat_stats(&col0).unwrap();
    assert_eq!(c.pop_sum, 9);
    assert_eq!(c.pop_max, 1);
    assert_eq!(c.col_full, 1);
    assert_eq!(c.col_zero, 63);
    assert_eq!(c.col_min, 0);
    assert_eq!(c.col_max, 9);

    // 高位：只有第 63 列置位
    let hi = vec![1u64 << 63; 5];
    let h = bitmat_stats(&hi).unwrap();
    assert_eq!(h.col_full, 1);
    assert_eq!(h.col_max, 5);
    assert_eq!(h.pop_sum, 5);
}

// ---- 三、非法输入与之后入口可用 ----

#[test]
fn errors_then_usable() {
    let empty: Vec<u64> = Vec::new();
    assert_eq!(bitmat_stats(&empty), Err(MatError::Empty));
    assert_eq!(baseline(&empty), Err(MatError::Empty));
    let too_long = vec![0u64; MAX_WORDS + 1];
    assert_eq!(bitmat_stats(&too_long), Err(MatError::TooLong));
    assert_eq!(baseline(&too_long), Err(MatError::TooLong));

    // 非法之后同一入口仍给出正确结果
    let src = fill(2048);
    let got = bitmat_stats(&src).unwrap();
    assert_eq!(got, naive(&src), "非法之后复算结果不对");
    assert_eq!(got, baseline(&src).unwrap(), "非法之后与现状实现不一致");
}

// ---- 四、额外内存：单次调用零堆分配 ----

#[test]
fn zero_extra_memory() {
    for n in [1usize << 10, 1 << 18] {
        let src = fill(n);
        let (r, mem) = measure(|| bitmat_stats(&src));
        assert!(r.is_ok(), "行数 {} 的单次调用返回错误", n);
        assert_eq!(mem.allocs, 0, "行数 {} 单次调用堆分配 {} 次不是 0", n, mem.allocs);
        assert!(
            mem.peak < 4096,
            "行数 {} 单次调用额外内存 {} 字节超过 4 KB",
            n,
            mem.peak
        );
    }
    // 现状实现确实会申请内存，说明记账有效
    let src = fill(4096);
    let (r, mem) = measure(|| baseline(&src));
    assert!(r.is_ok(), "现状实现返回错误");
    assert!(mem.allocs > 0, "现状实现的分配次数应当大于 0");
    assert!(mem.peak >= 64, "现状实现的分配峰值应当不小于一行位串的字节数");
}

// ---- 五、吞吐：同一份数据上比现状实现快 20 倍以上 ----

#[test]
fn faster_than_baseline() {
    let n = 1usize << 18;
    let src = fill(n);
    let t0 = Instant::now();
    let want = baseline(&src).unwrap();
    let tb = t0.elapsed().as_secs_f64();
    let mut tn = f64::INFINITY;
    let mut got = bitmat_stats(&src).unwrap();
    for _ in 0..3 {
        let t0 = Instant::now();
        got = bitmat_stats(&src).unwrap();
        let dt = t0.elapsed().as_secs_f64();
        if dt < tn {
            tn = dt;
        }
    }
    assert_eq!(got, want, "性能档的结果与现状实现不一致");
    let ratio = tb / tn.max(1e-9);
    assert!(
        ratio >= 20.0,
        "加速比 {:.2}x 未到 20x（现状 {:.3} ms，当前 {:.3} ms）",
        ratio,
        tb * 1e3,
        tn * 1e3
    );
}

// ---- 六、交错重放：不同规模交替统计，结果互不影响 ----

#[test]
fn interleaved_replays() {
    let a = fill(4096);
    let b = fill(1024);
    let ea = naive(&a);
    let eb = naive(&b);
    for r in 0..3 {
        assert_eq!(bitmat_stats(&a).unwrap(), ea, "第 {} 轮大输入结果串了", r);
        assert_eq!(bitmat_stats(&b).unwrap(), eb, "第 {} 轮小输入结果串了", r);
    }
}

// ---- 七、并发：八线程与单线程一致 ----

#[test]
fn concurrent_matches_single() {
    let bufs: Vec<Vec<u64>> = (0..4usize).map(|k| fill(1usize << (10 + k))).collect();
    let single: Vec<Stats> = bufs
        .iter()
        .map(|d| bitmat_stats(d).unwrap())
        .collect();
    let results: Vec<Vec<Stats>> = std::thread::scope(|s| {
        let mut handles = Vec::new();
        for k in 0..8usize {
            let bufs = &bufs;
            handles.push(s.spawn(move || {
                let mut got = Vec::new();
                for r in 0..2 {
                    got.push(bitmat_stats(&bufs[(k + r) % bufs.len()]).unwrap());
                }
                got
            }));
        }
        handles
            .into_iter()
            .map(|h| h.join().expect("线程 panic"))
            .collect()
    });
    for (k, got) in results.into_iter().enumerate() {
        for (r, st) in got.into_iter().enumerate() {
            assert_eq!(st, single[(k + r) % single.len()], "线程 {} 结果不一致", k);
        }
    }
}

// ---- 八、只读参照的结论表（仓库内不含其算法与源码） ----

#[test]
fn golden_reference_matches() {
    let text = include_str!("../assets/golden_expect.txt");
    let mut n = 0usize;
    let mut want = Stats {
        rows: 0,
        pop_sum: 0,
        pop_max: 0,
        full_rows: 0,
        col_full: 0,
        col_zero: 0,
        col_min: 0,
        col_max: 0,
    };
    for line in text.lines() {
        let line = line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let (key, value) = line.split_once('=').expect("结论表每行形如 键=值");
        let v: u64 = value.parse().expect("结论表的取值");
        match key {
            "n" => n = v as usize,
            "pop_sum" => want.pop_sum = v,
            "pop_max" => want.pop_max = v as u32,
            "full_rows" => want.full_rows = v,
            "col_full" => want.col_full = v as u32,
            "col_zero" => want.col_zero = v as u32,
            "col_min" => want.col_min = v as u32,
            "col_max" => want.col_max = v as u32,
            other => panic!("结论表出现未知字段 {}", other),
        }
    }
    want.rows = n as u64;
    let src = fill(n);
    let got = bitmat_stats(&src).unwrap();
    assert_eq!(got, want, "参照点数上的统计结论不一致");
}
