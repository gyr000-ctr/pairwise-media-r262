
import time

import cases
import core


def main():
    base, nl = cases.base_doc(11)
    for case in cases.PUBLIC[:-2]:
        blob, npat = cases.stream(case, 11)
        t0 = time.perf_counter()
        got = core.apply(cases.split(blob, "whole"), base)
        dt = (time.perf_counter() - t0) * 1e3
        print("case=%s patches=%d applied=%d conflicts=%d out_len=%d ms=%.3f"
              % (case, npat, got["applied"], got["conflicts"], got["out_len"], dt))
    blob, npat = cases.stream("full", 12)
    best = 0.0
    for _ in range(3):
        t0 = time.perf_counter()
        core.apply(cases.split(blob, "even", k=8), base)
        dt = time.perf_counter() - t0
        rate = npat / dt if dt > 0 else 0.0
        if rate > best:
            best = rate
    print("full lines=%d patches=%d patches_per_s=%.0f" % (nl, npat, best))
    print("done")


if __name__ == "__main__":
    main()
