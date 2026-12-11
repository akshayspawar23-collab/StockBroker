"""
Unit tests for the self-learning strategy weight updater.
Validates walk-forward logic and overfitting guards — no DB needed.
"""
import pytest

from app.services.performance.strategy_learner import StrategyLearner, MIN_WEIGHT, MAX_WEIGHT


class TestStrategyLearner:
    def setup_method(self):
        self.learner = StrategyLearner()

    def test_weight_bounded_min(self):
        # Consistently losing strategy
        pnls = [-3.0, -2.5, -4.0, -1.5, -2.0] * 10
        weight, _ = self.learner._compute_weight("TEST_STRATEGY", pnls)
        assert weight >= MIN_WEIGHT

    def test_weight_bounded_max(self):
        # Consistently winning strategy with high returns
        pnls = [5.0, 4.5, 6.0, 5.5, 7.0] * 10
        weight, _ = self.learner._compute_weight("TEST_STRATEGY", pnls)
        assert weight <= MAX_WEIGHT

    def test_winning_strategy_weight_above_one(self):
        pnls = [3.0, 2.5, 4.0, 3.5, 2.0] * 8
        weight, metrics = self.learner._compute_weight("WINNER", pnls)
        assert weight >= 1.0
        assert metrics["win_rate"] == 1.0

    def test_losing_strategy_weight_below_one(self):
        pnls = [-2.0, -1.5, -3.0, -2.5, 0.5] * 8
        weight, metrics = self.learner._compute_weight("LOSER", pnls)
        assert weight < 1.0

    def test_metrics_win_rate_correct(self):
        pnls = [1.0, -1.0, 1.0, -1.0, 1.0, -1.0]  # 50% win rate
        _, metrics = self.learner._compute_weight("SPLIT", pnls)
        assert abs(metrics["win_rate"] - 0.5) < 0.01

    def test_metrics_avg_pnl(self):
        pnls = [2.0, 2.0, 2.0, 2.0]
        _, metrics = self.learner._compute_weight("CONST", pnls)
        assert abs(metrics["avg_pnl"] - 2.0) < 0.01

    def test_oos_penalty_applied(self):
        # Training: good. OOS: bad. Should penalize.
        import numpy as np
        np.random.seed(0)
        # First 70 entries: winning
        good = [3.0] * 70
        # Last 30 entries (OOS window): losing
        bad = [-3.0] * 30
        pnls_mixed = good + bad

        # Compare against consistently good
        pnls_good = [3.0] * 100

        w_mixed, _ = self.learner._compute_weight("MIXED", pnls_mixed)
        w_good, _ = self.learner._compute_weight("GOOD", pnls_good)

        assert w_mixed < w_good

    def test_minimum_signals_check(self):
        # Fewer than MIN_SIGNALS_FOR_ADJUSTMENT entries
        pnls = [1.0, 2.0, -1.0]  # only 3
        weight, metrics = self.learner._compute_weight("FEW", pnls)
        # Still returns a weight (the DB gate is in run(), not _compute_weight)
        assert isinstance(weight, float)

    def test_weight_is_float(self):
        pnls = [1.5, -0.5, 2.0, -1.0, 3.0] * 5
        weight, _ = self.learner._compute_weight("TYPE_CHECK", pnls)
        assert isinstance(weight, float)

    def test_zero_variance_no_crash(self):
        # All same P&L — std dev is 0
        pnls = [2.0] * 30
        weight, _ = self.learner._compute_weight("FLAT", pnls)
        assert MIN_WEIGHT <= weight <= MAX_WEIGHT
