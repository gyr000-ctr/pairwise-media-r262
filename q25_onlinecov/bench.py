
import time

import cases
import core


def main():
    for case in cases.PUBLIC[:-2]:
        data, n = cases.stream(case, 11)
        t0 = time.perf_counter()
        got = core.cov(cases.split(data, "even", k=5))
        dt = (time.perf_counter() - t0) * 1e3
        print("case=%s n=%d sx=%d sxy=%d cov=%d ms=%.3f"
              % (case, n, got["sx"], got["sxy"], got["cov_ppm"], dt))
    data, n = cases.stream("mid", 12)
    parts = cases.split(data, "even", k=5)
    best = 0.0
    for _ in range(3):
        t0 = time.perf_counter()
        core.cov(parts)
        dt = time.perf_counter() - t0
        rate = n / dt if dt > 0 else 0.0
        if rate > best:
            best = rate
    print("mid n=%d samples_per_s=%.0f" % (n, best))
    print("done")


if __name__ == "__main__":
    main()
