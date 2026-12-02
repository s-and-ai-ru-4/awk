# Isolated Runner: `exercises/practice/isogram`

## Overview

`tools/course_checks/r06-t059.py` validates `exercises/practice/isogram` against `.meta/example.awk` inside an isolated temporary copy while keeping the repository's unsolved learner stub (`isogram.awk`) and test suite (`test-isogram.bats`) untouched.

## Command

```bash
python3 tools/course_checks/r06-t059.py
```

Optional flags for verification and fault injection:

- `--reference <path>`: substitute an alternate AWK file inside the temporary copy.
- `--empty-tests`: clear `@test` blocks inside the temporary copy to verify zero-test detection.

## Exit statuses

| Exit code | Meaning |
|---|---|
| `0` | All enabled Bats cases executed (`> 0`) and passed; learner file hashes identical |
| `1` | Child validator returned non-zero or one or more test assertions failed |
| `2` | Missing `.meta/config.json` |
| `3` | Zero-test run detected (`0` executed cases) |
| `4` | Source/learner file hashes changed |
| `130` / `143` | Interrupted via `SIGINT` / `SIGTERM`; temporary directory cleaned up |

## Tool requirements

- GNU `awk` (`gawk`)
- `bats` (`bats-core`)
- GNU `bash` (4.0+ for `readarray` in `bin/validate_one_exercise`)
- `jq`
- Python 3
