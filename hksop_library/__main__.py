"""Search a public directory, replay a teaching model, or check a local module."""

import argparse
from pathlib import Path

from hksop_language import core

from hksop_library import directory, module, mounts, objectives, review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("summary")
    actions.add_parser("mount-blocks", help="Registered original control interfaces and travel")
    p = actions.add_parser("search")
    p.add_argument("term", nargs="?", default="")
    p.add_argument("--table", choices=(*directory.TABLES, "objectives"))
    p.add_argument("--field", help="Ideal models declaring a field, for example tg")
    for name in ("show", "trace", "solve", "request", "route"):
        p = actions.add_parser(name)
        p.add_argument("id")
        if name == "request":
            p.add_argument("--for-action", choices=["trace", "solve"], default="trace")
        if name == "route":
            p.add_argument("incident", help="Signed cardinal direction, e.g. +X or +Y")
    p = actions.add_parser("read")
    p.add_argument("folder")
    p.add_argument("--id", help="Read this ID from a separately supplied R1 objective pack")
    args = parser.parse_args()
    try:
        if args.action == "mount-blocks":
            report = mounts.catalog()
        elif args.action == "summary":
            report = directory.summary()
        elif args.action == "show":
            report = directory.lookup(args.id)
        elif args.action == "search":
            report = directory.search(args.term, table=args.table, field=args.field)
        elif args.action == "request":
            report = directory.request(args.id, args.for_action)
        elif args.action == "read":
            if args.id is not None:
                report = objectives.read(args.folder, args.id)
            elif (Path(args.folder) / review.REPORT).exists():
                report = review.read(args.folder)
            else:
                report = module.read(args.folder)
        elif args.action == "route":
            report = directory.route(args.id, args.incident)
        else:
            report = directory.demonstrate(args.id, args.action)
    except core.Unknown as exc:
        report = {"state": "unknown", "reason": str(exc)}
    except (
        KeyError,
        TypeError,
        AttributeError,
        IndexError,
        OSError,
        ArithmeticError,
        ValueError,
    ) as exc:
        parser.error(str(exc))
    print(core.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
