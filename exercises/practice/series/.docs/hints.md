# Hints

## How the input and output look in AWK

- The series arrives as **one line on standard input**: a string of digits.
- The slice length arrives as the variable `len`, set on the command line with `gawk -v len=2 -f series.awk`.
- Print **all slices on one line**, separated by single spaces, in the order they start in the series.
- Treat the series as **text, not a number**: the slice `04243` must keep its leading zero.
- On invalid input, print an error message to standard error and exit with a non-zero status.
  The tests check that the message *contains* the expected text (`assert_output --partial`).

## Walking through the first cases

A series of length `L` has `L - len + 1` slices of length `len`.
The slice starting at position `i` covers positions `i` to `i + len - 1`.

| Test | `len` | stdin | stdout | exit status |
| --- | --- | --- | --- | --- |
| slices of one from one | `1` | `1` | `1` | 0 |
| slices of one from two | `1` | `12` | `1 2` | 0 |
| slices of two | `2` | `35` | `35` | 0 |

- **slices of one from one**: `L = 1`, `len = 1`, so there is `1 - 1 + 1 = 1` slice. It is the whole series.
  The output is a single slice with no separator.
- **slices of one from two**: `L = 2`, `len = 1`, so there are `2` slices, `1` then `2`.
  They go on the same line, joined by one space, in input order. `2 1` would be wrong.
- **slices of two**: `L = 2`, `len = 2`, so there is exactly `1` slice. `len` equal to `L` is valid: the answer is the whole series, not an error.
  An error starts only when `len` is *greater* than `L`.

## Decision table

| Condition (checked on the input) | Required result |
| --- | --- |
| series is empty | fail, message contains `series cannot be empty` |
| `len` is `0` | fail, message contains `slice length cannot be zero` |
| `len` is negative | fail, message contains `slice length cannot be negative` |
| `len` is greater than the series length | fail, message contains `slice length cannot be greater than series length` |
| `1 <= len <= series length` | succeed; print the `L - len + 1` slices in order, space-separated; repeated slices are all printed |

## What the exercise leaves unspecified

The tests never combine two invalid conditions, for example an empty series with `len=0`.
So the order in which you check the error conditions is **not specified**. Any order passes, as long as each single failure produces its own message.

These inputs are also outside the contract, and no behaviour is required for them:

- a series containing non-digit characters;
- more than one line of input;
- running without `-v len=...`.

Don't add extra error rules for them just to pass the tests.

## AWK tips

- [`length()`][length] gives the number of characters in the series, and [`substr(s, start, n)`][substr] extracts one slice. AWK strings start at position 1.
- Build the output line in a variable, or use `printf` without a newline, so that all slices end up on one line.
- `print "message" > "/dev/stderr"` writes to standard error, and `exit 1` sets the status.

[length]: https://www.gnu.org/software/gawk/manual/html_node/String-Functions.html#index-length_0028_0029-function
[substr]: https://www.gnu.org/software/gawk/manual/html_node/String-Functions.html#index-substr_0028_0029-function
