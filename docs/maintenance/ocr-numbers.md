# OCR Numbers reference mutation check

## Mutant

The scratch mutation changes the reference mapping for the glyph ` _ | ||_| ` (the digit zero) from `0` to `9`. This is a behavioral mutation, not a formatting change. The canonical `.meta/example.awk` is not modified by the check.

## Smallest rejecting existing case

The existing **Recognizes 0** case (test ID `5ee54e1a-b554-4bf3-a056-9a7976c3f7e8`, Bats test #1) is the smallest input: one three-column glyph represented by four rows (`" _ \n| |\n|_|\n   "`). The expected output is `0`; the mutant produces `9`, so the assertion rejects it.

Additional existing test IDs affected by the same zero-glyph mutant:

- `4a841794-73c9-4da9-a779-1f9837faff66` (`Recognizes 110101100`: expected `110101100`, actual `119191199`)
- `70c338f9-85b1-4296-a3a8-122901cdfde8` (`Garbled numbers in a string are replaced with ?`: expected `11?10?1?0`, actual `11?19?1?9`)
- `f60cb04a-42be-494e-a535-3451c8e097a4` (`Recognizes string of decimal numbers`: expected `1234567890`, actual `1234567899`)

## Expected behavior

A correctly recognized zero must be emitted as `0`. Unrecognized but correctly sized glyphs (`3cce2dbd-01d9-4f94-8fae-419a822e89bb`) must remain `?`, and `1` (`027ada25-17fd-4d78-aee6-35a19623639d`) must remain `1`. The check copies the repository (including exercise dotfiles) into a temporary directory, validates the untouched reference, mutates only the temporary reference, then confirms the validator fails on `Recognizes 0`.

## Evidence files (in `work/R06-T023/`)

- `work/R06-T023/check.py`
- `work/R06-T023/results.json`
- `work/R06-T023/inputs-expected-actual.json`
- `work/R06-T023/tool-versions.json`
- `work/R06-T023/validator-reference.tap`
- `work/R06-T023/validator-mutant.tap`

## Reproduction

Run:

```sh
python3 work/R06-T023/check.py
```

The script reports the baseline and mutant validator output and exits unsuccessfully if the baseline fails, the mutant survives, or no Bats tests are discovered. Test execution depends on the repository's `jq`, `bats-core`, and `gawk` prerequisites.
