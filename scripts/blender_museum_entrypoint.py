"""Blender entrypoint for the complete two-room museum."""

import argparse
import json
import sys
from pathlib import Path

SCRIPT_ROOT = Path(__file__).resolve().parent
if str(SCRIPT_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPT_ROOT))

from blender_runtime.museum_builder import build_complete_scene  # noqa: E402
from blender_runtime.museum_export import export_complete_artifacts  # noqa: E402
from blender_runtime.museum_validation import validate_complete_scene  # noqa: E402


def _arguments_after_separator():
    if "--" not in sys.argv:
        raise ValueError("Complete museum entrypoint requires arguments after '--'.")
    return sys.argv[sys.argv.index("--") + 1 :]


def _parser():
    parser = argparse.ArgumentParser(prog="blender_museum_entrypoint.py")
    parser.add_argument("--build-spec", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser


def main():
    arguments = _parser().parse_args(_arguments_after_separator())
    spec_path = arguments.build_spec.resolve()
    output = arguments.output.resolve()
    if spec_path.parent != output:
        raise ValueError("Complete build spec must be directly inside staging.")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    build_complete_scene(spec, spec_path)
    errors = validate_complete_scene(spec, spec_path)
    if errors:
        print("Complete Blender scene validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    export_complete_artifacts(spec, spec_path, output)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        print(f"Complete Blender museum failed: {error}", file=sys.stderr)
        raise SystemExit(1) from error
