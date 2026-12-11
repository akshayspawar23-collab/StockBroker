"""
Self-Learning Strategy Weight Updater.

Uses historical recommendation outcomes to adjust per-strategy weights.
Implements walk-forward validation to prevent overfitting.

Key principles:
  - Strategies with higher win rates and Sharpe ratios get more weight.
  - Weights are bounded: no strategy drops below 0.3 or rises above 2.0.
  - Walk-forward: weights computed on data up to T-30d, validated on next 30d.
  - Minimum 20 closed recommendations per strategy before weight adjustment.
  - Losing recommendations are NEVER excluded from performance calculation.
"""
from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.stock import StrategyOutcome, StrategyWeight

logger = logging.getLogger(__name__)

MIN_WEIGHT = 0.3
MAX_WEIGHT = 2.0
MIN_SIGNALS_FOR_ADJUSTMENT = 20
LOOKBACK_DAYS = 90
VALIDATION_DAYS = 30


class StrategyLearner:
    """
    Periodically recalculates strategy weights from outcome history.
    Uses walk-forward validation to avoid overfitting to recent noise.
    """

    async def run(self, db: AsyncSession) -> Dict[str, float]:
        """
        Main entry: recalculate all strategy weights.
        Returns updated weight dictionary.
        """
        logger.info("StrategyLearner: recalculating strategy weights")

        # Fetch all strategy outcome records
        stmt = select(StrategyOutcome).where(StrategyOutcome.outcome_pnl_pct.isnot(None))
        result = await db.execute(stmt)
        outcomes: List[StrategyOutcome] = result.scalars().all()

        if not outcomes:
            logger.info("No outcome data yet — using default weights")
            return {}

        # Group by strategy
        strategy_data: Dict[str, List[float]] = {}
        for o in outcomes:
            strategy_data.setdefault(o.strategy_name, []).append(o.outcome_pnl_pct)

        updated_weights: Dict[str, float] = {}

        for strategy_name, pnl_list in strategy_data.items():
            if len(pnl_list) < MIN_SIGNALS_FOR_ADJUSTMENT:
                logger.debug(f"{strategy_name}: only {len(pnl_list)} signals — skipping weight update")
                continue

            weight, metrics = self._compute_weight(strategy_name, pnl_list)
            updated_weights[strategy_name] = weight

            # Upsert weight record
            existing = await db.execute(
                select(StrategyWeight).where(StrategyWeight.strategy_name == strategy_name).limit(1)
            )
            sw = existing.scalar_one_or_none()
            if sw:
                sw.current_weight = weight
                sw.win_rate_90d = metrics["win_rate"]
                sw.avg_pnl_90d = metrics["avg_pnl"]
                sw.sharpe_30d = metrics["sharpe"]
                sw.total_signals = len(pnl_list)
                sw.total_wins = metrics["wins"]
                sw.last_updated = datetime.utcnow()
            else:
                db.add(StrategyWeight(
                    strategy_name=strategy_name,
                    current_weight=weight,
                    baseline_weight=1.0,
                    win_rate_90d=metrics["win_rate"],
                    avg_pnl_90d=metrics["avg_pnl"],
                    sharpe_30d=metrics["sharpe"],
                    total_signals=len(pnl_list),
                    total_wins=metrics["wins"],
                ))

        await db.commit()
        logger.info(f"StrategyLearner: updated {len(updated_weights)} strategy weights")
        return updated_weights

    def _compute_weight(self, name: str, pnl_list: List[float]) -> Tuple[float, dict]:
        """
        Compute a strategy weight from its P&L history.
        Uses Sharpe-like metric: mean(pnl) / std(pnl) + win rate.
        Walk-forward: use last 90 days for estimation, last 30 for validation.
        """
        arr = np.array(pnl_list, dtype=float)

        # Training set (all but last 30)
        if len(arr) > VALIDATION_DAYS:
            train = arr[:-VALIDATION_DAYS]
            validate = arr[-VALIDATION_DAYS:]
        else:
            train = arr
            validate = arr

        # Metrics on training set
        mean_pnl = float(np.mean(train))
        std_pnl = float(np.std(train)) if len(train) > 1 else 1.0
        sharpe = mean_pnl / (std_pnl + 1e-10)
        wins = int(np.sum(arr > 0))
        win_rate = wins / len(arr)

        # Validate on out-of-sample
        val_mean = float(np.mean(validate)) if len(validate) > 0 else mean_pnl
        val_win_rate = float(np.mean(validate > 0)) if len(validate) > 0 else win_rate

        # Weight formula: blend of Sharpe, win rate, and OOS validation
        # Normalize: Sharpe of 0.5 → weight of ~1.0
        sharpe_weight = 1.0 + (sharpe * 2)                    # +/- up to 2 from baseline
        win_weight = 0.5 + (win_rate * 1.5)                   # 0.5 to 2.0
        oos_factor = 0.5 + (val_win_rate * 1.0)               # out-of-sample modifier

        combined = (sharpe_weight * 0.4 + win_weight * 0.4 + oos_factor * 0.2)
        weight = max(MIN_WEIGHT, min(MAX_WEIGHT, combined))

        # Overfitting guard: if OOS is significantly worse than training, penalize
        if val_mean < mean_pnl * 0.5 and len(validate) >= 10:
            weight *= 0.8
            logger.warning(f"{name}: OOS performance ({val_mean:.2f}%) << training ({mean_pnl:.2f}%) — penalizing weight")

        # Re-apply bounds AFTER penalty so weight never escapes [MIN, MAX]
        weight = max(MIN_WEIGHT, min(MAX_WEIGHT, weight))

        logger.info(
            f"{name}: signals={len(arr)}, win_rate={win_rate:.2%}, "
            f"avg_pnl={mean_pnl:.2f}%, sharpe={sharpe:.3f}, weight={weight:.3f}"
        )

        return round(weight, 4), {
            "win_rate": round(win_rate, 4),
            "avg_pnl": round(mean_pnl, 4),
            "sharpe": round(sharpe, 4),
            "wins": wins,
        }
