"""Private entry point for a single deterministic calculation, with -I -S -B."""

import json
import sys
from pathlib import Path


def main() -> int:
    if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
        return 2
    # Only the installed package directory is added. Input contains no paths.
    sys.path.append(str(Path(__file__).resolve().parents[1]))
    from ykn_workspace import evaluate

    data = sys.stdin.buffer.read(65537)
    if len(data) > 65536:
        return 2
    result = json.dumps(evaluate([json.loads(data)])[0], sort_keys=True).encode()
    if len(result) > 65536:
        return 4
    sys.stdout.buffer.write(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
