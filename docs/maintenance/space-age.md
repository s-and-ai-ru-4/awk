# Maintenance Note: `space-age` Reference Complexity (`R06-T045`)

## Input Size & Fixed Domain Definition
- **Unit of input size:** 1 input record (`<planet> <seconds>`) containing 2 whitespace-separated fields (`$1` = planet name string, `$2` = age in seconds) passed on standard input.
- **Fixed domain bound:** The problem specification defines a fixed finite domain of **8 valid planets** (`Mercury`, `Venus`, `Earth`, `Mars`, `Jupiter`, `Saturn`, `Uranus`, `Neptune`), plus 1 invalid-planet error branch.
- Because the domain size is strictly bounded ($N = 8$ planets, $1$ record per execution) and does not scale to arbitrary multi-record collections, this study documents the exact executed AWK operations and fixed bound rather than inventing a synthetic multi-row loop benchmark.

## Branch & Operation Table (5-Run Verification)
Each valid input performs 9 `BEGIN` assignments, 1 hash lookup (`earth_ratio[$1]`), 2 floating-point divisions, and 1 `printf` call (**13 total AWK operations**). Invalid planets take the `else` branch (**12 total AWK operations** before `exit 1`).

| Test Case | Input (`$1 $2`) | Expected Output | Actual Output | `BEGIN` Ops | Record Ops | Total AWK Ops |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `age on Earth` | `Earth 1000000000` | `31.69` | `31.69` | 9 | 4 | **13** |
| `age on Mercury` | `Mercury 2134835688` | `280.88` | `280.88` | 9 | 4 | **13** |
| `age on Venus` | `Venus 189839836` | `9.78` | `9.78` | 9 | 4 | **13** |
| `invalid planet causes error` | `Sun 1000000` | stderr + exit `1` | stderr + exit `1` | 9 | 3 | **12** |

*Full 5-repetition median wall-clock measurements and tool versions are recorded in `work/R06-T045/results.json` via `python3 work/R06-T045/check.py`.*

## Algorithm Cost vs. Process Startup / Compilation Time
- **Process startup & compilation overhead:** Invoking `gawk` per query pays OS process creation, AWK bytecode parsing/compilation, and `BEGIN` hash-table initialization (9 assignments) on every run.
- **Algorithm execution cost:** Once compiled, evaluating the input record takes **$O(1)$ constant time** and **$O(1)$ space** (1 associative lookup and 2 scalar divisions), completely independent of the numeric magnitude of `<seconds>`.

## Limit of the Conclusion
- This $O(1)$ bound applies strictly to single-record planet queries within the fixed 8-planet specification.
- If `space-age` were adapted to stream $M$ records in a single process, `BEGIN` setup would amortize to $O(1)$ per record while total runtime would scale linearly as $\Theta(M)$ dominated by line-splitting and `printf` I/O.
- In single-query CLI execution, wall-clock latency is dominated by `gawk` process startup rather than arithmetic cost.
