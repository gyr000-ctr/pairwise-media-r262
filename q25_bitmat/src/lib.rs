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

/// 列计数器的二进制位平面数。
///
/// 行数上限是 `MAX_WORDS` = 2^20，任一列的计数都不超过 2^20，因此 21 个位平面
/// （bit 0..=20）足以精确表示 64 路计数，既不会像窄整型那样被截断，也不会溢出。
const PLANES: usize = 21;

/// 把一行掩码累加进位切片的列计数器。
///
/// `planes[k]` 的第 c 位是第 c 列计数的第 k 个二进制位。一行的 64 个“置位”就是
/// 要往 64 路计数各加 1：把这行本身当作进位输入，逐平面做 `&`/`^` 的 ripple 进位。
/// 这样每行只需一条很短的进位链，而不是先展开 64 列的中间结果再逐列自增。
#[inline(always)]
fn add_row(planes: &mut [u64; PLANES], w: u64) {
    let mut carry = w;
    macro_rules! step {
        ($i:expr) => {{
            let next = planes[$i] & carry;
            planes[$i] ^= carry;
            carry = next;
        }};
    }
    step!(0);
    step!(1);
    step!(2);
    step!(3);
    step!(4);
    step!(5);
    step!(6);
    step!(7);
    step!(8);
    step!(9);
    step!(10);
    step!(11);
    step!(12);
    step!(13);
    step!(14);
    step!(15);
    step!(16);
    step!(17);
    step!(18);
    step!(19);
    step!(20);
    let _ = carry;
}

/// 把 `src` 累加进 `dst`：`src` 的第 i 个平面携带权重 2^i，从第 i 个平面起做进位。
#[inline(always)]
fn merge_planes(dst: &mut [u64; PLANES], src: &[u64; PLANES]) {
    for i in 0..PLANES {
        let mut carry = src[i];
        let mut j = i;
        while j < PLANES && carry != 0 {
            let next = dst[j] & carry;
            dst[j] ^= carry;
            carry = next;
            j += 1;
        }
    }
}

/// 把位切片的列计数还原成 64 个列计数并汇总结论。
#[inline(always)]
fn finish(planes: &[u64; PLANES], rows: usize, pop_max: u32, full_rows: u64) -> Stats {
    let n = rows as u64;
    let mut col_full: u32 = 0;
    let mut col_zero: u32 = 0;
    let mut col_min: u32 = u32::MAX;
    let mut col_max: u32 = 0;
    let mut pop_sum: u64 = 0;
    for c in 0..64 {
        let mut v: u64 = 0;
        for k in 0..PLANES {
            v |= ((planes[k] >> c) & 1) << k;
        }
        pop_sum += v;
        if v == n {
            col_full += 1;
        }
        if v == 0 {
            col_zero += 1;
        }
        if v < col_min as u64 {
            col_min = v as u32;
        }
        if v > col_max as u64 {
            col_max = v as u32;
        }
    }
    Stats {
        rows: n,
        pop_sum,
        pop_max,
        full_rows,
        col_full,
        col_zero,
        col_min,
        col_max,
    }
}

/// 一次扫过全部行给出统计结论；空输入与超过上限返回对应错误。
///
/// 全程只使用栈上的定长数组（4 组各 21 个 u64 的位平面，外加还原时的 64 路计数），
/// 单次调用零堆分配，额外内存与行数无关；函数无内部可变状态，可并发调用。
pub fn bitmat_stats(words: &[u64]) -> Result<Stats, MatError> {
    let n = words.len();
    if n == 0 {
        return Err(MatError::Empty);
    }
    if n > MAX_WORDS {
        return Err(MatError::TooLong);
    }

    // 4 路独立累加器打断跨行的进位依赖链；每路只承担四分之一的行，最后按权重归并。
    let mut acc = [[0u64; PLANES]; 4];
    let mut pop_max: u32 = 0;
    let mut full_rows: u64 = 0;

    let mut it = words.chunks_exact(4);
    for ch in &mut it {
        let w0 = ch[0];
        pop_max = pop_max.max(w0.count_ones());
        if w0 == u64::MAX {
            full_rows += 1;
        }
        add_row(&mut acc[0], w0);

        let w1 = ch[1];
        pop_max = pop_max.max(w1.count_ones());
        if w1 == u64::MAX {
            full_rows += 1;
        }
        add_row(&mut acc[1], w1);

        let w2 = ch[2];
        pop_max = pop_max.max(w2.count_ones());
        if w2 == u64::MAX {
            full_rows += 1;
        }
        add_row(&mut acc[2], w2);

        let w3 = ch[3];
        pop_max = pop_max.max(w3.count_ones());
        if w3 == u64::MAX {
            full_rows += 1;
        }
        add_row(&mut acc[3], w3);
    }
    for &w in it.remainder() {
        pop_max = pop_max.max(w.count_ones());
        if w == u64::MAX {
            full_rows += 1;
        }
        add_row(&mut acc[0], w);
    }

    for j in 1..4 {
        let src = acc[j];
        merge_planes(&mut acc[0], &src);
    }

    Ok(finish(&acc[0], n, pop_max, full_rows))
}
