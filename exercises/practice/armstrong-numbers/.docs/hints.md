# Hints

## Language-specific notes: Numeric coercion and arbitrary precision

In `is_armstrong` (see `.meta/example.awk`), `split(num, digits, "")` breaks the `-v num=...` input into single-character string elements `digits[1]`, `digits[2]`, ..., `digits[len]` (while `for (i = 1; i <= len; i++)` traverses those numeric array keys in order rather than relying on `for (i in digits)`).

Two numeric-coercion rules matter directly for this exercise:

1. **String-to-number coercion in `digits[i] ^ len` and `sum == num`:** Each element returned by `split` is a string, but the exponentiation (`^`), addition (`+=`), and numeric comparison (`sum == num` where `num` arrives as a command-line *strnum*) coerce the digit strings to numbers automatically.
2. **Double-precision rounding vs. `gawk -M`:** Standard `gawk` represents numbers as IEEE-754 64-bit floats (~15–17 significant decimal digits). The final two tests in `test-armstrong-numbers.bats` pass 33-digit and 39-digit integers with `gawk -M` (MPFR arbitrary-precision mode) so `digits[i] ^ len` and `sum == num` do not silently round distinct large integers to the same value.

### Standalone micro-example (numeric coercion after `split`)

```awk
BEGIN {
    len = split(num, digits, "")
    print len, digits[1] + 0, digits[2] ^ len, (digits[1] == 3 ? "numeric-eq" : "not-eq")
}
```

Running `gawk -v num=35 -f micro-coercion.awk` outputs:

```text
2 3 25 numeric-eq
```

### Contrasting pitfall (precision loss without `-M`)

```awk
BEGIN {
    a = 10 ^ 20
    b = a + 1
    print (a == b) ? "equal" : "different"
}
```

- Without `-M` (`gawk -f micro-pitfall.awk`): prints `equal`, because `10^20 + 1` cannot be represented distinctly in 53 bits of significand and rounds back to `10^20`.
- With `-M` (`gawk -M -f micro-pitfall.awk`): prints `different`, because arbitrary-precision arithmetic keeps all digits exact—the same reason `sum == num` requires `-M` for 33- and 39-digit Armstrong numbers.

Note also: `-v num=...` must appear *before* the AWK source/script argument so `num` is initialized before `BEGIN` runs.

## Reference

- [GNU AWK User's Guide: Conversion of Strings and Numbers](https://www.gnu.org/software/gawk/manual/html_node/Strings-And-Numbers.html)
- [GNU AWK User's Guide: Arithmetic and Arbitrary-Precision Arithmetic (`-M`)](https://www.gnu.org/software/gawk/manual/html_node/Arbitrary-Precision-Arithmetic.html)
