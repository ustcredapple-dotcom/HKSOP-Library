"""Search a public directory, replay a teaching model, or check a local module."""

import argparse
from fractions import Fraction
from pathlib import Path

from hksop_language import core

from hksop_library import directory, engineering, module, mounts, objectives, review


def _measurement(value):
    try:
        return Fraction(value)
    except (ZeroDivisionError, ValueError) as err:
        raise argparse.ArgumentTypeError("Expected a finite measurement") from err


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("summary")
    actions.add_parser("mount-blocks", help="Registered original control interfaces and travel")
    p = actions.add_parser("mirror", help="Match complete mirror assemblies, UMA and LBTEK first")
    p.add_argument("--actuation", choices=("manual", "motorized", "fixed"))
    p.add_argument("--motor-position", choices=("front", "rear"))
    p.add_argument("--role", choices=("mirror", "dichroic"), default="mirror")
    for key in ("brand", "model", "board"):
        p.add_argument("--" + key)
    for key in ("diameter-mm", "height-mm", "thickness-mm", "surface-deg", "normal-deg"):
        p.add_argument("--" + key, type=_measurement)
    p = actions.add_parser("search")
    p.add_argument("--include-legacy", action="store_true", help="Include superseded mirror seats")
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
    p = actions.add_parser("engineering", help="Collect mechanical records and verified files")
    p.add_argument("ids", nargs="*")
    p.add_argument("--root", type=Path, default=engineering.DEFAULT,
                   help="Path to the engineering directory in a Library checkout")
    p.add_argument("--bundle", type=Path, help="Layer layout or propose bundle")
    p.add_argument("--buses", type=int, help="Number of independent servo buses")
    p.add_argument("--export", type=Path, help="New folder for engineering review")
    args = parser.parse_args()
    try:
        if args.action == "engineering":
            report = engineering.select(args.root, args.ids, bundle=args.bundle,
                                        buses=args.buses, export=args.export)
        elif args.action == "mount-blocks":
            report = mounts.catalog()
        elif args.action == "mirror":
            rows = directory.mirror_mounts(**{k: v for k, v in vars(args).items() if k != "action"})
            report = dict(
                selected=rows[0]["id"] if rows else None,
                candidates=rows,
                scope="nominal_assembly_review",
                manufacturing_released=False,
            )
        elif args.action == "summary":
            report = directory.summary()
        elif args.action == "show":
            report = directory.lookup(args.id)
        elif args.action == "search":
            report = directory.search(
                args.term, table=args.table, field=args.field, include_legacy=args.include_legacy
            )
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
