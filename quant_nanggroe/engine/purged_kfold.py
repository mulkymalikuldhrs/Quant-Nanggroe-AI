"""Purged K-Fold Cross-Validation - Eliminate Lookahead Bias. From Lopez de Prado."""
from dataclasses import dataclass
from typing import List

import numpy as np


@dataclass
class FoldResult:
    fold_number: int; train_start: int; train_end: int
    test_start: int; test_end: int; is_valid: bool; sharpe: float = 0.0

@dataclass
class PurgedCVResult:
    folds: List[FoldResult]; mean_sharpe: float; std_sharpe: float
    deflated_sharpe: float; n_significant_folds: int; lookahead_contamination: bool

class PurgedKFold:
    """Train/test windows NEVER overlap."""
    def __init__(self, n_splits=5, train_size=252, test_size=63, embargo=5, purge=None):
        self.n_splits = n_splits; self.train_size = train_size
        self.test_size = test_size; self.embargo = embargo
        self.purge = purge if purge else test_size
    def split(self, n_samples):
        folds = []
        fold_space = self.train_size + self.purge + self.test_size
        max_folds = max(1, (n_samples - self.test_size) // fold_space)
        actual = min(self.n_splits, max_folds)
        step = max(1, (n_samples - self.train_size - self.purge - self.test_size) // actual)
        for i in range(actual):
            ts = i * step; te = ts + self.train_size
            tes = te + self.purge + self.embargo; tee = tes + self.test_size
            if tee > n_samples: break
            folds.append(FoldResult(fold_number=i+1, train_start=ts, train_end=te, test_start=tes, test_end=tee, is_valid=tes > te))
        return folds
    @staticmethod
    def validate(folds): return all(f.is_valid for f in folds)
