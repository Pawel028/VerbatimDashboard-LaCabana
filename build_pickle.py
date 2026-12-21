"""Build the dashboard's data file (a pickle) from the workbook, or check an existing one.

    python build_pickle.py                         newest workbook -> data/lacabana_data.pkl
    python build_pickle.py -w "path/to/v6.xlsx" -o out/lacabana_data_v6.pkl
    python build_pickle.py --verify out/lacabana_data_v6.pkl

Upload the .pkl on the dashboard's Data page (admins only). To use your own analysis
instead of the built-in one, see Notebooks/Build_and_Verify_Dashboard_Pickle.ipynb.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from lacabana import config, schema
from lacabana.data import build


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-w", "--workbook", help="workbook to read (default: the newest La Cabana Social Comments*.xlsx)")
    ap.add_argument("-o", "--out", default=str(config.ROOT / "data" / "lacabana_data.pkl"),
                    help="pickle to write (name must start with lacabana_data)")
    ap.add_argument("--verify", metavar="PKL", help="only check an existing pickle")
    args = ap.parse_args(argv)

    if args.verify:
        return 0 if schema.verify_pickle(args.verify).ok else 1

    wb = Path(args.workbook) if args.workbook else config.workbook_path()
    print(f"Reading {wb.name} ...")
    bundle = schema.to_bundle(build(wb), notes="built-in rule-based analysis (build_pickle.py)")
    out = Path(args.out)
    if not out.name.startswith("lacabana_data"):
        print("The file name must start with 'lacabana_data' so the dashboard finds it.", file=sys.stderr)
        return 2
    schema.save_pickle(bundle, out)
    print(f"Wrote {out} ({out.stat().st_size / 1e6:.1f} MB). Checking it the way the server will:")
    return 0 if schema.verify_pickle(out).ok else 1


if __name__ == "__main__":
    sys.exit(main())
