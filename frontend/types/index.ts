/**
 * Core TypeScript types — mirrors backend Pydantic schemas.
 */

export type SignalType = "BUY" | "WATCH" | "EXIT" | "HOLD" | "NO_TRADE";
export type RecommendationStatus =
  | "ACTIVE"
  | "TARGET1_HIT"
  | "TARGET2_HIT"
  | "STOPLOSS_HIT"
  | "EXPIRED"
  | "MANUAL_EXIT";

export interface StockInfo {
  id: number;
  symbol: string;
  name: string;
  exchange: string;
  sector?: string;
}

export interface RecommendationCard {
  id: number;
  stock: StockInfo;
  signal: SignalType;
  status: RecommendationStatus;
  current_price: number;
  entry_low: number;
  entry_high: number;
  stop_loss: number;
  target1: number;
  target2: number;
  risk_reward_ratio: number;
  suggested_holding_days?: number;
  composite_score: number;
  ai_explanation?: string;
  data_source: string;
  data_timestamp?: string;
  generated_at: string;
  data_delay_warning: string;
}

export interface RecommendationDetail extends RecommendationCard {
  trailing_stop_loss?: number;
  position_size_pct?: number;
  risk_per_trade_pct?: number;
  signal_strategies?: Record<string, number>;
  technical_scores?: Record<string, unknown>;
  fundamental_scores?: Record<string, unknown>;
  institutional_scores?: Record<string, unknown>;
  entry_achieved?: boolean;
  entry_achieved_at?: string;
  target1_achieved?: boolean;
  target2_achieved?: boolean;
  stoploss_triggered?: boolean;
  max_profit_pct?: number;
  max_drawdown_pct?: number;
  realized_pnl_pct?: number;
  actual_holding_days?: number;
  closed_at?: string;
  close_reason?: string;
}

export interface TodaysPicks {
  scan_date: string;
  market_regime: string;
  total_scanned: number;
  market_open: boolean;
  market_state: "OPEN" | "PRE_MARKET" | "CLOSED";
  market_status_label: string;
  last_scan_at?: string | null;
  recommendations: RecommendationCard[];
  disclaimer: string;
}

export interface Order {
  id: number;
  recommendation_id?: number | null;
  symbol: string;
  name?: string | null;
  quantity: number;
  buy_price: number;
  bought_at: string;
  status: "OPEN" | "CLOSED";
  sell_price?: number | null;
  sold_at?: string | null;
  realized_pnl?: number | null;
  realized_pnl_pct?: number | null;
  notes?: string | null;
  current_price?: number | null;
  unrealized_pnl?: number | null;
  unrealized_pnl_pct?: number | null;
  investment_value?: number | null;
  signal?: string | null;
  stop_loss?: number | null;
  target1?: number | null;
  target2?: number | null;
  suggested_holding_days?: number | null;
  exit_note?: string | null;
  close_reason?: string | null;
}

export interface OrderCreatePayload {
  recommendation_id?: number;
  symbol: string;
  quantity: number;
  buy_price: number;
  bought_at?: string;
  notes?: string;
}

export interface OrderSellPayload {
  sell_price?: number;
  quantity?: number;
}

export interface OrderUpdatePayload {
  quantity?: number;
  buy_price?: number;
  notes?: string;
}

export interface SignalHistoryEntry {
  signal: string;
  score?: number | null;
  generated_at: string;
  status: string;
  close_reason?: string | null;
  realized_pnl_pct?: number | null;
}

export interface SignalHistory {
  symbol: string;
  name?: string | null;
  sector?: string | null;
  current_stance: string;
  active_since_days?: number | null;
  signals_last_30d: number;
  buy_signals_last_30d: number;
  watch_signals_last_30d: number;
  avg_score_30d?: number | null;
  latest_score?: number | null;
  history: SignalHistoryEntry[];
}

export interface StrategyPerformance {
  name: string;
  win_rate: number;
  avg_pnl: number;
  weight: number;
  total_signals: number;
}

export interface PerformanceSummary {
  total_recommendations: number;
  active: number;
  closed: number;
  win_rate_pct: number;
  avg_profit_pct: number;
  avg_loss_pct: number;
  expectancy_pct: number;
  max_drawdown_pct: number;
  best_trade_pct: number;
  worst_trade_pct: number;
  strategy_performance: StrategyPerformance[];
  avg_holding_days?: number;
  best_sector?: string;
  orders_open?: number | null;
  orders_closed?: number | null;
  orders_realized_pnl?: number | null;
  orders_unrealized_pnl?: number | null;
  orders_invested_value?: number | null;
  as_of?: string | null;
  disclaimer: string;
}

export interface AIQueryResponse {
  answer: string;
  data_sources: string[];
  data_timestamp: string;
  disclaimer: string;
  data_delay: string;
}

export interface QuoteResponse {
  symbol: string;
  name: string;
  exchange: string;
  ltp: number;
  open: number;
  high: number;
  low: number;
  prev_close: number;
  change_pct: number;
  volume: number;
  is_delayed: boolean;
  data_source: string;
  timestamp: string;
  delay_warning: string;
}
