# Benchmarks

![Warm indexed search benchmark](latest.svg)

Measured on **Apple M3 Max** (macOS-15.5-arm64-arm-64bit) against Linux kernel commit `ebb7a8dc1e74c705daffe11c2faf38ec2628f838`: 97,398 tracked files, 1.68 GB. Each case uses release binaries, warm indexes and page cache, 9 alternating runs, and an exact normalized output-hash check.

| Pattern | Output lines | zg | ripgrep | instant-grep | zg vs rg | zg vs instant-grep |
|---|---:|---:|---:|---:|---:|---:|
| `ACPI_COMPANION` | 416 | 154.1 ms | 5,305.5 ms | 240.8 ms | 34.44× | 1.56× faster |
| `devm_kzalloc` | 9,351 | 266.7 ms | 5,243.1 ms | 479.4 ms | 19.66× | 1.80× faster |
| `MODULE_DEVICE_TABLE` | 10,289 | 529.8 ms | 4,932.4 ms | 544.6 ms | 9.31× | 1.03× faster |
| `ZXQ_NOT_A_REAL_SYMBOL_917263` | 0 | 152.1 ms | 5,274.0 ms | 195.3 ms | 34.69× | 1.28× faster |
| `PCI_DEVICE` | 13,908 | 171.9 ms | 4,859.2 ms | 265.6 ms | 28.26× | 1.55× faster |
| `static\s+int\s+\w+_probe\(` | 10,582 | 664.6 ms | 5,000.9 ms | not measured | 7.52× | not measured |
| `return` | 1,320,674 | 2,392.0 ms | 4,666.0 ms | 2,366.1 ms | 1.95× | 1.01× slower |

### First search after rebuilding the index

This measurement includes the forced index rebuild **and** the first quiet search; it is not an index-build-only benchmark.

| zg | instant-grep |
|---:|---:|
| 8,680 ms | 5,835 ms |

Tool versions: zero-grep: `zero-grep 0.1.1`, ripgrep: `ripgrep 16.0.0`, instant-grep: `source 5691129`.

zg is fastest when its index can rule out most files. Broad terms such as `return` match many files, so zg approaches a full scan and was about 1% slower than instant-grep in this run. These are machine- and corpus-specific measurements, not a universal speed guarantee.

The reference is [instant-grep-rs](https://github.com/HP2706/instant-grep-rs), an independent open-source implementation of the trigram-indexed search approach described in Cursor's fast search write-up. This benchmark does not compare Cursor's hosted product.

Reproduce a warm search with: `python3 scripts/bench.py 'ACPI_COMPANION' /path/to/linux --reuse-index --instant-grep /path/to/instant-grep --zg target/release/zg --json /tmp/result.json`.
