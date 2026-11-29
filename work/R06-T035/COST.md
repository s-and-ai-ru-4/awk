# Cost Model and Scaling Analysis: `encrypt` in `exercises/practice/affine-cipher/.meta/example.awk`

## 1. Definition of Input Size

In `exercises/practice/affine-cipher/.meta/example.awk`, each input line is a pipe-delimited record of the form `mode|a|b|phrase` (`FS = "|"`), where:
- `$1` is the operation mode (`"encode"` or `"decode"`),
- `$2` (`a`) and `$3` (`b`) are the integer key parameters for the alphabet of fixed size `M = 26`, and
- `$4` is the input phrase of raw character length $L = \text{length}(\$4)$ containing $N \le L$ valid alphanumeric characters (`[[:alnum:]]`), composed of $N_{\alpha}$ ASCII letters (`a`–`z`, `A`–`Z`) and $N_d = N - N_{\alpha}$ digits (`0`–`9`).

The domain is **not** fixed-size: while the alphabet size $M = 26$ is a constant, an input phrase can be arbitrarily long. Therefore, the natural exercise-domain input size is **$N$, the number of valid alphanumeric symbols in the phrase** (with raw phrase length $L$ governing initial non-alphanumeric stripping).

## 2. Plain-Words Cost of `encrypt` and Record Processing

In `exercises/practice/affine-cipher/.meta/example.awk`:
```awk
function encrypt(x) { return floorMod(a * x + b, M) }
function floorMod(n, m) { return (n % m + m) % m }
```

### Work that happens once per process (`BEGIN` block — $O(M) = O(1)$)
- Sets `FS = "|"`.
- Splits the 26-character literal `"abcdefghijklmnopqrstuvwxyz"` into the array `Alphabet[1..26]` (`M = 26`).
- Runs a 26-iteration loop populating the associative array `AlphaIdx[letter] = i` for $1 \le i \le 26$.

### Work that happens once per input record (Key validation & setup — $O(\log(\min(a, M))) = O(1)$)
- Reads `a = $2` and `b = $3`.
- Validates the coprime key constraint `assert(gcd(a, M) == 1, "a and m must be coprime.")`. Since $M = 26$ is fixed, Euclidean `gcd(a, 26)` takes at most 8 recursive calls (a tiny constant cost). If $\gcd(a, 26) \ne 1$, `_assert_exit` terminates immediately with exit status `1`.
- For `$1 == "encode"`, binds indirect function names `fun = "encrypt"` and `post = "grouped"`.

### Work that happens per character during encoding
1. **Preprocessing ($O(L)$ time and $O(N)$ space):**
   - `gensub(/[^[:alnum:]]/, "", "g", $4)` scans all $L$ raw characters and strips spaces/punctuation, leaving $N$ alphanumeric characters.
   - `tolower(...)` converts those $N$ characters to lowercase.
   - `split(..., chars, "")` splits the cleaned string into `chars[1..N]`.
2. **Per-symbol encryption loop (`for (i = 1; i <= n; i++)`):**
   - Tests `if (chars[i] in AlphaIdx)` in $O(1)$ average hash-table lookup time.
   - **If `chars[i]` is a letter ($N_{\alpha}$ times):**
     - Calls `@fun(AlphaIdx[chars[i]] - 1)` which invokes `encrypt(x)` with $x \in \{0, \dots, 25\}$.
     - **Inside `encrypt(x)` ($O(1)$ per call):** computes `a * x + b` (1 multiplication, 1 addition) and passes the result to `floorMod(n, 26)`, which performs `(n % m + m) % m` (2 modulo operations, 1 addition) — **exactly 5 primitive arithmetic operations per letter**.
     - Looks up `Alphabet[idx + 1]` and appends it to `output` (`output = output Alphabet[idx + 1]`).
   - **If `chars[i]` is a digit ($N_d$ times):**
     - Skips `encrypt(x)` and appends `chars[i]` unchanged (`output = output chars[i]`).
3. **Post-processing (`grouped(output)`):**
   - Slices `output` into 5-character blocks using `substr(str, i, 5)` ($\lceil N / 5 \rceil$ calls) joined by single spaces (`result = result " " substr(str, i, 5)`).

### Asymptotic Complexity (Big-O)
- **`encrypt(x)` per call:** $\Theta(1)$ time and $\Theta(1)$ space (5 arithmetic operations).
- **Total `encrypt(x)` work across a phrase of $N$ alphanumeric symbols:** $\Theta(N_{\alpha}) = O(N)$ time ($5 N_{\alpha}$ arithmetic operations).
- **End-to-end record encoding time:**
  - Arithmetic & cipher evaluation: $\Theta(N)$.
  - String accumulation (`output = output ...` and `result = result " " ...`): in GNU Awk, repeated string reassignment grows the buffer across $N$ iterations; for small-to-moderate $N$ ($N \le 10^4$) linear preprocessing and per-character loop overhead dominate, whereas at very large $N$ ($N \sim 10^5$) repeated string reallocation/copying adds a super-linear $O(N^2)$ memory-copy term.
