use clap::Parser;
use ignore::WalkBuilder;
use rayon::prelude::*;
use regex::RegexBuilder;
use std::{
    fmt::Write as FmtWrite,
    fs::File,
    io::{self, Read, Write},
    path::{Path, PathBuf},
};
mod index;
#[cfg(feature = "python")]
use pyo3::types::PyModuleMethods;

#[derive(Parser)]
#[command(
    version,
    about = "Fast, portable code search for developers and AI agents"
)]
struct Args {
    /// Regular expression to search
    pattern: String,
    /// Files or directories to search
    #[arg(default_value = ".")]
    paths: Vec<PathBuf>,
    /// Match without regard to case
    #[arg(short, long)]
    ignore_case: bool,
    /// Search hidden files
    #[arg(short = 'H', long)]
    hidden: bool,
    /// Disable .gitignore rules
    #[arg(long)]
    no_ignore: bool,
    /// Number of worker threads (defaults to available CPUs)
    #[arg(short = 'j', long)]
    threads: Option<usize>,
    /// Rebuild the on-disk trigram index before searching
    #[arg(long)]
    index: bool,
    /// Search files directly without the trigram index
    #[arg(long)]
    no_index: bool,
    /// Exit with status only; print no match lines
    #[arg(short, long)]
    quiet: bool,
    /// Print only paths with matches
    #[arg(short = 'l', long)]
    files_with_matches: bool,
    /// Invert the match: select non-matching lines
    #[arg(short = 'v', long)]
    invert_match: bool,
    /// Print line numbers
    #[arg(long)]
    no_line_number: bool,
    /// Suppress file names when searching one file
    #[arg(long)]
    no_filename: bool,
    /// Print the number of matching lines per file
    #[arg(short = 'c', long)]
    count: bool,
    /// Print only the matched (non-empty) parts of lines
    #[arg(short = 'o', long)]
    only_matching: bool,
    /// Match whole words
    #[arg(short = 'w', long)]
    word_regexp: bool,
    /// Treat pattern as a literal string
    #[arg(short = 'F', long)]
    fixed_strings: bool,
    /// Include or exclude paths matching a glob (repeatable)
    #[arg(short = 'g', long = "glob", value_name = "GLOB")]
    globs: Vec<String>,
    /// List files that would be searched
    #[arg(long)]
    files: bool,
    /// Show search statistics
    #[arg(long)]
    stats: bool,
    /// Search stdin
    #[arg(long)]
    stdin: bool,
}

pub fn cli() -> u8 {
    cli_from(std::env::args_os().skip(1))
}

fn cli_from(args: impl IntoIterator<Item = std::ffi::OsString>) -> u8 {
    let mut raw: Vec<_> = args.into_iter().collect();
    if let Some(pattern) = raw
        .iter()
        .position(|arg| !arg.to_string_lossy().starts_with('-'))
        && pattern + 1 < raw.len()
        && raw[pattern + 1] != "--"
    {
        raw.insert(pattern + 1, "--".into());
    }
    let args = Args::parse_from(std::iter::once(std::ffi::OsString::from("zg")).chain(raw));
    match run(args) {
        Ok(found) => {
            if found {
                0
            } else {
                1
            }
        }
        Err(e) => {
            eprintln!("zg: {e}");
            2
        }
    }
}

#[cfg(feature = "python")]
#[pyo3::pyfunction]
fn python_main(args: Vec<String>) -> pyo3::PyResult<()> {
    let code = cli_from(args.into_iter().map(std::ffi::OsString::from));
    if code == 0 {
        Ok(())
    } else {
        Err(pyo3::exceptions::PySystemExit::new_err(code))
    }
}

#[cfg(feature = "python")]
#[pyo3::pymodule]
fn _core(module: &pyo3::Bound<'_, pyo3::types::PyModule>) -> pyo3::PyResult<()> {
    module.add_function(pyo3::wrap_pyfunction!(python_main, module)?)?;
    Ok(())
}

