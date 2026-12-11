
import time

import cases
import core


def main():
    for case in cases.PUBLIC[:-3]:
        blob, nbytes = cases.stream(case, 11)
        t0 = time.perf_counter()
        got = core.parse(cases.split(blob, "whole"))
        dt = (time.perf_counter() - t0) * 1e3
        print("case=%s bytes=%d records=%d invalid=%d ms=%.3f sum=%d"
              % (case, nbytes, got["records"], got["invalid"], dt, got["key_sum"]))
    blob, nbytes = cases.stream("bulk", 12)
    best = 0.0
    for _ in range(3):
        t0 = time.perf_counter()
        core.parse([blob])
        dt = time.perf_counter() - t0
        rate = nbytes / dt if dt > 0 else 0.0
        if rate > best:
            best = rate
    print("bulk bytes=%d bytes_per_s=%.0f" % (nbytes, best))
    print("done")


if __name__ == "__main__":
    main()