- **Space complexity:** $\Theta(N)$ to hold the `chars[1..N]` array and the output strings.

## 3. Separation of Algorithm Work from Process Startup

**Process startup and GNU Awk script compilation (including loading `@include "assert"` and initializing the 26-entry `Alphabet`/`AlphaIdx` tables in `BEGIN`) require a constant baseline median of 5.5797 ms on an empty phrase ($N = 0$), which is completely independent of phrase length $N$; all time above 5.5797 ms represents actual per-record algorithm execution (`gensub`/`tolower`/`split`, the $N$-step `encrypt(x)` loop, and `grouped()` formatting).**

## 4. Measurement Table (Startup Baseline + 3 Valid Domain Sizes, 7 Repetitions Each)

- **Key used:** `a = 5`, `b = 7` ($\gcd(5, 26) = 1$, valid coprime key).
- **Input composition:** Deterministic valid alphanumeric strings with 90% letters and 10% digits (`AbCdEfGhI1...`), so every size $N \in \{1\,000,\; 10\,000,\; 100\,000\}$ invokes `encrypt(x)` exactly $0.9 N$ times and passes $0.1 N$ digits through unchanged.
- **Correctness check:** Every output was verified for exact character-for-character equality against an independent reference implementation **before** recording any timing.

| Input Size ($N$ symbols) | Repetitions | All Individual Runs (ms) | Median Total (ms) | Min–Max Total (ms) | Net Algorithm Median (ms) | `encrypt(x)` Calls | `encrypt` / `floorMod` Arithmetic Ops | `grouped()` `substr` Calls |
|--------------------------|-------------|--------------------------|-------------------|--------------------|---------------------------|--------------------|---------------------------------------|----------------------------|
| Startup baseline (empty phrase) | 7 | `5.39, 5.58, 5.97, 5.67, 5.39, 5.58, 5.37` | **5.5797** | 5.3696–5.9750 | **0.0000** | 0 | 0 | 1 |
| N = 1,000 symbols | 7 | `7.08, 6.56, 5.91, 5.85, 6.05, 6.23, 5.96` | **6.0525** | 5.8478–7.0770 | **0.4728** | 900 | 4,500 | 200 |
| N = 10,000 symbols | 7 | `8.77, 8.86, 8.71, 8.81, 8.85, 8.64, 9.11` | **8.8113** | 8.6416–9.1128 | **3.2316** | 9,000 | 45,000 | 2,000 |
| N = 100,000 symbols | 7 | `36.34, 35.29, 36.02, 35.30, 34.83, 35.61, 35.91` | **35.6122** | 34.8317–36.3402 | **30.0325** | 90,000 | 450,000 | 20,000 |

### Empirical Scaling Observation
- From $N = 1\,000$ to $N = 10\,000$ ($10\times$ input growth), `encrypt(x)` calls grow exactly $10\times$ ($900 \to 9\,000$, executing $45\,000$ arithmetic operations) and net algorithm execution time grows roughly linearly with $N$.
- From $N = 10\,000$ to $N = 100\,000$ ($10\times$ input growth), `encrypt(x)` calls again grow strictly linearly ($9\,000 \to 90\,000$, executing $450\,000$ arithmetic operations), and net algorithm execution time scales approximately $9.1\times$ (near-linear scaling at $\sim 0.30$–$0.33\;\text{ms}$ per $1\,000$ symbols).

## 5. Tool Versions and Verification Limits

### Tool Versions
- **OS / Kernel:** `Darwin 27.0.0 (arm64) - macOS-27.0.1-arm64-arm-64bit-Mach-O`
- **Python 3:** `Python 3.14.7`
- **GNU Awk (`gawk`):** `GNU Awk 5.4.2, API 4.1, PMA Avon 8-g1, (GNU MPFR 4.2.2, GNU MP 6.3.0)`
- **System `awk`:** `awk version 20200816`
- **Bats:** `Bats 1.14.0`
- **Bash:** `GNU bash, version 5.3.20(1)-release (aarch64-apple-darwin27.0.0)`
- **jq:** `jq-1.8.2`
- **Git:** `git version 2.55.0`

### What Could Not Be Verified / Limits of Conclusion
- **Internal `gawk` C-level sub-timers:** Without recompiling `gawk` with profiling hooks or modifying `example.awk`, individual microsecond splits between `encrypt(x)` arithmetic and string concatenation (`output = output ...`) inside the same AWK loop cannot be read from hardware counters directly; instead, we combined exact deterministic operation counts ($5 N_{\alpha}$ arithmetic operations vs. $N$ string concatenations) with external wall-clock medians minus the measured $N = 0$ startup baseline.
- **Cross-platform / non-GNU AWK implementations:** `example.awk` relies on GNU Awk extensions (`@include "assert"`, `gensub`, and indirect function calls `@fun` / `@post`), so timings apply specifically to GNU Awk 5.4.2 on macOS arm64 and were not measured on POSIX `nawk` or `mawk`.
