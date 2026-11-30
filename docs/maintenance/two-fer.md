# Maintaining `two-fer`: mutation note

`exercises/practice/two-fer/test-two-fer.bats` is maintained **by hand**: the
exercise has no `.meta/template.j2`. Its four tests are the cases learners see.

## Contract

Print `One for <name>, one for me.`. The name is the input line when one is
given, and `you` when no name is known. "No name" covers three inputs: no
input at all, a file with no records, and a record with no text.

## Documented mutant

The reference `.meta/example.awk` guards the assignment with the pattern `NF`:

```awk
NF    {name = $0}
```

Mutant: drop that **condition** so every record, including a blank one,
overwrites the default:

```awk
      {name = $0}
```

This changes behaviour, not just formatting. Whitespace-insensitive, the
source differs in the pattern token. The mutant file is
`work/R06-T043/mutant.awk` on the coursework branch.

| Input | Original reference | Mutant |
| --- | --- | --- |
| no input (`< /dev/null`) | `One for you, one for me.` | `One for you, one for me.` |
| 0-byte file | `One for you, one for me.` | `One for you, one for me.` |
| one blank line (`printf '\n'`) | `One for you, one for me.` | `One for , one for me.` **(wrong)** |
| `Alice` | `One for Alice, one for me.` | `One for Alice, one for me.` |
| `Mary Ann` | `One for Mary Ann, one for me.` | `One for Mary Ann, one for me.` |

## Rejecting test

The **existing** suite already rejects the mutant, so no new case is proposed:

- Test: `@test "empty file given"`, test **#2** in `test-two-fer.bats`
- Setup: `echo > empty.txt`, so the file contains exactly one newline
- Assertion: `assert_output "One for you, one for me."`; the mutant prints `One for , one for me.`

All other tests (`no file given`, `a name given`, `name with a space`) pass
against the mutant. Test #2 is the only one that tells the two apart.

The smallest rejecting input the contract allows is one blank line: a single
byte, `\n`. A truly empty (0-byte) file does **not** reject the mutant,
because AWK reads no records and the default survives. The test kills the
mutant only because `echo` writes a newline. Keep that `echo >` setup (or an
equivalent blank-line case) if the test file is ever rewritten. Replacing it
with `: > empty.txt` or `touch empty.txt` would let this mutant through.

This bats test has no canonical UUID. In `.meta/tests.toml` it corresponds
in spirit to canonical `1cf3e15a-a3d7-4a87-aeb3-ba1b43bc8dce` "no name given".

A learner hint explaining the mistaken assumption is in
`exercises/practice/two-fer/.docs/hints.md`.

## Reproducing

```sh
python3 work/R06-T043/check.py
```

It copies the exercise to a temporary directory, substitutes the reference
(or the mutant) only in the copy, and runs
`bin/validate_one_exercise exercises/practice/two-fer`.
