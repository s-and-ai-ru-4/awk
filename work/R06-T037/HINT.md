# AWK Guidance for `killer-sudoku-helper`: Using `NF` and `$NF` as a Backtracking Combination Stack

## 1. Examining the Candidate Constructs in `.meta/example.awk`

When connecting the `killer-sudoku-helper` specification to AWK, consider how `.meta/example.awk` is structured:

1. **Record/field splitting and dynamic `$1..$NF` record reconstruction (`NF = 0`, `NF++`, `$NF = ...`, `print`, `NF--`):**
   - Used both to parse the variable-length input record (`cageSum = $1`, `cageSize = $2`, and excluded digits `$3..$NF`) **and** inside `generate_recursive` to maintain the active backtracking combination directly in AWK's positional fields `$1..$NF`.
2. **Associative-array membership (`in`) vs. traversal (`for (k in arr)`):**
   - `generate_recursive` checks excluded digits in $O(1)$ time with `!(remainingSum in ExcludedDigits)` and `if (digit in ExcludedDigits)`, but **never traverses** the associative array (`for (k in ExcludedDigits)` does not appear in `example.awk`), because `for (k in arr)` visits keys in arbitrary hash order whereas Killer Sudoku requires combinations in sorted order.
3. **Numeric coercion:**
   - Input fields `$1` and `$2` are compared and subtracted arithmetically, while `ExcludedDigits[$i] = 1` indexes by string key without requiring special coercion tricks.

### Chosen Construct Used by `generate_recursive`: Dynamic Field-Stack Manipulation (`NF` and `$NF`)

In `exercises/practice/killer-sudoku-helper/.meta/example.awk`, the main action block resets `NF = 0` after reading the input fields, and `generate_recursive` uses `NF` and `$NF` as a mutable call stack:

```awk
# From exercises/practice/killer-sudoku-helper/.meta/example.awk (lines 10-19, 26-30):
    NF = 0
    generate_recursive(1, cageSum, cageSize)
...
function generate_recursive(currentStartDigit, remainingSum, remainingSize,   maxPossibleFirstDigit, digit) {
    NF++
    if (remainingSize == 1) {
        if (currentStartDigit <= remainingSum && remainingSum <= MaxDigit && !(remainingSum in ExcludedDigits)) {
            $NF = remainingSum
            print
        }
    } else {
        ...
            $NF = digit
            generate_recursive(digit + 1, remainingSum - digit, remainingSize - 1)
        ...
    }
    NF--
}
```

### Why This Matters for `killer-sudoku-helper`
- Each test case asks for all valid ascending $k$-digit combinations summing to `cageSum`, printed one combination per line with single-space separation (e.g., `1 2 4` for input `7 3`).
- In AWK, incrementing `NF++` extends the current record by one field, assigning `$NF = digit` writes the current recursion depth's digit into the last field and automatically rebuilds `$0` joining `$1..$NF` with `OFS` (default `" "`), a bare `print` outputs `$0` directly at a leaf, and `NF--` pops the stack frame on backtrack.
- This eliminates manual string concatenation, delimiter- trimming logic, or separate stack array copying.

---

## 2. Micro-example 1: Using `NF` and `$NF` as a backtracking digit stack (`NF = 0`, `NF++`, `$NF = ...`, `NF--`)

The following standalone snippet reproduces how `NF = 0`, `NF++`, `$NF = ...`, and `NF--` push and pop candidate digits in `$0` without solving the full exercise:

```awk
{
    sum = $1; size = $2
    NF = 0
    NF++; $NF = 1
    NF++; $NF = 2
    NF++; $NF = 4
    print "depth=" NF ": [" $0 "]"
    NF--
    $NF = 3
    print "backtrack depth=" NF ": [" $0 "]"
}
```

**Input (`stdin`):** `7 3`

**Captured Output (`gawk` and `awk`):**
```text
depth=3: [1 2 4]
backtrack depth=2: [1 3]
```

**What happens:**
1. `NF = 0` clears the input fields (`$1 = "7"`, `$2 = "3"`) from the active record.
2. Three `NF++; $NF = ...` operations push `1`, `2`, and `4` into `$1`, `$2`, and `$3`, causing AWK to reconstruct `$0` as `"1 2 4"` (`depth=3`).
3. `NF--` pops `$3` (`depth=2`), and `$NF = 3` overwrites `$2` with `3`, rebuilding `$0` as `"1 3"`.

---

## 3. Micro-example 2 (Pitfall): Omitting `NF = 0` before `NF++` / `$NF` leaves input fields in `$0`

A common pitfall when repurposing `$1..$NF` as an output buffer is **forgetting to reset `NF = 0`** after reading the input parameters `$1` (`cageSum`) and `$2` (`cageSize`):

```awk
{
    sum = $1; size = $2
    # Pitfall: NF is still 2 from the input record "7 3" because NF = 0 was omitted
    NF++; $NF = 1
    NF++; $NF = 2
    NF++; $NF = 4
    print "depth=" NF ": [" $0 "]"
}
```

**Input (`stdin`):** `7 3`

**Captured Output (`gawk` and `awk`):**
```text
depth=5: [7 3 1 2 4]
```

### Why the Outcomes Differ and Relevance to `killer-sudoku-helper`
- When AWK reads the input line `7 3`, it automatically splits the line into `NF = 2` fields (`$1 = "7"`, `$2 = "3"`).
- In **Micro-example 1**, `NF = 0` resets the field count to `0` before any `NF++` push occurs, so the first pushed digit becomes `$1` (`[1 2 4]`).
- In **Micro-example 2**, omitting `NF = 0` leaves `NF == 2`, so the first `NF++` advances `NF` to `3` and writes candidate digits into `$3`, `$4`, and `$5`, prefixing every printed combination with the raw input parameters `7 3` (`[7 3 1 2 4]`).
- *(Related recursion note in `generate_recursive`)*: Notice also that in `function generate_recursive(currentStartDigit, remainingSum, remainingSize,   maxPossibleFirstDigit, digit)`, the loop counter `digit` and bound `maxPossibleFirstDigit` are declared as extra trailing parameters. In AWK, variables not listed in the function header are **global**, so omitting `digit` from the parameter list would cause recursive calls at depth $d+1$ to clobber the loop counter at depth $d$.

### Language Reference
- [GNU Awk User's Guide — Changing the Contents of a Field & Understanding `NF`](https://www.gnu.org/software/gawk/manual/html_node/Changing-Fields.html)

---

## 4. Tool Versions and Verification Limits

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
- **Historical POSIX edge case on `NF--` without subsequent `$NF` assignment:** In POSIX AWK and modern `gawk` 5.4.2 / macOS BSD `awk` 20200816, decrementing `NF` rebuilds `$0` to drop trailing fields, and `generate_recursive` always assigns `$NF = remainingSum` right before `print`. Older legacy AWK implementations from the 1980s (`oawk`) were not tested.
