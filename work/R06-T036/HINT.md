# Approaching `acronym` in AWK: Field-Splitting vs. Single-Pass State Scanning

In the `acronym` exercise, whitespace and hyphens (`-`) act as word separators, whereas all other punctuation (such as apostrophes `'`, commas `,`, or underscores `_`) must be ignored without splitting a word. Below are two structurally different ways to model this rule in AWK.

---

## Approach 1: Regex Field Splitting + Per-Field Punctuation Stripping (Reference Technique)

### Main Operation & Data Representation
- **Representation:** Treats each input line as a sequence of `NF` word fields `$1, $2, ..., $NF` by configuring AWK's field separator regex in `BEGIN` to split on runs of whitespace or hyphens:
  ```awk
  BEGIN { FS = "[[:blank:]-]+" }
  ```
- **Per-field work:** Loops over `i = 1 .. NF`, strips non-alphabetic characters from `$i` in place with `gsub(/[^[:alpha:]]/, "", $i)`, and takes the first remaining letter via `substr($i, 1, 1)`, uppercasing the accumulated result at the end.

---

## Approach 2: Single-Pass Character Scanner with a Boundary State Flag (Alternative Technique)

### Main Operation & Data Representation
- **Representation:** Keeps `$0` intact as a single string of length $L = \text{length}(\$0)$ and scans left-to-right one character at a time (`ch = substr($0, pos, 1)`) while maintaining a single boolean state variable `at_word_start = 1`.
- **State transitions:**
  ```awk
  if (ch ~ /[[:blank:]-]/)      at_word_start = 1
  else if (ch ~ /[[:alpha:]]/) {
      if (at_word_start) { result = result toupper(ch); at_word_start = 0 }
  }
  # Any other punctuation (e.g. ' or _) leaves at_word_start unchanged.
  ```
- Because non-separator punctuation neither triggers a letter emission nor resets `at_word_start`, leading punctuation like `_Not_` keeps `at_word_start == 1` until `N` is reached, while internal punctuation like `Halley's` keeps `at_word_start == 0` so `s` is skipped.

---

## Worked Examples

### Example A: `"Portable Network Graphics"` $\rightarrow$ `"PNG"` (`basic`)
1. **Approach 1 (Field splitting):**
   - `FS = "[[:blank:]-]+"` splits the record into `NF = 3` fields: `$1 = "Portable"`, `$2 = "Network"`, `$3 = "Graphics"`.
   - `gsub(/[^[:alpha:]]/, "", $i)` leaves each word unchanged; `substr($i, 1, 1)` extracts `"P"`, `"N"`, `"G"`, and `toupper("PNG")` prints `PNG`.
2. **Approach 2 (Character scanner):**
   - Starts with `at_word_start = 1`, sees `'P'`, appends `'P'`, and sets `at_word_start = 0`.
   - Scans `'o'..'e'` with `at_word_start == 0` (ignored), sees `' '` (resets `at_word_start = 1`), sees `'N'` (appends `'N'`, sets `at_word_start = 0`), and repeats for `' '` and `'G'` to produce `PNG`.

### Example B: `"Complementary metal-oxide semiconductor"` $\rightarrow$ `"CMOS"` & `"Halley's Comet"` $\rightarrow$ `"HC"` (Punctuation & Apostrophes)
| Input Phrase | Step | Approach 1 (`FS` + `gsub`) | Approach 2 (State Scanner `at_word_start`) | Output |
|--------------|------|----------------------------|--------------------------------------------|--------|
| `Complementary metal-oxide semiconductor` | Hyphen `-` in `metal-oxide` | `FS = "[[:blank:]-]+"` splits `metal` (`$2`) and `oxide` (`$3`) into separate fields | Seeing `'-'` sets `at_word_start = 1`, so `'o'` in `oxide` is captured as the start of a new word | `CMOS` |
| `Halley's Comet` | Apostrophe `'` in `Halley's` | `"Halley's"` stays a single field `$1`; `gsub` strips `'` to yield `"Halleys"`, and `substr($1, 1, 1)` takes `'H'` | Seeing `'H'` sets `at_word_start = 0`; `'` is neither `[[:blank:]-]` nor `[[:alpha:]]`, so `at_word_start` stays `0` and `'s'` is skipped | `HC` |
| `The Road _Not_ Taken` | Underscores `_` in `_Not_` | `"_Not_"` is field `$3`; `gsub` removes both `_` characters to leave `"Not"`, and `substr($3, 1, 1)` takes `'N'` | Space before `_Not_` sets `at_word_start = 1`; leading `'_'` leaves `at_word_start = 1`, so `'N'` is captured next | `TRNT` |

---

## Trade-off Analysis: Clarity, Memory, and Work

| Dimension | Approach 1: Field Splitting (`FS` + `gsub`) | Approach 2: Character State Scanner |
|-----------|---------------------------------------------|-------------------------------------|
| **When it is clearer** | Clearer when you think of an acronym declaratively as *"split on spaces/hyphens, clean each word, take its first letter"* — leverages AWK's idiomatic automatic field parsing (`FS`, `NF`, `$i`). | Clearer when you want explicit control over every character class transition in one place without mutating `$i` fields (which in AWK also triggers `$0` reconstruction side effects). |
| **Extra memory used** | **$O(W + L)$ auxiliary memory** for $W = \text{NF}$ field buffers (`$1..$NF`) allocated by AWK's field splitter plus mutated copies during `gsub`. | **$O(1)$ auxiliary memory** beyond the output acronym string (stores only `at_word_start`, `pos`, `len`, and 1-character `ch`). |
| **Work performed per line of length $L$** | **Two passes over the characters:** first AWK's regex engine scans all $L$ characters to split `$0` by `FS`, and then `gsub(/[^[:alpha:]]/, "", $i)` scans the characters of every field a second time to strip punctuation. | **Single pass of exactly $L$ iterations:** visits each character once with `substr($0, pos, 1)`, without ever rewriting or shifting characters to delete punctuation. |

---

## Tool Versions and Verification Limits

### Tool Versions
- **OS / Kernel:** `Darwin 27.0.0 (arm64) - macOS-27.0.1-arm64-arm-64bit-Mach-O`
- **Python 3:** `Python 3.14.7`
- **GNU Awk (`gawk`):** `GNU Awk 5.4.2, API 4.1, PMA Avon 8-g1, (GNU MPFR 4.2.2, GNU MP 6.3.0)`
- **System `awk`:** `awk version 20200816`
- **Bats:** `Bats 1.14.0`
- **Bash:** `GNU bash, version 5.3.20(1)-release (aarch64-apple-darwin27.0.0)`
- **jq:** `jq-1.8.2`
- **Git:** `git version 2.55.0`

### What Could Not Be Verified
- **Non-ASCII / Unicode locale behavior:** All canonical `tests.toml` inputs and extra test inputs use ASCII characters under the default POSIX/`UTF-8` locale (`[[:alpha:]]`, `[[:blank:]]`). Behavior on multi-byte non-Latin scripts depends on the active `LC_CTYPE` locale configured in the user's environment.
