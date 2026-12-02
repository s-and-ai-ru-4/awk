# Hints

## AWK contract and representation

- **Input:** A single sentence passed on standard input (`$0` via `<<< '...'` in `test-pangram.bats`), not a command-line `-v` variable.
- **Output:** `"true"` or `"false"` on standard output with exit status `0`.
- **Order and error rules:** Letter order and repetition do not matter—only whether all 26 case-insensitive letters of the English alphabet appear at least once. Non-letter characters (spaces, digits, underscores, punctuation) are ignored rather than rejected, and the test suite expects exit status `0` for every valid test case.

## Walkthrough of selected cases

| Test case | Input (`$0`) | Unique English letters | Expected output | Why it follows from the specification |
|---|---|---|---|---|
| `empty sentence` | `""` | `0` (`< 26`) | `"false"` | An empty line contains zero letters, so it does not use all 26 letters. |
| `perfect lower case` | `"abcdefghijklmnopqrstuvwxyz"` | `26` (`a`–`z` once each) | `"true"` | Contains every letter of the English alphabet at least once. |
| `only lower case` | `"the quick brown fox jumps over the lazy dog"` | `26` (`a`–`z` with spaces and repeats) | `"true"` | Spaces are ignored and repeated letters (e.g. `o`, `e`, `h`, `t`, `r`) do not disqualify a pangram. |

## Decision table

| Condition on `$0` | Required output | Exit status |
|---|---|---|
| Empty line (`""`) | `"false"` | `0` |
| Fewer than 26 distinct case-insensitive English letters (`a`–`z`), even if total or case-sensitive characters `>= 26` | `"false"` | `0` |
| All 26 English letters (`a`–`z`) present at least once (any order, any mix of upper/lower case, spaces/digits/underscores/punctuation allowed) | `"true"` | `0` |

## Unspecified behavior (outside the contract)

The exercise specification and `test-pangram.bats` only define single-line ASCII English inputs and do **not** require extra error exits, coercion, or ordering rules for:

- **Zero-byte EOF (`printf ''`) vs. empty line (`<<< ''`):** `<<< ''` supplies one empty record (`$0 == ""`), whereas a 0-byte stream has zero records so a bare `{ ... }` rule produces no output.
- **Multi-line input:** Each input line is a separate AWK record (`NR`), not combined into one sentence across lines.
- **Non-ASCII / accented letters:** Depending on locale, `[[:alpha:]]` in `gawk` can match non-ASCII letters (`é`, `ü`) that are outside the 26 English letters `a`–`z`.
- **Non-zero error exits:** No invalid-input error exit code is defined by this exercise.
