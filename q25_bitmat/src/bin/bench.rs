use std::time::Instant;

use q25_bitmat::{baseline, bitmat_stats, measure};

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

fn main() {
    for n in [4096usize, 65536, 1 << 18] {
        let src = fill(n);
        let t0 = Instant::now();
        let want = baseline(&src).unwrap();
        let tb = t0.elapsed().as_secs_f64();
        let mut best = f64::INFINITY;
        let mut allocs = 0u64;
        let mut peak = 0usize;
        for _ in 0..5 {
            let t0 = Instant::now();
            let (r, mem) = measure(|| bitmat_stats(&src));
            let dt = t0.elapsed().as_secs_f64();
            r.unwrap();
            if dt < best {
                best = dt;
            }
            allocs = mem.allocs;
            peak = mem.peak;
        }
        let got = bitmat_stats(&src).unwrap();
        println!(
            "bitmat rows={} base_ms={:.3} fast_ms={:.3} ratio={:.2}x ns_per_row={:.3}",
            n,
            tb * 1e3,
            best * 1e3,
            tb / best.max(1e-9),
            best * 1e9 / n as f64
        );
        println!(
            "bitmat rows={} allocs={} extra_bytes={} pop_sum={} full_rows={} col_full={} col_zero={} col_min={} col_max={} same_as_base={}",
            n,
            allocs,
            peak,
            got.pop_sum,
            got.full_rows,
            got.col_full,
            got.col_zero,
            got.col_min,
            got.col_max,
            got == want
        );
    }
    println!("done");
}
