# Hints

## General

- [`BEGIN` and `END` patterns][begin-end] run before the first record and after the last one, so `END` is a natural place to print the single sentence.
- If there is no input at all, the main rules never run. A default name should therefore be set before any input is read.

## "empty file given" fails with `One for , one for me.`

The test's "empty" file is not zero bytes.
It is made with `echo > empty.txt`, so it holds **one blank line**.
AWK reads that blank line as a record whose text is the empty string.

The contract is: _if you know the person's name_, use it; otherwise say `you`.
A blank line does not tell you a name. If your program copies every record into the name, the blank line replaces the default with `""`.

Try this small diagnostic:

```sh
printf '\n' | gawk -f two-fer.awk     # should print: One for you, one for me.
printf ''   | gawk -f two-fer.awk     # no records at all: same answer
```

If the first line prints `One for , one for me.`, decide what makes a record count as a name.
AWK can tell you whether the record has any [fields][fields] in it.

[begin-end]: https://www.gnu.org/software/gawk/manual/html_node/BEGIN_002fEND.html
[fields]: https://www.gnu.org/software/gawk/manual/html_node/Fields.html