fn run(args: Args) -> Result<bool, Box<dyn std::error::Error>> {
    if let Some(n) = args.threads {
        rayon::ThreadPoolBuilder::new()
            .num_threads(n)
            .build_global()?;
    }
    let paths = &args.paths;
    let mut pattern = if args.fixed_strings {
        regex::escape(&args.pattern)
    } else {
        args.pattern.clone()
    };
    if args.word_regexp {
        pattern = format!(r"\b(?:{pattern})\b");
    }
    let re = RegexBuilder::new(&pattern)
        .case_insensitive(args.ignore_case)
        .multi_line(true)
        .build()?;
    let mut files = Vec::new();
    if args.stdin {
        let mut text = String::new();
        io::stdin().read_to_string(&mut text)?;
        let output = scan_bytes("(standard input)", text.as_bytes(), &re, &args, true);
        if !args.quiet {
            print!("{}", output.1);
        }
        return Ok(output.0 != 0);
    }
    if paths.len() == 1
        && paths[0].is_dir()
        && !args.no_index
        && args.globs.is_empty()
        && !args.files
    {
        let root = &paths[0];
        let index = index::SearchIndex::open(root, args.index, args.hidden, args.no_ignore)?;
        let candidates = if args.ignore_case
            || args.fixed_strings
            || args.word_regexp
            || args.invert_match
            || !args.globs.is_empty()
        {
            None
        } else {
            index.candidates(&pattern)
        };
        let (fresh, mut dirty) = index.fresh_files(root, args.hidden, args.no_ignore);
        if let Some(candidates) = candidates {
            dirty.extend(
                candidates
                    .into_iter()
                    .filter(|p| fresh.contains(p))
                    .map(|p| root.join(p)),
            );
            files = dirty;
        } else {
            files = dirty;
            files.extend(fresh.into_iter().map(|p| root.join(p)));
        }
    } else {
        for root in paths {
            if root.is_file() {
                files.push(root.clone());
                continue;
            }
            let mut walk = WalkBuilder::new(root);
            walk.hidden(!args.hidden)
                .ignore(!args.no_ignore)
                .git_ignore(!args.no_ignore)
                .parents(!args.no_ignore);
            for glob in &args.globs {
                walk.add(glob);
            }
            files.extend(
                walk.build()
                    .filter_map(Result::ok)
                    .filter(|e| e.file_type().is_some_and(|t| t.is_file()))
                    .map(|e| e.into_path()),
            );
        }
    }
    if args.files {
        files.sort_unstable();
        for path in &files {
            println!("{}", path.display());
        }
        return Ok(!files.is_empty());
    }
    let mut hits: Vec<(PathBuf, usize, String)> = files
        .par_iter()
        .filter_map(|p| scan(p, &re, &args).map(|(count, s)| (p.clone(), count, s)))
        .collect();
    hits.sort_unstable_by(|a, b| a.0.cmp(&b.0));
    let found = !hits.is_empty();
    let total_matches: usize = hits.iter().map(|(_, n, _)| n).sum();
    if !args.quiet {
        let stdout = io::stdout();
        let mut stdout = io::BufWriter::with_capacity(256 * 1024, stdout.lock());
        for (path, count, hit) in hits {
            if args.files_with_matches {
                writeln!(stdout, "{}", path.display())?;
            } else if args.count {
                writeln!(stdout, "{}:{}", path.display(), count)?;
            } else {
                stdout.write_all(hit.as_bytes())?;
            }
        }
        stdout.flush()?;
    }
    if args.stats {
        eprintln!("{} matches across {} files", total_matches, files.len());
    }
    Ok(found)
}

fn scan(path: &Path, re: &regex::Regex, args: &Args) -> Option<(usize, String)> {
    let mut text = String::new();
    File::open(path).ok()?.read_to_string(&mut text).ok()?;
    if text.contains('\0') {
        return None;
    }
    let show_path = !args.no_filename;
    let (count, output) = scan_text(&path.display().to_string(), &text, re, args, show_path);
    (count > 0).then_some((count, output))
}

fn scan_bytes(
    label: &str,
    bytes: &[u8],
    re: &regex::Regex,
    args: &Args,
    show_path: bool,
) -> (usize, String) {
    let Ok(text) = std::str::from_utf8(bytes) else {
        return (0, String::new());
    };
    scan_text(label, text, re, args, show_path)
}

fn scan_text(
    label: &str,
    text: &str,
    re: &regex::Regex,
    args: &Args,
    show_path: bool,
) -> (usize, String) {
    if text.is_empty() {
        return (0, String::new());
    }
    if !args.invert_match {
        return scan_matches(text, re, args, label, show_path);
    }
    scan_lines(text, re, args, label, show_path)
}

