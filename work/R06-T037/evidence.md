# R06-T037 Evidence: `exercises/practice/killer-sudoku-helper`

- **Student:** Yash Jit (`2601010399`)
- **Task:** R06-T037 (Task 4 of 5)
- **Exercise:** `exercises/practice/killer-sudoku-helper`
- **Resolved paths from `.meta/config.json`:** solution=`killer-sudoku-helper.awk`, test=`test-killer-sudoku-helper.bats`, example=`.meta/example.awk`
- **Validator command:** `bin/validate_one_exercise exercises/practice/killer-sudoku-helper` (in temporary copy)
- **Validator return code:** `0`
- **Executed cases:** `13` / `13` (`13` passed, `0` failed)
- **Named cases (`1`, `2`, `3`) verified:** `{'1': True, '2': True, '3': True}`
- **Learner stub unsolved & unchanged:** `unsolved=True`, `unchanged=True` (SHA-256: `f24fb8f97ca628345685ef6e78f349d5cfe86bee162f48c84ce2842abed28552`)

## 1. Construct Presence Verification in `.meta/example.awk`

- **Chosen construct:** Record/field splitting and dynamic field-stack reconstruction (`NF = 0`, `NF++`, `$NF = ...`, `print`, `NF--`)
- **All required patterns verified in `example.awk`:** `True`

| Check Key | Present in `.meta/example.awk` |
|-----------|--------------------------------|
| `record_reset_NF_eq_0_before_recursion` | `True` |
| `NF_increment_in_generate_recursive` | `True` |
| `dollar_NF_assign_remainingSum_in_generate_recursive` | `True` |
| `dollar_NF_assign_digit_in_generate_recursive` | `True` |
| `bare_print_in_generate_recursive` | `True` |
| `NF_decrement_in_generate_recursive` | `True` |
| `membership_in_ExcludedDigits_in_generate_recursive` | `True` |
| `for_in_traversal_present_anywhere` | `False` |
| `local_params_declared_in_generate_recursive` | `True` |

## 2. Micro-Example Verification Results

| ID | Title | Stdin | Expected Output | `gawk` Actual Output | `awk` Actual Output | Match |
|----|-------|-------|-----------------|----------------------|---------------------|-------|
| `micro_example_1` | Micro-example 1: Using `NF` and `$NF` as a backtracking digit stack (`NF = 0`, `NF++`, `$NF = ...`, `NF--`) | `7 3` | `depth=3: [1 2 4] \n backtrack depth=2: [1 3]` | `depth=3: [1 2 4] \n backtrack depth=2: [1 3]` | `depth=3: [1 2 4] \n backtrack depth=2: [1 3]` | PASS |
| `micro_example_2` | Micro-example 2 (Pitfall): Omitting `NF = 0` before `NF++` / `$NF` leaves input fields in `$0` | `7 3` | `depth=5: [7 3 1 2 4]` | `depth=5: [7 3 1 2 4]` | `depth=5: [7 3 1 2 4]` | PASS |

## 3. Canonical Test Cases (Inputs, Expected vs. Actual)

| # | Test Case | Input Record | Return Code | Expected Output | Actual Output | Result |
|---|-----------|--------------|-------------|-----------------|---------------|--------|
| 1 | `1` | `1 1` | `0` | `1` | `1` | PASS |
| 2 | `2` | `2 1` | `0` | `2` | `2` | PASS |
| 3 | `3` | `3 1` | `0` | `3` | `3` | PASS |
| 4 | `4` | `4 1` | `0` | `4` | `4` | PASS |
| 5 | `5` | `5 1` | `0` | `5` | `5` | PASS |
| 6 | `6` | `6 1` | `0` | `6` | `6` | PASS |
| 7 | `7` | `7 1` | `0` | `7` | `7` | PASS |
| 8 | `8` | `8 1` | `0` | `8` | `8` | PASS |
| 9 | `9` | `9 1` | `0` | `9` | `9` | PASS |
| 10 | `Cage with sum 45 contains all digits 1:9` | `45 9` | `0` | `1 2 3 4 5 6 7 8 9` | `1 2 3 4 5 6 7 8 9` | PASS |
| 11 | `Cage with only 1 possible combination` | `7 3` | `0` | `1 2 4` | `1 2 4` | PASS |
| 12 | `Cage with several combinations` | `10 2` | `0` | `1 9 / 2 8 / 3 7 / 4 6` | `1 9 / 2 8 / 3 7 / 4 6` | PASS |
| 13 | `Cage with several combinations that is restricted` | `10 2 1 4` | `0` | `2 8 / 3 7` | `2 8 / 3 7` | PASS |

## 4. Environment & Tool Versions

- **OS:** `Darwin 27.0.0 (arm64) - macOS-27.0.1-arm64-arm-64bit-Mach-O`
- **Python 3:** `Python 3.14.7`
- **GNU Awk (`gawk`):** `GNU Awk 5.4.2, API 4.1, PMA Avon 8-g1, (GNU MPFR 4.2.2, GNU MP 6.3.0)`
- **System `awk`:** `awk version 20200816`
- **Bats:** `Bats 1.14.0`
- **Bash:** `GNU bash, version 5.3.20(1)-release (aarch64-apple-darwin27.0.0)`
- **jq:** `jq-1.8.2`
- **Git:** `git version 2.55.0`
