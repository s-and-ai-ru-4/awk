# Wordy Maintenance Notes

This page records a deliberate mutation of `looks_like_a_number` in
`exercises/practice/wordy/.meta/example.awk` and the existing test case that
rejects it.

## Deliberate Mutant of `looks_like_a_number`

- **Original** (`exercises/practice/wordy/.meta/example.awk`, lines 66-68):

  ```awk
  function looks_like_a_number(num) {
      return num ~ /^[+-]?[[:digit:]]+$/
  }
  ```

- **Mutant** (applied only in an isolated temporary copy):

  ```awk
  function looks_like_a_number(num) {
      return num ~ /^[[:digit:]]+$/
  }
  ```

- **What changed:** Removes the optional leading sign `[+-]?` from the numeric
  token pattern in `looks_like_a_number`. This changes the acceptance condition
  for signed integers (not whitespace or formatting).
- **Contract exposed:** Wordy operands can be negative integers (as well as
  positive integers and zero). Treating only unsigned digits as numbers causes
  any negative operand to fail `if (!looks_like_a_number($i)) syntax_error()`.

## Rejecting Test Case

- **Existing test ID / name:** Test #3 `@test "just a negative number"` in
  `exercises/practice/wordy/test-wordy.bats` (lines 20-25), corresponding to
  `.meta/tests.toml` UUID `607c08ee-2241-4288-916d-dae5455c87e6`
  (`description = "just a negative number"`).
- **No new Bats case required:** Existing test #3 already rejects the mutant,
  so `exercises/practice/wordy/test-wordy.bats` is unchanged.
- **Suite summary against mutant:** `20/29` pass (`ok 1 just a number` and
  `ok 2 just a zero` still pass); `9/29` fail with `status: 1` and
  `output: syntax error` (test #3 `just a negative number`, plus tests #8, #10,
  #11, #12, #14, #17, #18, and #19, all of which contain negative operands).

## Input / Expected / Actual Comparison

| Input | Case / Note | Expected (`wordy` contract & original) | Mutant (`looks_like_a_number` without `[+-]?`) | Verdict |
| --- | --- | --- | --- | --- |
| `What is 5?` | Test #1 `just a number` (`88bf4b28-0de3-4883-93c7-db1b14aa806e`) | stdout `5`, exit `0` | stdout `5`, exit `0` | Passes both |
| `What is 0?` | Test #2 `just a zero` (`18983214-1dfc-4ebd-ac77-c110dde699ce`) | stdout `0`, exit `0` | stdout `0`, exit `0` | Passes both |
| `What is -123?` | Test #3 `just a negative number` (`607c08ee-2241-4288-916d-dae5455c87e6`) | stdout `-123`, exit `0` | stderr `syntax error`, exit `1` | **Rejected by test #3** |
| `What is -1?` | Smallest negative input allowed by specification | stdout `-1`, exit `0` | stderr `syntax error`, exit `1` | **Smallest rejecting input** |

## Reproduction

```sh
bin/validate_one_exercise exercises/practice/wordy
```