fn scan_matches(
    text: &str,
    re: &regex::Regex,
    args: &Args,
    label: &str,
    show_path: bool,
) -> (usize, String) {
    let mut out = String::new();
    let mut count = 0;
    let (mut cursor, mut line_start, mut line_number, mut last_match_line) = (0, 0, 0, usize::MAX);
    for m in re.find_iter(text) {
        if text[m.start()..m.end()].contains('\n') {
            return scan_lines(text, re, args, label, show_path);
        }
        while let Some(relative_newline) = text[cursor..m.start()].find('\n') {
            cursor += relative_newline + 1;
            line_start = cursor;
            line_number += 1;
        }
        if m.start() == text.len() && text.ends_with('\n') {
            continue;
        }
        let line_end = text[m.end()..]
            .find('\n')
            .map_or(text.len(), |n| m.end() + n);
        if last_match_line != line_number {
            count += 1;
            last_match_line = line_number;
            if !args.count && !args.files_with_matches && !args.quiet && !args.only_matching {
                append_line(
                    &mut out,
                    label,
                    show_path,
                    !args.no_line_number,
                    line_number + 1,
                    &text[line_start..line_end],
                );
            }
        }
        if args.only_matching
            && !m.as_str().is_empty()
            && !args.count
            && !args.files_with_matches
            && !args.quiet
        {
            append_line(
                &mut out,
                label,
                show_path,
                !args.no_line_number,
                line_number + 1,
                m.as_str(),
            );
        }
        cursor = m.end();
    }
    (count, out)
}

fn scan_lines(
    text: &str,
    re: &regex::Regex,
    args: &Args,
    label: &str,
    show_path: bool,
) -> (usize, String) {
    let mut out = String::new();
    let mut count = 0;
    for (line_number, line) in text.lines().enumerate() {
        if re.is_match(line) != args.invert_match {
            count += 1;
            if args.count || args.files_with_matches || args.quiet {
                continue;
            }
            if args.only_matching && !args.invert_match {
                for m in re.find_iter(line).filter(|m| !m.as_str().is_empty()) {
                    append_line(
                        &mut out,
                        label,
                        show_path,
                        !args.no_line_number,
                        line_number + 1,
                        m.as_str(),
                    );
                }
            } else {
                append_line(
                    &mut out,
                    label,
                    show_path,
                    !args.no_line_number,
                    line_number + 1,
                    line,
                );
            }
        }
    }
    (count, out)
}

fn append_line(
    out: &mut String,
    label: &str,
    show_path: bool,
    line_numbers: bool,
    number: usize,
    line: &str,
) {
    if show_path {
        out.push_str(label);
        out.push(':');
    }
    if line_numbers {
        let _ = write!(out, "{number}");
        out.push(':');
    }
    out.push_str(line);
    out.push('\n');
}

