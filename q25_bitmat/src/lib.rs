//! 64 路位矩阵统计：待提速的高频调用段入口与只读的现状实现。
//!
//! 输入是一串 u64，按行给出；第 i 行第 c 列（c 取 0..63）的位就是 `words[i]` 的第 c 位。
//! 统计口径：行数为 u64 字数；置位总数是各行置位数之和；单行最大置位数取各行置位数的
//! 最大值；全 1 行数是置位数等于 64 的行数；列计数是某一列上置位的行数，单列最小与最大
//! 计数取 64 个列计数的最小值与最大值，全 1 列数是列计数等于行数的列数，空列数是列计数
//! 为 0 的列数。行数取 1..=1048576。

use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::Cell;

// ---- 本线程堆分配观测 ----

thread_local! {
    static LIVE: Cell<isize> = const { Cell::new(0) };
    static PEAK: Cell<isize> = const { Cell::new(0) };
    static ALLOCS: Cell<u64> = const { Cell::new(0) };
}

pub struct Tracker;

unsafe impl GlobalAlloc for Tracker {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        let p = System.alloc(layout);
        if !p.is_null() {
            count();
            bump(layout.size() as isize);
        }
        p
    }

    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        System.dealloc(ptr, layout);
        shrink(layout.size() as isize);
    }

    unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, new_size: usize) -> *mut u8 {
        let p = System.realloc(ptr, layout, new_size);
        if !p.is_null() {
            count();
            bump(new_size as isize - layout.size() as isize);
        }
        p
    }
}

fn count() {
    let _ = ALLOCS.try_with(|c| c.set(c.get() + 1));
}

fn bump(d: isize) {
    let _ = LIVE.try_with(|live| {
        let n = live.get() + d;
        live.set(n);
        let _ = PEAK.try_with(|peak| {
            if n > peak.get() {
                peak.set(n);
            }
        });
    });
}

fn shrink(d: isize) {
    let _ = LIVE.try_with(|live| live.set(live.get() - d));
}

#[global_allocator]
static GLOBAL: Tracker = Tracker;

/// 一次调用的分配记账（本线程）。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Mem {
    pub peak: usize,
    pub allocs: u64,
}

/// 在闭包执行期间记录本线程的新增分配峰值与分配次数。
pub fn measure<R>(f: impl FnOnce() -> R) -> (R, Mem) {
    let base = LIVE.with(|c| c.get());
    PEAK.with(|p| p.set(base));
    ALLOCS.with(|c| c.set(0));
    let r = f();
    let peak = PEAK.with(|p| p.get());
    let allocs = ALLOCS.with(|c| c.get());
    (
        r,
        Mem {
            peak: (peak - base).max(0) as usize,
            allocs,
        },
    )
}

/// 行数上限（u64 字数）。
pub const MAX_WORDS: usize = 1 << 20;

/// 非法输入。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MatError {
    /// 输入为空。
    Empty,
    /// 行数超过 1048576。
    TooLong,
}

/// 统计结论。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Stats {
    pub rows: u64,
    pub pop_sum: u64,
    pub pop_max: u32,
    pub full_rows: u64,
    pub col_full: u32,
    pub col_zero: u32,
    pub col_min: u32,
    pub col_max: u32,
}

/// 现状实现：每行先格式化成定宽位串，再按字符位置逐个写回列计数与行置位数。
pub fn baseline(words: &[u64]) -> Result<Stats, MatError> {
    let n = words.len();
    if n == 0 {
        return Err(MatError::Empty);
    }
    if n > MAX_WORDS {
        return Err(MatError::TooLong);
    }
    let mut cols: Vec<u32> = Vec::with_capacity(64);
    for _ in 0..64 {
        cols.push(0);
    }
    let mut pop_sum: u64 = 0;
    let mut pop_max: u32 = 0;
    let mut full_rows: u64 = 0;
    for &w in words {
        let bits = format!("{:064b}", w);
        let mut pc: u32 = 0;
        for (c, ch) in bits.chars().enumerate() {
            if ch == '1' {
                cols[63 - c] += 1;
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
    Ok(Stats {
        rows: n as u64,
        pop_sum,
        pop_max,
        full_rows,
        col_full,
        col_zero,
        col_min,
        col_max,
    })
}

// ---- 待实现 ----

/// 一次扫过全部行给出统计结论；空输入与超过上限返回对应错误。
pub fn bitmat_stats(words: &[u64]) -> Result<Stats, MatError> {
    todo!()
}
