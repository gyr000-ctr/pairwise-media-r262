
import time

import cases
import core


def main():
    for case in cases.PUBLIC[:-2]:
        sh = cases.shards(case, 11)
        rows = sum(len(s) for s in sh)
        t0 = time.perf_counter()
        got = core.merge(sh)
        dt = (time.perf_counter() - t0) * 1e3
        print("case=%s shards=%d rows=%d ids=%d span=%d ms=%.3f"
              % (case, len(sh), rows, got["ids"], got["span_sum"], dt))
    sh = cases.shards("perf", 12)
    rows = sum(len(s) for s in sh)
    best = 0.0
    for _ in range(3):
        t0 = time.perf_counter()
        core.merge(sh)
        dt = time.perf_counter() - t0
        rate = rows / dt if dt > 0 else 0.0
        if rate > best:
            best = rate
    print("perf rows=%d rows_per_s=%.0f" % (rows, best))
    print("done")


if __name__ == "__main__":
    main()