#[cfg(test)]
mod tests {
    use super::*;
    fn test_args() -> Args {
        Args {
            pattern: String::new(),
            paths: vec![],
            ignore_case: false,
            hidden: false,
            no_ignore: false,
            threads: None,
            index: false,
            no_index: true,
            quiet: false,
            files_with_matches: false,
            invert_match: false,
            no_line_number: false,
            no_filename: false,
            count: false,
            only_matching: false,
            word_regexp: false,
            fixed_strings: false,
            globs: vec![],
            files: false,
            stats: false,
            stdin: false,
        }
    }
    #[test]
    fn regex_finds_lines_and_skips_binary() {
        let root = std::env::temp_dir().join(format!("zero-grep-test-{}", std::process::id()));
        std::fs::create_dir_all(&root).unwrap();
        let text = root.join("text.rs");
        std::fs::write(&text, "alpha\nBeta 42\nomega\n").unwrap();
        let bin = root.join("binary");
        std::fs::write(&bin, b"Beta\0skip").unwrap();
        let invalid = root.join("invalid-utf8");
        std::fs::write(&invalid, [0xff]).unwrap();
        let re = RegexBuilder::new(r"beta \d+")
            .case_insensitive(true)
            .build()
            .unwrap();
        let args = test_args();
        assert_eq!(
            scan(&text, &re, &args).unwrap().1,
            format!("{}:2:Beta 42\n", text.display())
        );
        assert!(scan(&bin, &re, &args).is_none());
        assert!(scan(&invalid, &re, &args).is_none());
        let re = RegexBuilder::new("a|e").build().unwrap();
        assert_eq!(scan(&text, &re, &args).unwrap().1.lines().count(), 3);
        let re = RegexBuilder::new("^Beta").multi_line(true).build().unwrap();
        assert_eq!(
            scan(&text, &re, &args).unwrap().1,
            format!("{}:2:Beta 42\n", text.display())
        );
        let multiline = root.join("multiline.txt");
        std::fs::write(&multiline, "static\nint fn_probe()\n").unwrap();
        let re = RegexBuilder::new(r"static\s+int\s+\w+_probe\(")
            .build()
            .unwrap();
        assert!(scan(&multiline, &re, &args).is_none());
        std::fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn scan_covers_empty_inverted_and_output_modes() {
        let re = RegexBuilder::new("beta").build().unwrap();
        let args = test_args();
        assert_eq!(
            scan_text("sample", "", &re, &args, true),
            (0, String::new())
        );
        assert_eq!(
            scan_bytes("stdin", &[0xff], &re, &args, true),
            (0, String::new())
        );

        let text = "alpha beta\nomega\nbeta\n";
        let (count, output) = scan_text("sample", text, &re, &args, true);
        assert_eq!(count, 2);
        assert_eq!(output, "sample:1:alpha beta\nsample:3:beta\n");

        let mut args = test_args();
        args.only_matching = true;
        assert_eq!(
            scan_text("sample", text, &re, &args, true),
            (2, "sample:1:beta\nsample:3:beta\n".into())
        );

        let mut args = test_args();
        args.no_line_number = true;
        args.no_filename = true;
        assert_eq!(
            scan_text("sample", text, &re, &args, false),
            (2, "alpha beta\nbeta\n".into())
        );

        let mut args = test_args();
        args.invert_match = true;
        assert_eq!(
            scan_text("sample", text, &re, &args, true),
            (1, "sample:2:omega\n".into())
        );

        let re = RegexBuilder::new("$").multi_line(true).build().unwrap();
        assert_eq!(
            scan_text("sample", "alpha\n", &re, &test_args(), true),
            (1, "sample:1:alpha\n".into())
        );

        let re = RegexBuilder::new(r"beta\nomega|beta")
            .multi_line(true)
            .build()
            .unwrap();
        let mut args = test_args();
        args.only_matching = true;
        assert_eq!(
            scan_text("sample", "beta\nomega\nbeta\n", &re, &args, true),
            (2, "sample:1:beta\nsample:3:beta\n".into())
        );

        let mut args = test_args();
        args.invert_match = true;
        args.count = true;
        assert_eq!(
            scan_text("sample", text, &re, &args, true),
            (1, String::new())
        );
    }

    #[test]
    fn run_supports_word_glob_file_listing_and_stats() {
        let root = std::env::temp_dir().join(format!("zero-grep-modes-{}", std::process::id()));
        std::fs::create_dir_all(&root).unwrap();
        let source = root.join("sample.rs");
        std::fs::write(&source, "alphabetabeta\nbeta\n").unwrap();
        std::fs::write(root.join("notes.txt"), "beta\n").unwrap();

        let args = Args {
            pattern: "beta".into(),
            paths: vec![root.clone()],
            word_regexp: true,
            globs: vec!["*.rs".into()],
            files: true,
            ..test_args()
        };
        assert!(run(args).unwrap());

        let args = Args {
            pattern: "beta".into(),
            paths: vec![source],
            word_regexp: true,
            stats: true,
            no_filename: true,
            no_line_number: true,
            ..test_args()
        };
        assert!(run(args).unwrap());
        std::fs::remove_dir_all(root).unwrap();
    }

    #[cfg(unix)]
    #[test]
    fn scan_falls_back_when_mmap_is_unavailable() {
        let re = RegexBuilder::new("anything").build().unwrap();
        assert!(scan(Path::new("/dev/null"), &re, &test_args()).is_none());
    }

    #[cfg(windows)]
    #[test]
    fn scan_falls_back_when_windows_device_cannot_be_mapped() {
        let re = RegexBuilder::new("anything").build().unwrap();
        assert!(scan(Path::new("NUL"), &re, &test_args()).is_none());
    }

    #[test]
    fn run_searches_direct_file_and_returns_no_match() {
        let root = std::env::temp_dir().join(format!("zero-grep-run-{}", std::process::id()));
        std::fs::create_dir_all(&root).unwrap();
        let file = root.join("one.txt");
        std::fs::write(&file, "alpha\n").unwrap();
        let args = Args {
            pattern: "missing".into(),
            paths: vec![file],
            threads: Some(1),
            ..test_args()
        };
        assert!(!run(args).unwrap());
        std::fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn run_walks_directory_and_matches_regex() {
        let root = std::env::temp_dir().join(format!("zero-grep-walk-{}", std::process::id()));
        std::fs::create_dir_all(root.join("nested")).unwrap();
        std::fs::write(root.join("nested/a.txt"), "x42\n").unwrap();
        let args = Args {
            pattern: r"x\d+".into(),
            paths: vec![root.clone()],
            ..test_args()
        };
        assert!(run(args).unwrap());
        std::fs::remove_dir_all(root).unwrap();
    }
}
