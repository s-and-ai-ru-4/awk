# Hints

## AWK input and output format

- Your script reads the word from standard input (`gawk -f scrabble-score.awk <<< 'word'`).
- Print the uppercased input followed by a comma and the integer total:
  `<UPPERCASE_WORD>,<SCORE>`, exiting with status `0`.
- Scoring is case-insensitive: lowercase and uppercase letters map to the same
  tile value, and the echoed word in the output is always uppercase.
- Because the bonus test includes a space representing a blank tile
  (`'abcdefghijklmnop rstuvwxyz'` -> `'ABCDEFGHIJKLMNOP RSTUVWXYZ,77'`),
  default whitespace field splitting (`FS = " "`) splits `$1` at the space.
  Use `$0` or set a non-space `FS` (such as `FS = OFS = ","`) so spaces stay
  inside the word and add `0` points.

## Walkthrough of selected cases

| Input condition | Test case (`tests.toml` UUID) | Stdin | Required output | Exit | Why it follows from the spec |
| --- | --- | --- | --- | --- | --- |
| Single lowercase letter | `lowercase letter` (`f46cda29-1ca5-4ef2-bd45-388a767e3db2`) | `'a'` | `'A,1'` | `0` | Uppercased `'a'` is `'A'`; `A` is in the 1-point group (`A, E, I, O, U, L, N, R, S, T`). |
| Single uppercase letter | `uppercase letter` (`f7794b49-f13e-45d1-a933-4e48459b2201`) | `'A'` | `'A,1'` | `0` | Uppercase `'A'` stays `'A'` and maps to the same 1-point value. |
| Single valuable letter | `valuable letter` (`eaba9c76-f9fa-49c9-a1b0-d1ba3a5b31fa`) | `'f'` | `'F,4'` | `0` | Uppercased `'f'` is `'F'`; `F` is in the 4-point group (`F, H, V, W, Y`). |
| Empty line input | `empty input` (`4efe3169-b3b6-4334-8bae-ff4ef24a7e4f`) | `''` (empty record) | `',0'` | `0` | Zero letters sum to `0`; uppercased empty string before `,` yields `',0'`. |
| Blank tile (space) | `bonus: blank tile counts as zero` (template-only) | `'abcdefghijklmnop rstuvwxyz'` | `'ABCDEFGHIJKLMNOP RSTUVWXYZ,77'` | `0` | Space is preserved in the uppercased output and contributes `0` points. |

## Unspecified behavior (outside the contract)

Neither `instructions.md` nor `test-scrabble-score.bats` defines behavior for:

- **Non-letter characters other than space** (digits, punctuation, or non-ASCII
  characters): no error message or non-zero exit is specified.
- **Commas in the input:** only comma-free strings are tested.
- **Zero-byte stdin vs. multi-line streams:** each test passes a single line
  via `<<< '...'` (`empty input` sends one empty record, yielding `',0'`);
  multi-line and zero-byte inputs are outside the test suite.
- **Error exits:** all 12 test cases expect exit status `0`.
