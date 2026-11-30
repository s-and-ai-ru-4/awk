# Hints

## Signed integers in number parsing

Wordy problems can include positive numbers, zero, and negative numbers (for
example, `What is 5?`, `What is 0?`, and `What is -123?`).

A common pitfall when validating numeric tokens is checking only for unsigned
digits such as `/^[[:digit:]]+$/` (or `/^[0-9]+$/`). That check accepts `5` and
`0`, so single-number tests for positive values and zero pass, while any
negative operand such as `-1` or `-123` fails to match as a number and is
mistakenly reported as a syntax error.

Make sure your number-recognition check permits an optional leading sign
(`[+-]?`) before one or more digits so negative numbers are accepted both as
the initial operand and after an operator.

### Diagnostic check

Compare how your script handles zero versus the smallest negative-number input:

```sh
echo "What is 0?"  | gawk -f wordy.awk   # expected stdout: 0  (exit 0)
echo "What is -1?" | gawk -f wordy.awk   # expected stdout: -1 (exit 0)
```
