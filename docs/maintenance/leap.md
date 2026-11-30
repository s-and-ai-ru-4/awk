# Leap Reference Complexity and Cost

This page documents the time/space cost and fixed-domain operation bounds of
`exercises/practice/leap/.meta/example.awk`.

## Input Size Definition

- **Input unit:** One single-record integer year `$1` (1 record, 1 field).
- **Fixed-domain property:** Every year is evaluated by the same fixed-depth
  divisibility predicate (`% 4`, `% 100`, `% 400`). There are no loops, no
  recursion, and no arrays or growing data structures.

## Branch and Operation Bound (`O(1)` Time, `O(1)` Space)

Short-circuit evaluation of `$1 % 4 == 0 && ($1 % 100 != 0 || $1 % 400 == 0)`
yields four execution paths with a strict worst-case bound of **3 modulo
operations and 3 comparisons** per record:

| Representative Case (UUID) | Input (`$1`) | Branch Taken | Modulos Executed | Comparisons Executed | Output | Complexity |
| --- | --- | --- | --- | --- | --- | --- |
| `year not divisible by 4 in common year` (`6466b30d-519c-438e-935d-388224ab5223`) | `2015` | `$1 % 4 != 0` (`&&` short-circuits) | `1` (`% 4`) | `1` | `false` | `O(1)` |
| `year divisible by 2, not divisible by 4 in common year` (`ac227e82-ee82-4a09-9eb6-4f84331ffdb0`) | `1970` | `$1 % 4 != 0` (`&&` short-circuits) | `1` (`% 4`) | `1` | `false` | `O(1)` |
| `year divisible by 4, not divisible by 100 in leap year` (`4fe9b84c-8e65-489e-970b-856d60b8b78e`) | `1996` | `$1 % 4 == 0 && $1 % 100 != 0` (`\|\|` short-circuits) | `2` (`% 4`, `% 100`) | `2` | `true` | `O(1)` |
| `year divisible by 100, not divisible by 400 in common year` (`78a7848f-9667-4192-ae53-87b30c9a02dd`) | `2100` | `$1 % 100 == 0 && $1 % 400 != 0` | `3` (`% 4`, `% 100`, `% 400`) | `3` | `false` | `O(1)` |
| `year divisible by 400 is leap year` (`42ee56ad-d3e6-48f1-8e3f-c84078d916fc`) | `2000` | `$1 % 100 == 0 && $1 % 400 == 0` | `3` (`% 4`, `% 100`, `% 400`) | `3` | `true` | `O(1)` |

## Algorithm Cost vs. Process Startup and Compilation Time

- **Algorithm work:** `O(1)` (`1` to `3` integer modulo operations plus `1` print
  action per record).
- **Process startup & compilation:** Each `gawk -f leap.awk` invocation spawns
  a child process, parses/compiles the 2-rule AWK program, reads one stdin
  record, and exits. Across `5` repetitions per branch input (with input and
  environment held constant after asserting correctness), observed medians stay
  flat around ~5 ms regardless of whether 1, 2, or 3 modulo checks execute
  (full per-run samples and medians are recorded in `work/R06-T055/timings.json`).

## Limits of the Conclusion

- The `O(1)` time bound applies per single-year record within standard `gawk`
  double-precision / exact integer range.
- Feeding `N` year records on stdin in a single `gawk` invocation executes the
  pattern-action rules once per record (`<= 3N` modulo checks), which scales as
  `O(N)` in the number of input records.
- No optimization or speedup is claimed; correctness across all `9/9` enabled
  Bats cases is verified before any timing measurement.

## Verification

```sh
python3 work/R06-T055/check.py
bin/validate_one_exercise exercises/practice/leap
```
