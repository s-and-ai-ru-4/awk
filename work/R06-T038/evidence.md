# R06-T038 Evidence: `exercises/practice/rotational-cipher`

- **Student:** Yash Jit (`2601010399`)
- **Task:** R06-T038 (Task 5 of 5)
- **Exercise:** `exercises/practice/rotational-cipher`
- **Metadata config:** `exercises/practice/rotational-cipher/.meta/config.json` (`valid=True`)
- **Resolved paths from `.meta/config.json`:** solution=`rotational-cipher.awk`, test=`test-rotational-cipher.bats`, example=`.meta/example.awk`, editor=`[]`
- **Validator command:** `bin/validate_one_exercise exercises/practice/rotational-cipher` (in temporary copy)
- **Validator return code:** `0`
- **Executed cases:** `10` / `10` (`10` passed, `0` failed)
- **Learner stub unsolved & unchanged:** `unsolved=True`, `unchanged=True` (SHA-256: `ee7cb044f34a3e12b954fe0bbc8ec76cfba058754ef137e3ab0ce04b2329a58d`)

## 1. Deliberately Invalid Metadata Fixtures (Temporary Copies Only)

| Fixture Name | Mutation Description | Checker `valid` | Expected Reason Prefix | Actual Failure Reason | Failed as Intended |
|--------------|----------------------|-----------------|------------------------|-----------------------|--------------------|
| `missing_reference` | config.json points files.example[0] to non-existent '.meta/missing-example.awk' | `False` | `missing_reference (example):` | `missing_reference (example): declared file '.meta/missing-example.awk' does not exist at '/private/var/folders/cg/2qwfh13s50s4vf4bw5jq6_bh0000gn/T/R06-T038-fixture-missing_reference-wp54ta_r/rotational-cipher/.meta/missing-example.awk'` | PASS |
| `missing_test` | config.json points files.test[0] to non-existent 'missing-test-rotational-cipher.bats' | `False` | `missing_test (test):` | `missing_test (test): declared file 'missing-test-rotational-cipher.bats' does not exist at '/private/var/folders/cg/2qwfh13s50s4vf4bw5jq6_bh0000gn/T/R06-T038-fixture-missing_test-0lvzop7i/rotational-cipher/missing-test-rotational-cipher.bats'` | PASS |
| `outside_exercise_path` | config.json points files.example[0] to '../../../bin/validate_one_exercise' (parent traversal) | `False` | `outside_exercise_path (example):` | `outside_exercise_path (example): declared path '../../../bin/validate_one_exercise' uses parent traversal or absolute path escaping the exercise directory` | PASS |

## 2. Canonical Test Cases (Inputs, Expected vs. Actual)

| # | Test Case | Distance (`-v distance=`) | Input Text | Return Code | Expected Output | Actual Output | Result |
|---|-----------|---------------------------|------------|-------------|-----------------|---------------|--------|
| 1 | `rotate a by 0, same output as input` | `0` | `a` | `0` | `a` | `a` | PASS |
| 2 | `rotate a by 1` | `1` | `a` | `0` | `b` | `b` | PASS |
| 3 | `rotate a by 26, same output as input` | `26` | `a` | `0` | `a` | `a` | PASS |
| 4 | `rotate m by 13` | `13` | `m` | `0` | `z` | `z` | PASS |
| 5 | `rotate n by 13 with wrap around alphabet` | `13` | `n` | `0` | `a` | `a` | PASS |
| 6 | `rotate capital letters` | `5` | `OMG` | `0` | `TRL` | `TRL` | PASS |
| 7 | `rotate spaces` | `5` | `O M G` | `0` | `T R L` | `T R L` | PASS |
| 8 | `rotate numbers` | `4` | `Testing 1 2 3 testing` | `0` | `Xiwxmrk 1 2 3 xiwxmrk` | `Xiwxmrk 1 2 3 xiwxmrk` | PASS |
| 9 | `rotate punctuation` | `21` | `Let's eat, Grandma!` | `0` | `Gzo'n zvo, Bmviyhv!` | `Gzo'n zvo, Bmviyhv!` | PASS |
| 10 | `rotate all letters` | `13` | `The quick brown fox jumps over the lazy dog.` | `0` | `Gur dhvpx oebja sbk whzcf bire gur ynml qbt.` | `Gur dhvpx oebja sbk whzcf bire gur ynml qbt.` | PASS |

## 3. Environment & Tool Versions

- **OS:** `Darwin 27.0.0 (arm64) - macOS-27.0.1-arm64-arm-64bit-Mach-O`
- **Python 3:** `Python 3.14.7`
- **GNU Awk (`gawk`):** `GNU Awk 5.4.2, API 4.1, PMA Avon 8-g1, (GNU MPFR 4.2.2, GNU MP 6.3.0)`
- **System `awk`:** `awk version 20200816`
- **Bats:** `Bats 1.14.0`
- **Bash:** `GNU bash, version 5.3.20(1)-release (aarch64-apple-darwin27.0.0)`
- **jq:** `jq-1.8.2`
- **Git:** `git version 2.55.0`
