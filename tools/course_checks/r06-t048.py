import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = (
    REPO_ROOT / "exercises" / "practice" / "poker" / ".meta" / "config.json"
)
REQUIRED_ROLES = ("solution", "test", "example")


def validate_files(config, exercise_root):
    files = config.get("files")
    if not isinstance(files, dict):
        raise ValueError("config must contain a files object")

    root = Path(exercise_root).resolve()
    resolved = {}
    for role in REQUIRED_ROLES:
        if role not in files:
            raise ValueError(f"missing required file role: {role}")

    for role, paths in files.items():
        if not isinstance(paths, list):
            raise ValueError(f"{role} file paths must be an array")
        if role in REQUIRED_ROLES and not paths:
            raise ValueError(f"required file role has no paths: {role}")

        resolved[role] = []
        for value in paths:
            if not isinstance(value, str) or not value:
                raise ValueError(f"invalid {role} file path: {value!r}")
            relative = Path(value)
            if relative.is_absolute() or "\\" in value or ".." in relative.parts:
                raise ValueError(f"{role} path escapes exercise root: {value}")
            candidate = (root / relative).resolve()
            try:
                candidate.relative_to(root)
            except ValueError as exc:
                raise ValueError(
                    f"{role} path escapes exercise root: {value}"
                ) from exc
            if not candidate.is_file():
                raise ValueError(f"{role} file does not exist: {value}")
            resolved[role].append(candidate.relative_to(root).as_posix())
    return resolved


def validate_config(config_path):
    config_path = Path(config_path)
    config = json.loads(config_path.read_text(encoding="utf-8"))
    return validate_files(config, config_path.parent.parent)


def main():
    try:
        resolved = validate_config(CONFIG_PATH)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Invalid poker exercise metadata: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"exercise": "poker", "resolved_files": resolved}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
