"""Initial schema — all tables.

Revision ID: 0001
Revises:
Create Date: 2024-01-01 00:00:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # stocks
    op.create_table(
        "stocks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("exchange", sa.Enum("NSE", "BSE", name="exchange"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("sector", sa.String(100), nullable=True),
        sa.Column("industry", sa.String(100), nullable=True),
        sa.Column("isin", sa.String(12), nullable=True, unique=True),
        sa.Column("market_cap_cr", sa.Float(), nullable=True),
        sa.Column("is_nifty50", sa.Boolean(), server_default="false"),
        sa.Column("is_nifty500", sa.Boolean(), server_default="false"),
        sa.Column("is_active", sa.Boolean(), server_default="true"),
        sa.Column("yfinance_symbol", sa.String(30), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("symbol", "exchange", name="uq_stock_symbol_exchange"),
    )
    op.create_index("ix_stocks_symbol", "stocks", ["symbol"])
    op.create_index("ix_stocks_sector", "stocks", ["sector"])

    # price_snapshots
    op.create_table(
        "price_snapshots",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("stock_id", sa.Integer(), sa.ForeignKey("stocks.id"), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("open", sa.Float(), nullable=True),
        sa.Column("high", sa.Float(), nullable=True),
        sa.Column("low", sa.Float(), nullable=True),
        sa.Column("close", sa.Float(), nullable=False),
        sa.Column("volume", sa.BigInteger(), nullable=True),
        sa.Column("delivery_volume", sa.BigInteger(), nullable=True),
        sa.Column("delivery_pct", sa.Float(), nullable=True),
        sa.Column(
            "data_source",
            sa.Enum("REALTIME", "DELAYED_15MIN", "EOD", "HISTORICAL", name="datasourcetype"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_snapshot_stock_time", "price_snapshots", ["stock_id", "timestamp"])

    # recommendations
    op.create_table(
        "recommendations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("stock_id", sa.Integer(), sa.ForeignKey("stocks.id"), nullable=False),
        sa.Column(
            "signal",
            sa.Enum("BUY", "WATCH", "EXIT", "HOLD", "NO_TRADE", name="signaltype"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "ACTIVE", "TARGET1_HIT", "TARGET2_HIT", "STOPLOSS_HIT", "EXPIRED", "MANUAL_EXIT",
                name="recommendationstatus",
            ),
            server_default="ACTIVE",
        ),
        sa.Column("generated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("price_at_signal", sa.Float(), nullable=False),
        sa.Column("entry_price_low", sa.Float(), nullable=False),
        sa.Column("entry_price_high", sa.Float(), nullable=False),
        sa.Column("stop_loss", sa.Float(), nullable=False),
        sa.Column("target1", sa.Float(), nullable=False),
        sa.Column("target2", sa.Float(), nullable=False),
        sa.Column("trailing_stop_loss", sa.Float(), nullable=True),
        sa.Column("risk_reward_ratio", sa.Float(), nullable=False),
        sa.Column("suggested_holding_days", sa.Integer(), nullable=True),
        sa.Column("position_size_pct", sa.Float(), nullable=True),
        sa.Column("risk_per_trade_pct", sa.Float(), nullable=True),
        sa.Column("composite_score", sa.Float(), nullable=True),
        sa.Column("signal_strategies", postgresql.JSON(), nullable=True),
        sa.Column("technical_scores", postgresql.JSON(), nullable=True),
        sa.Column("fundamental_scores", postgresql.JSON(), nullable=True),
        sa.Column("institutional_scores", postgresql.JSON(), nullable=True),
        sa.Column("ai_explanation", sa.Text(), nullable=True),
        sa.Column("data_source", sa.Enum("REALTIME", "DELAYED_15MIN", "EOD", "HISTORICAL", name="datasourcetype"), nullable=False),
        sa.Column("data_timestamp", sa.DateTime(timezone=True), nullable=True),
        # Outcome fields
        sa.Column("entry_achieved", sa.Boolean(), nullable=True),
        sa.Column("entry_achieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("entry_achieved_price", sa.Float(), nullable=True),
        sa.Column("target1_achieved", sa.Boolean(), nullable=True),
        sa.Column("target1_achieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("target2_achieved", sa.Boolean(), nullable=True),
        sa.Column("target2_achieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("stoploss_triggered", sa.Boolean(), nullable=True),
        sa.Column("stoploss_triggered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("max_profit_pct", sa.Float(), nullable=True),
        sa.Column("max_drawdown_pct", sa.Float(), nullable=True),
        sa.Column("realized_pnl_pct", sa.Float(), nullable=True),
        sa.Column("actual_holding_days", sa.Integer(), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("close_price", sa.Float(), nullable=True),
        sa.Column("close_reason", sa.String(50), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_rec_stock_signal", "recommendations", ["stock_id", "signal"])
    op.create_index("ix_rec_generated_at", "recommendations", ["generated_at"])
    op.create_index("ix_rec_status_signal", "recommendations", ["status", "signal"])

    # strategy_outcomes
    op.create_table(
        "strategy_outcomes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("recommendation_id", sa.Integer(), sa.ForeignKey("recommendations.id"), nullable=False),
        sa.Column("strategy_name", sa.String(100), nullable=False),
        sa.Column("strategy_score", sa.Float(), nullable=True),
        sa.Column("weight_at_signal", sa.Float(), nullable=True),
        sa.Column("signal_contributed", sa.Enum("BUY", "WATCH", "EXIT", "HOLD", "NO_TRADE", name="signaltype"), nullable=True),
        sa.Column("outcome_pnl_pct", sa.Float(), nullable=True),
        sa.Column("outcome_correct", sa.Boolean(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_strategy_outcomes_rec_id", "strategy_outcomes", ["recommendation_id"])
    op.create_index("ix_strategy_outcomes_name", "strategy_outcomes", ["strategy_name"])

    # strategy_weights
    op.create_table(
        "strategy_weights",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("strategy_name", sa.String(100), nullable=False, unique=True),
        sa.Column("current_weight", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("baseline_weight", sa.Float(), nullable=True, server_default="1.0"),
        sa.Column("win_rate_30d", sa.Float(), nullable=True),
        sa.Column("win_rate_90d", sa.Float(), nullable=True),
        sa.Column("avg_pnl_30d", sa.Float(), nullable=True),
        sa.Column("avg_pnl_90d", sa.Float(), nullable=True),
        sa.Column("sharpe_30d", sa.Float(), nullable=True),
        sa.Column("total_signals", sa.Integer(), server_default="0"),
        sa.Column("total_wins", sa.Integer(), server_default="0"),
        sa.Column("last_updated", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
    )

    # market_conditions
    op.create_table(
        "market_conditions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("date", sa.DateTime(timezone=True), nullable=False, unique=True),
        sa.Column("nifty_close", sa.Float(), nullable=True),
        sa.Column("nifty_change_pct", sa.Float(), nullable=True),
        sa.Column("advance_decline_ratio", sa.Float(), nullable=True),
        sa.Column("market_breadth", sa.Float(), nullable=True),
        sa.Column("fear_greed_index", sa.Float(), nullable=True),
        sa.Column("regime", sa.String(30), nullable=True),
        sa.Column("fii_net_buy_cr", sa.Float(), nullable=True),
        sa.Column("dii_net_buy_cr", sa.Float(), nullable=True),
        sa.Column("top_sectors", postgresql.JSON(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_market_conditions_date", "market_conditions", ["date"])

    # bulk_block_deals
    op.create_table(
        "bulk_block_deals",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("stock_id", sa.Integer(), sa.ForeignKey("stocks.id"), nullable=True),
        sa.Column("deal_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deal_type", sa.String(10), nullable=True),
        sa.Column("client_name", sa.String(200), nullable=True),
        sa.Column("buy_sell", sa.String(4), nullable=True),
        sa.Column("quantity", sa.BigInteger(), nullable=True),
        sa.Column("trade_price", sa.Float(), nullable=True),
        sa.Column("source", sa.String(50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_deal_stock_date", "bulk_block_deals", ["stock_id", "deal_date"])


def downgrade() -> None:
    op.drop_table("bulk_block_deals")
    op.drop_table("market_conditions")
    op.drop_table("strategy_weights")
    op.drop_table("strategy_outcomes")
    op.drop_table("recommendations")
    op.drop_table("price_snapshots")
    op.drop_table("stocks")
