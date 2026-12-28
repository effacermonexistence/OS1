"""Optional reproducible build from the public ABCD v1.1 train split only.

Run from this checkout: python build_retail.py /path/to/abcd_v1.1.json.gz
This optional script rebuilds the local prefix estimator, not the routing policy.
"""

import gzip
import hashlib
import json
from pathlib import Path
import random
import sys

from os1_runtime.prefix import PrefixNB


def main(path):
    data = Path(path).read_bytes()
    if (
        hashlib.sha256(data).hexdigest()
        != "2bdf53ac359543dcdc38d55bc6513e78df120363f8f44870716e909f4606de15"
    ):
        raise ValueError("expected the pinned ABCD v1.1 archive")
    examples = []
    for conversation in json.loads(gzip.decompress(data))["train"]:
        if conversation["scenario"]["flow"].endswith("_query"):
            continue
        turns = [text for speaker, text in conversation["original"] if speaker == "customer"]
        label = conversation["delexed"][0]["targets"][0]
        examples.append((label, turns))
    # Deterministic train-only partition for this public estimator.
    band = [i for i, (_, turns) in enumerate(examples) if 9 <= len(turns) <= 12]
    reserved = set(random.Random(20260816).sample(band, 800))
    model = PrefixNB.fit(ex for i, ex in enumerate(examples) if i not in reserved)
    if len(examples) - len(reserved) != 5522 or len(model.labels) != 47:
        raise ValueError("unexpected train inventory")
    payload = json.dumps(
        dict(priors=model.priors, counts=model.counts), sort_keys=True, separators=(",", ":")
    ).encode()
    target = Path(__file__).resolve().parent / "os1_runtime" / "retail.json.gz"
    with target.open("wb") as out:
        with gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0) as f:
            f.write(payload)
    print(
        "Training conversations:",
        len(examples) - len(reserved),
        "labels:",
        len(model.labels),
        "feature buckets:",
        len(model.vocab),
    )


if __name__ == "__main__":
    main(sys.argv[1])
