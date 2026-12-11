/**
 * Core recommendation card component.
 * Displays: symbol, signal badge, price, entry, stop, targets, R:R, explanation.
 */

import React from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  Pressable,
} from 'react-native';
import { Colors, Typography, Spacing, Radius, Shadow } from '../../constants/theme';
import { RecommendationCard as RecType, SignalType } from '../../types';

interface Props {
  recommendation: RecType;
  onPress?: () => void;
  compact?: boolean;
}

const SIGNAL_COLORS: Record<SignalType, string> = {
  BUY: Colors.buy,
  WATCH: Colors.watch,
  EXIT: Colors.exit,
  HOLD: Colors.hold,
  NO_TRADE: Colors.neutral,
};

const SIGNAL_BG: Record<SignalType, string> = {
  BUY: 'rgba(0, 208, 156, 0.12)',
  WATCH: 'rgba(245, 158, 11, 0.12)',
  EXIT: 'rgba(239, 68, 68, 0.12)',
  HOLD: 'rgba(99, 102, 241, 0.12)',
  NO_TRADE: 'rgba(156, 163, 175, 0.12)',
};

export function RecommendationCardComponent({ recommendation: rec, onPress, compact = false }: Props) {
  const signal = rec.signal as SignalType;
  const signalColor = SIGNAL_COLORS[signal] || Colors.neutral;
  const signalBg = SIGNAL_BG[signal] || 'transparent';

  const changeFromEntry =
    ((rec.current_price - rec.entry_low) / rec.entry_low) * 100;

  return (
    <Pressable
      style={({ pressed }) => [styles.card, pressed && styles.cardPressed]}
      onPress={onPress}
    >
      {/* Header Row */}
      <View style={styles.header}>
        <View style={styles.stockInfo}>
          <Text style={styles.symbol}>{rec.stock.symbol}</Text>
          <Text style={styles.stockName} numberOfLines={1}>
            {rec.stock.name}
          </Text>
        </View>
        <View style={[styles.signalBadge, { backgroundColor: signalBg }]}>
          <Text style={[styles.signalText, { color: signalColor }]}>
            {signal}
          </Text>
        </View>
      </View>

      {/* Score bar */}
      <View style={styles.scoreRow}>
        <Text style={styles.scoreLabel}>AI Score</Text>
        <View style={styles.scoreBarBg}>
          <View
            style={[
              styles.scoreBarFill,
              {
                width: `${rec.composite_score}%`,
                backgroundColor: signalColor,
              },
            ]}
          />
        </View>
        <Text style={[styles.scoreValue, { color: signalColor }]}>
          {rec.composite_score.toFixed(0)}
        </Text>
      </View>

      {/* Price Grid */}
      <View style={styles.priceGrid}>
        <PriceCell label="CMP" value={rec.current_price} />
        <PriceCell label="Entry" value={`${rec.entry_low}–${rec.entry_high}`} isRange />
        <PriceCell label="Stop" value={rec.stop_loss} isNegative />
        <PriceCell label="T1" value={rec.target1} isPositive />
        <PriceCell label="T2" value={rec.target2} isPositive />
        <PriceCell
          label="R:R"
          value={rec.risk_reward_ratio.toFixed(1) + 'x'}
          isHighlight
        />
      </View>

      {/* Holding + Sector */}
      <View style={styles.metaRow}>
        {rec.suggested_holding_days && (
          <Chip label={`${rec.suggested_holding_days}d hold`} />
        )}
        {rec.stock.sector && <Chip label={rec.stock.sector} />}
        <Chip label={rec.data_source.includes('delay') ? '15m delay' : rec.data_source} dim />
      </View>

      {/* AI Explanation */}
      {!compact && rec.ai_explanation && (
        <Text style={styles.explanation} numberOfLines={3}>
          {rec.ai_explanation}
        </Text>
      )}
    </Pressable>
  );
}

function PriceCell({
  label,
  value,
  isRange = false,
  isPositive = false,
  isNegative = false,
  isHighlight = false,
}: {
  label: string;
  value: number | string;
  isRange?: boolean;
  isPositive?: boolean;
  isNegative?: boolean;
  isHighlight?: boolean;
}) {
  const color = isPositive
    ? Colors.profit
    : isNegative
    ? Colors.loss
    : isHighlight
    ? Colors.primary
    : Colors.textPrimary;

  const displayValue =
    typeof value === 'number'
      ? `₹${value.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`
      : value;

  return (
    <View style={styles.priceCell}>
      <Text style={styles.priceCellLabel}>{label}</Text>
      <Text style={[styles.priceCellValue, { color }]}>{displayValue}</Text>
    </View>
  );
}

function Chip({ label, dim = false }: { label: string; dim?: boolean }) {
  return (
    <View style={[styles.chip, dim && styles.chipDim]}>
      <Text style={[styles.chipText, dim && styles.chipTextDim]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: Colors.bgCard,
    borderRadius: Radius.md,
    padding: Spacing.md,
    marginBottom: Spacing.sm,
    borderWidth: 1,
    borderColor: Colors.border,
    ...Shadow.card,
  },
  cardPressed: {
    opacity: 0.85,
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    marginBottom: Spacing.sm,
  },
  stockInfo: { flex: 1, marginRight: Spacing.sm },
  symbol: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
    letterSpacing: 0.5,
  },
  stockName: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  signalBadge: {
    paddingHorizontal: 12,
    paddingVertical: 5,
    borderRadius: Radius.full,
  },
  signalText: {
    fontSize: 13,
    fontWeight: '700',
    letterSpacing: 1,
  },
  scoreRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: Spacing.sm,
  },
  scoreLabel: {
    fontSize: 11,
    color: Colors.textMuted,
    width: 55,
  },
  scoreBarBg: {
    flex: 1,
    height: 4,
    backgroundColor: Colors.bgInput,
    borderRadius: 2,
    marginHorizontal: Spacing.sm,
  },
  scoreBarFill: {
    height: 4,
    borderRadius: 2,
  },
  scoreValue: {
    fontSize: 13,
    fontWeight: '700',
    width: 30,
    textAlign: 'right',
  },
  priceGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    marginBottom: Spacing.sm,
    gap: 2,
  },
  priceCell: {
    width: '32%',
    paddingVertical: Spacing.xs,
    paddingHorizontal: Spacing.xs,
    backgroundColor: Colors.bgInput,
    borderRadius: Radius.sm,
    marginBottom: 4,
  },
  priceCellLabel: {
    fontSize: 10,
    color: Colors.textMuted,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  priceCellValue: {
    fontSize: 13,
    fontWeight: '600',
    marginTop: 2,
  },
  metaRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
    marginBottom: Spacing.xs,
  },
  chip: {
    backgroundColor: 'rgba(0, 208, 156, 0.1)',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: Radius.full,
  },
  chipDim: {
    backgroundColor: Colors.bgInput,
  },
  chipText: {
    fontSize: 11,
    color: Colors.primary,
    fontWeight: '500',
  },
  chipTextDim: {
    color: Colors.textMuted,
  },
  explanation: {
    fontSize: 13,
    color: Colors.textSecondary,
    lineHeight: 18,
    marginTop: Spacing.xs,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
    paddingTop: Spacing.xs,
  },
});
