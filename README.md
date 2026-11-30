# zero-grep (`zg`)

<div align="center">
  <img src="assets/zg-hero.svg" alt="zg: indexed code search, written in Rust" width="100%">
  <p>
    <a href="https://github.com/ml-lubich/zero-grep/actions/workflows/ci.yml"><img src="https://github.com/ml-lubich/zero-grep/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
    <a href="https://github.com/ml-lubich/zero-grep/releases"><img src="https://img.shields.io/github/v/release/ml-lubich/zero-grep?label=release" alt="Latest release"></a>
    <a href="LICENSE"><img src="https://img.shields.io/github/license/ml-lubich/zero-grep" alt="MIT license"></a>
    <img src="https://img.shields.io/badge/Rust-1.88%2B-orange?logo=rust" alt="Rust 1.88 or newer">
  </p>
  <p><strong>Search large codebases without scanning every file on every query.</strong><br>Build a local trigram index once. Recheck likely matches fast.</p>
</div>

## How fast?

![Benchmark chart comparing zg, ripgrep, and instant-grep](benchmarks/latest.svg)

On the pinned Linux kernel tree (97,398 files, 1.68 GB) on an Apple M3 Max, warm `zg` searches were up to **30.9× faster than ripgrep** and **1.49× faster than instant-grep** in nine-run comparisons. Every compared output hash matched. The broad `return` search was near-tied: zg's median was 3.2% lower, with overlapping middle-50% ranges. One forced index rebuild plus first search took 17.8 seconds for zg and 17.1 seconds for instant-grep. These results are specific to one machine and corpus; warm-search gains apply after the index exists.

Those are measurements for one machine and corpus, not a universal speed promise. See the [full results and reproducible method](benchmarks/README.md).

## Install

```sh
# Homebrew
brew install ml-lubich/tap/zero-grep

# Python tool installer
uv tool install zero-grep

# Or install into the active Python environment
pip install zero-grep

# Or build directly from Rust source
cargo install --git https://github.com/ml-lubich/zero-grep
```

Each option installs the `zg` command. The Python package is a thin launcher for the same Rust search engine.

## Search

```sh
zg 'ACPI_COMPANION' .                   # regular expression
zg -F 'std::fs::read' src               # exact string
zg -i 'unsafe' crates                   # ignore case
zg -g '*.rs' 'static\s+fn' .            # filter paths
zg -v 'TODO' src                        # lines without a match
zg --no-index 'return' .                # scan without the index
```

`zg PATTERN [PATH ...]` follows `.gitignore`, skips hidden files and binary content by default, and prints matching path, line number, and line. The first directory search builds `.zero-grep/`. Later searches check file metadata; changed and new files are searched directly, and `zg --index` rebuilds the index.

| Flag | What it does |
|---|---|
| `-i` | Case-insensitive match |
| `-H` | Include hidden files |
| `-F` | Match a fixed string |
| `-w` | Match whole words |
| `-g GLOB` | Include paths matching a glob; repeatable |
| `-v` | Select non-matching lines |
| `-c` | Count matching lines per file |
| `-l` | Print matching file paths only |
| `-o` | Print each matching substring |
| `-q` | Exit with match status only |
| `-j N` | Set worker count |
| `--no-index` / `--index` | Skip or rebuild the local index |
| `--stdin` | Search standard input |

Run `zg --help` for all options.

## How it works

The index maps three-byte sequences to files, using compact delta-encoded postings. zg parses regexes to find grams every possible match must contain. It intersects those file lists, then checks candidates with Rust's regex engine. The index only removes impossible files; it never supplies search results. Broad postings are omitted when they cover more than 80% of indexed files.

The design follows the trigram-indexing idea described in [Cursor's fast search write-up](https://cursor.com/blog/fast-regex-search), with an independent open-source implementation used as a benchmark reference: [instant-grep-rs](https://github.com/HP2706/instant-grep-rs). zg is independently implemented in Rust; it is not code from Cursor.

## Platforms and development

The CLI builds on macOS, Linux, and Windows. GitHub releases include standalone binaries and Python wheels for macOS, Linux, and Windows.

```sh
cargo fmt --check
cargo test
cargo clippy --all-targets -- -D warnings
cargo llvm-cov --summary-only --fail-under-lines 95
```

MIT licensed. Contributions welcome.
