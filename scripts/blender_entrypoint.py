"""Dependency-free entrypoint executed by Blender after the ``--`` boundary."""

import argparse
import json
import sys
from pathlib import Path

SCRIPT_ROOT = Path(__file__).resolve().parent
if str(SCRIPT_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPT_ROOT))

from blender_runtime.builder import build_scene  # noqa: E402
from blender_runtime.export import export_artifacts  # noqa: E402
from blender_runtime.validation import validate_scene  # noqa: E402


def _arguments_after_separator() -> list[str]:
    if "--" not in sys.argv:
        raise ValueError("Blender entrypoint requires arguments after '--'.")
    return sys.argv[sys.argv.index("--") + 1 :]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="blender_entrypoint.py")
    parser.add_argument("--build-spec", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser


def main() -> int:
    arguments = _parser().parse_args(_arguments_after_separator())
    build_spec_path = arguments.build_spec.resolve()
    output_path = arguments.output.resolve()
    if build_spec_path.parent != output_path:
        raise ValueError("Build spec must be located directly inside the output staging directory.")
    spec = json.loads(build_spec_path.read_text(encoding="utf-8"))
    build_scene(spec, build_spec_path)
    errors = validate_scene(spec, build_spec_path)
    if errors:
        print("Blender scene validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    export_artifacts(spec, build_spec_path, output_path)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        print(f"Blender vertical slice failed: {error}", file=sys.stderr)
        raise SystemExit(1) from error
