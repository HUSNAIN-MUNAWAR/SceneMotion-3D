from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vision_core.datasets.euroc import prepare_euroc_dataset  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset_path")
    parser.add_argument("--out", default="outputs/euroc_dataset")
    args = parser.parse_args()
    result = prepare_euroc_dataset(args.dataset_path, ROOT / args.out)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
