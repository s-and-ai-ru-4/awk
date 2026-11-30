# Hints

## AWK numeric coercion in the Luhn calculation

The reference implementation's `luhn_digit` function uses `digit * 2` when
doubling a digit. In AWK, multiplication puts the string value in a numeric
context, so a digit such as `"8"` becomes the number `8` before the operation.
The following small program demonstrates the doubling and the subtraction used
when the result exceeds 9:

```awk
BEGIN {
    digit = "8"
    doubled = digit * 2
    print doubled, doubled - (doubled > 9 ? 9 : 0)
    print "x" * 2
}
```

Its output is:

```text
16 7
0
```

That last result is the pitfall: AWK converts a nonnumeric string to zero in
arithmetic. Numeric coercion is useful for the digit arithmetic, but it does
not validate the input. Reject non-digits before summing; otherwise a
punctuation character could be treated like a zero. The reference checks the
entire compacted input against a digit-only pattern before calculating the
checksum.

See the GNU awk manual's section on
[conversion between strings and numbers](https://www.gnu.org/software/gawk/manual/html_node/Strings-And-Numbers.html).
