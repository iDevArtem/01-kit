import argparse
import json
import sys
from pathlib import Path

from product.api import build_api
from zeroone_delivery.identity.credentials import MAX_PASSWORD, MIN_PASSWORD, RESERVED, USERNAME_PATTERN


def export_schema() -> bytes:
    schema = build_api().openapi()
    return (json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def main() -> int:
    parser = argparse.ArgumentParser(description="Офлайн-экспорт OpenAPI")
    parser.add_argument(
        "--output", type=Path, default=Path(__file__).resolve().parents[3] / "contracts/openapi.json"
    )
    parser.add_argument("--check", action="store_true", help="Сравнить без записи")
    args = parser.parse_args()
    path: Path = args.output
    schema = export_schema()
    outputs = {path: schema}
    web = parser.get_default("output").parents[1] / "apps/web"
    if path == parser.get_default("output") and (web / "package.json").is_file():
        rules = {
            "username": USERNAME_PATTERN,
            "reserved": RESERVED,
            "minPassword": MIN_PASSWORD,
            "maxPassword": MAX_PASSWORD,
        }
        outputs[web / "lib/credentials.json"] = (json.dumps(rules, indent=2) + "\n").encode()
    for target, data in outputs.items():
        if args.check:
            if not target.is_file() or target.read_bytes() != data:
                print(f"Снимок API отсутствует или устарел {target}", file=sys.stderr)
                return 1
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
