# Food Chain reference mutation check

## Mutant

In a scratch copy of `exercises/practice/food-chain/.meta/example.awk`, the deliberate behavioral mutant disables the special relative-clause branch inside `verse()` when catching the spider:

- Original (`example.awk:32`): `if (critters[j] == "spider")`
- Mutant: `if (critters[j] == "never")`

This omits `" that wriggled and jiggled and tickled inside her"` from every `"She swallowed the <animal> to catch the spider..."` line. It is a behavioral contract mutation, not a formatting change. The canonical `.meta/example.awk` is never modified on disk.

## Smallest rejecting existing case

The existing **bird** case (test ID `3edf5f33-bef1-4e39-ae67-ca5eb79203fa`, Bats test #3, `-v start=3 -v end=3`) is the smallest input in `test-food-chain.bats` that rejects this mutant:

- `fly` (`751dce68-9412-496e-b6e8-855998c56166`, `-v start=1 -v end=1`) passes because it has no cumulative loop.
- `spider` (`6c56f861-0c5e-4907-9a9d-b2efae389379`, `-v start=2 -v end=2`) passes because its only chain line catches `fly`, not `spider`.
- `bird` (`3edf5f33-bef1-4e39-ae67-ca5eb79203fa`, `-v start=3 -v end=3`) fails on line 3:
  - Expected: `She swallowed the bird to catch the spider that wriggled and jiggled and tickled inside her.`
  - Actual (mutant): `She swallowed the bird to catch the spider.`

Additional existing test IDs in `exercises/practice/food-chain/.meta/tests.toml` rejected by the same mutant:

- `e866a758-e1ff-400e-9f35-f27f28cc288f` (`cat`, `-v start=4 -v end=4`)
- `3f02c30e-496b-4b2a-8491-bc7e2953cafb` (`dog`, `-v start=5 -v end=5`)
- `4b3fd221-01ea-46e0-825b-5734634fbc59` (`goat`, `-v start=6 -v end=6`)
- `1b707da9-7001-4fac-941f-22ad9c7a65d4` (`cow`, `-v start=7 -v end=7`)
- `22b863d5-17e4-4d1e-93e4-617329a5c050` (`multiple verses`, `-v start=1 -v end=3`)
- `e626b32b-745c-4101-bcbd-3b13456893db` (`full song`, `-v start=1 -v end=8`)

## Expected behavior

The canonical reference passes all 10 enabled Bats cases (`fly`, `spider`, `bird`, `cat`, `dog`, `goat`, `cow`, `horse`, `multiple verses`, `full song`), while the mutant passes `fly`, `spider`, and `horse` (3/10) and fails `bird` and the 6 larger cumulative cases (7/10 fail).

## Evidence files (in `work/R06-T033/`)

- `work/R06-T033/check.py`
- `work/R06-T033/results.json`
- `work/R06-T033/inputs-expected-actual.json`
- `work/R06-T033/tool-versions.json`
- `work/R06-T033/validator-reference.tap`
- `work/R06-T033/validator-mutant.tap`

## Reproduction

```sh
python3 work/R06-T033/check.py
```

The check resolves paths from `.meta/config.json`, copies the exercise into isolated temporary directories, verifies the baseline reference passes `10/10` cases, verifies the mutant fails on `bird` (`3edf5f33-bef1-4e39-ae67-ca5eb79203fa`), verifies zero-test detection, and confirms `food-chain.awk` stays untouched.
