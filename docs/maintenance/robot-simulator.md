# Isolated Runner: `exercises/practice/robot-simulator`

## Overview

`tools/course_checks/r06-t029.py` validates `exercises/practice/robot-simulator` against the reference declared in `.meta/config.json` (`.meta/example.awk`) inside an isolated temporary copy, reporting the real executed Bats case count and propagating failures while keeping the repository's unsolved learner stub (`robot-simulator.awk`) and test suite (`test-robot-simulator.bats`) untouched.

## Command

```bash
python3 tools/course_checks/r06-t029.py
```

Optional flags for verification and fault injection:

- `--reference <path>`: substitute an alternate AWK implementation only inside the temporary copy.
- `--empty-tests`: replace `@test` blocks inside the temporary copy only to verify zero-test detection.
- `--temp-dir-report <path>`: write the temporary directory path so callers can confirm cleanup.

## Exit statuses

| Exit code | Meaning |
| --- | --- |
| `0` | All enabled Bats cases executed (`> 0`) and passed; learner file hashes identical |
| `1` | Child validator returned non-zero or one or more test assertions failed |
| `2` | Missing or invalid `.meta/config.json` |
| `3` | Zero-test run detected (`0` executed cases) |
| `4` | Source or learner file hashes changed |
| `130` / `143` | Interrupted via `SIGINT` / `SIGTERM`; temporary directory cleaned up |

## Tool requirements

- GNU `awk` (`gawk`)
- `bats` (`bats-core`)
- GNU `bash` (4.0+ for `readarray` in `bin/validate_one_exercise`)
- `jq`
- Python 3
