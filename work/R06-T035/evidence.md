# R06-T035 Evidence: `exercises/practice/affine-cipher`

- **Student:** Yash Jit (`2601010399`)
- **Task:** R06-T035 (Task 2 of 5)
- **Exercise:** `exercises/practice/affine-cipher`
- **Resolved paths from `.meta/config.json`:** solution=`affine-cipher.awk`, test=`test-affine-cipher.bats`, example=`.meta/example.awk`
- **Validator command:** `bin/validate_one_exercise exercises/practice/affine-cipher` (in temporary copy)
- **Validator return code:** `0`
- **Executed cases:** `16` / `16` (`16` passed, `0` failed)
- **Learner stub unsolved & unchanged:** `unsolved=True`, `unchanged=True` (SHA-256: `f24fb8f97ca628345685ef6e78f349d5cfe86bee162f48c84ce2842abed28552`)

## 1. Canonical Test Cases (Inputs, Expected vs. Actual)

| # | Test Case | Input Record | Expected Status | Actual Status | Expected Output | Actual Output | Result |
|---|-----------|--------------|-----------------|---------------|-----------------|---------------|--------|
| 1 | `encode yes` | `encode|5|7|yes` | `0` | `0` | `xbt` | `xbt` | PASS |
| 2 | `encode no` | `encode|15|18|no` | `0` | `0` | `fu` | `fu` | PASS |
| 3 | `encode OMG` | `encode|21|3|OMG` | `0` | `0` | `lvz` | `lvz` | PASS |
| 4 | `encode O M G` | `encode|25|47|O M G` | `0` | `0` | `hjp` | `hjp` | PASS |
| 5 | `encode mindblowingly` | `encode|11|15|mindblowingly` | `0` | `0` | `rzcwa gnxzc dgt` | `rzcwa gnxzc dgt` | PASS |
| 6 | `encode numbers` | `encode|3|4|Testing,1 2 3, testing.` | `0` | `0` | `jqgjc rw123 jqgjc rw` | `jqgjc rw123 jqgjc rw` | PASS |
| 7 | `encode deep thought` | `encode|5|17|Truth is fiction.` | `0` | `0` | `iynia fdqfb ifje` | `iynia fdqfb ifje` | PASS |
| 8 | `encode all the letters` | `encode|17|33|The quick brown fox jumps over the lazy dog.` | `0` | `0` | `swxtj npvyk lruol iejdc blaxk swxmh qzglf` | `swxtj npvyk lruol iejdc blaxk swxmh qzglf` | PASS |
| 9 | `encode with a not coprime to m` | `encode|6|17|This is a test.` | `non-zero` | `1` | `a and m must be coprime.` | `-:1: assertion failed: a and m must be coprime.` | PASS |
| 10 | `decode exercism` | `decode|3|7|tytgn fjr` | `0` | `0` | `exercism` | `exercism` | PASS |
| 11 | `decode a sentence` | `decode|19|16|qdwju nqcro muwhn odqun oppmd aunwd o` | `0` | `0` | `anobstacleisoftenasteppingstone` | `anobstacleisoftenasteppingstone` | PASS |
| 12 | `decode numbers` | `decode|25|7|odpoz ub123 odpoz ub` | `0` | `0` | `testing123testing` | `testing123testing` | PASS |
| 13 | `decode all the letters` | `decode|17|33|swxtj npvyk lruol iejdc blaxk swxmh qzglf` | `0` | `0` | `thequickbrownfoxjumpsoverthelazydog` | `thequickbrownfoxjumpsoverthelazydog` | PASS |
| 14 | `decode with no spaces in input` | `decode|17|33|swxtjnpvyklruoliejdcblaxkswxmhqzglf` | `0` | `0` | `thequickbrownfoxjumpsoverthelazydog` | `thequickbrownfoxjumpsoverthelazydog` | PASS |
| 15 | `decode with too many spaces` | `decode|15|16|vszzm    cly   yd cg    qdp` | `0` | `0` | `jollygreengiant` | `jollygreengiant` | PASS |
| 16 | `decode with a not coprime to m` | `decode|13|5|Test` | `non-zero` | `1` | `a and m must be coprime.` | `-:1: assertion failed: a and m must be coprime.` | PASS |

## 2. Scaling Measurements & Operation Counts (`a = 5, b = 7, M = 26`)

> **Separation of process startup vs. algorithm work:** Process startup and gawk script compilation (plus the BEGIN block constructing the 26-letter Alphabet and AlphaIdx lookup tables and per-record gcd(a, 26) key validation) impose a fixed baseline overhead of 5.580 ms when measured on an empty phrase (N = 0), whereas the algorithm work (gensub/tolower/split preprocessing, N loop iterations with O(1) encrypt(x) = floorMod(a * x + b, 26) calls per letter, and grouped() 5-character chunking) is strictly separate and scales with input phrase length N.

| Case / Input Size $N$ | Repetitions | Median Total (ms) | Min–Max Total (ms) | Net Algorithm Median (ms) | `encrypt(x)` Calls | `floorMod` Arithmetic Ops | `grouped` `substr` Calls | Output SHA-256 (prefix) |
|-----------------------|-------------|-------------------|--------------------|---------------------------|--------------------|---------------------------|--------------------------|-------------------------|
| Startup baseline (empty phrase) | 7 | 5.5797 | 5.3696–5.9750 | 0.0000 | 0 | 0 | 1 | `e3b0c44298fc1c14...` |
| N = 1,000 symbols | 7 | 6.0525 | 5.8478–7.0770 | 0.4728 | 900 | 4,500 | 200 | `86d12038db40960f...` |
| N = 10,000 symbols | 7 | 8.8113 | 8.6416–9.1128 | 3.2316 | 9,000 | 45,000 | 2,000 | `0099c92dea1c56b8...` |
| N = 100,000 symbols | 7 | 35.6122 | 34.8317–36.3402 | 30.0325 | 90,000 | 450,000 | 20,000 | `29851b6747901a49...` |

## 3. Environment & Tool Versions

- **OS:** `Darwin 27.0.0 (arm64) - macOS-27.0.1-arm64-arm-64bit-Mach-O`
- **Python 3:** `Python 3.14.7`
- **GNU Awk (`gawk`):** `GNU Awk 5.4.2, API 4.1, PMA Avon 8-g1, (GNU MPFR 4.2.2, GNU MP 6.3.0)`
- **System `awk`:** `awk version 20200816`
- **Bats:** `Bats 1.14.0`
- **Bash:** `GNU bash, version 5.3.20(1)-release (aarch64-apple-darwin27.0.0)`
- **jq:** `jq-1.8.2`
- **Git:** `git version 2.55.0`
