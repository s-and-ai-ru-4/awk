# Anagram reference: cost of encode

The reference lowercases the key and each candidate, then calls `encode`. For a word of length `n`, `split(word, letters, "")` creates `n` character entries. The reference sets `PROCINFO["sorted_in"] = "@val_str_asc"`, so iterating the array visits characters in value-sorted order. That ordering is the dominant non-linear part (typically `O(n log n)`); the loop then runs `n` iterations to concatenate the ordered characters.

## Measured sizes, operations, and timings

All measurements ran after asserting correctness against the enabled Bats suite (`16/16` cases, including `no matches`, `detects two anagrams`, and `does not detect anagram subsets`) and verifying `encode()` and `anagram.awk` outputs on each benchmark input. Each size was measured across 5 repetitions of 5,000 in-process `encode()` calls using `gawk -l time` (`gettimeofday()`), excluding gawk startup time:

| Word length (`n`) | `split` entries | Loop iterations | Median (5,000 calls) | Median per call |
| ---: | ---: | ---: | ---: | ---: |
| 32 | 32 | 32 | 0.017664 s | 3.533 us |
| 128 | 128 | 128 | 0.063238 s | 12.648 us |
| 512 | 512 | 512 | 0.244172 s | 48.834 us |

## Limits of the conclusion

- Timings were recorded on a single macOS host (`GNU Awk 5.4.2`) with lowercase ASCII words; absolute durations depend on CPU load, allocator behavior, and gawk version.
- The `O(n log n)` sorting term and `O(n)` concatenation cost apply to the ASCII single-byte domain tested here; multi-byte UTF-8 locales or much larger `n` (where string reallocation inside `encoded = encoded letters[i]` can grow quadratically if not buffered) are outside the tested range.
- In full exercise runs, overall runtime also includes process startup and per-line `tolower($0)` filtering across candidate words, which are excluded from the `encode()` micro-benchmark.

## Reproducible measurement and evidence

Run:

```sh
python3 work/R06-T025/check.py
```

Saved evidence in `work/R06-T025/`:

- `work/R06-T025/check.py`
- `work/R06-T025/results.json`
- `work/R06-T025/timings.json`
- `work/R06-T025/inputs-expected-actual.json`
- `work/R06-T025/tool-versions.json`
- `work/R06-T025/validator-reference.tap`

Correctness is asserted before timing, and the learner stub (`exercises/practice/anagram/anagram.awk`) remains untouched.
