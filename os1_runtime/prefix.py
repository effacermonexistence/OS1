"""Local customer-prefix signal. No transcript or training example is stored."""

from __future__ import annotations

import collections
import functools
import gzip
import hashlib
from importlib.resources import files
import json
import math
import re


def features(turns):
    for turn in turns:
        words = re.findall("[a-z]+", turn.lower())
        for gram in words + [" ".join(pair) for pair in zip(words, words[1:])]:
            yield hashlib.blake2s(gram.encode(), digest_size=2).hexdigest()


class PrefixNB:
    """Multinomial NB over pooled prefixes. Temperature is not a precision guarantee."""

    def __init__(self, counts, priors):
        self.labels = tuple(sorted(priors))
        self.counts = counts
        self.priors = priors
        self.vocab = set().union(*(counts[label].keys() for label in self.labels))
        self.den = {
            k: math.log(sum(counts[k].values()) + 0.2 * len(self.vocab)) for k in self.labels
        }

    def __call__(self, turns):
        terms = collections.Counter(t for t in features(turns) if t in self.vocab)
        values = {}
        for label in self.labels:
            counts = self.counts[label]
            likelihood = math.fsum(
                freq * (math.log(counts.get(t, 0) + 0.2) - self.den[label])
                for t, freq in terms.items()
            )
            values[label] = (math.log(self.priors[label]) + likelihood) / 8.0
        winner = max(values, key=values.get)
        return winner, 1.0 / math.fsum(math.exp(x - values[winner]) for x in values.values())

    @classmethod
    def fit(cls, examples):
        """Each item is (inventory label, ordered list of customer utterances)."""
        counts = collections.defaultdict(collections.Counter)
        priors = collections.Counter()
        for label, turns in examples:
            terms = collections.Counter()
            for turn in turns[:12]:
                terms.update(features([turn]))
                counts[label].update(terms)
                priors[label] += 1
        if len(priors) < 2 or not any(counts.values()):
            raise ValueError("need multiple nonempty training classes")
        return cls(dict(counts), dict(priors))


@functools.lru_cache(maxsize=1)
def retail():
    data = files("os1_runtime").joinpath("retail.json.gz").read_bytes()
    return PrefixNB(**json.loads(gzip.decompress(data)))
