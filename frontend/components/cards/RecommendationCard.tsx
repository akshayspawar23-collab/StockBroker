/**
 * Core recommendation card component — compact by design.
 * Symbol/name, recommended-since, signal badge, score, key prices.
 * Full trade plan and strategy breakdown open on the detail screen.
 */

import React from "react";
import { View, Text, StyleSheet, Pressable } from "react-native";
import { Colors, Spacing, Radius, Shadow } from "../../constants/theme";
import { RecommendationCard as RecType, SignalType } from "../../types";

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
  BUY: "rgba(0, 208, 156, 0.12)",
  WATCH: "rgba(245, 158, 11, 0.12)",
  EXIT: "rgba(239, 68, 68, 0.12)",
  HOLD: "rgba(99, 102, 241, 0.12)",
  NO_TRADE: "rgba(156, 163, 175, 0.12)",
};

export function RecommendationCardComponent({
  recommendation: rec,
  onPress,
  compact = false,
}: Props) {
  const signal = rec.signal as SignalType;
  const signalColor = SIGNAL_COLORS[signal] || Colors.neutral;
  const signalBg = SIGNAL_BG[signal] || "transparent";

  const sinceLabel = new Date(rec.generated_at).toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
  });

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
          <Text style={styles.sinceText}>Recommended since {sinceLabel}</Text>
        </View>
        <View style={styles.rightBlock}>
          <View style={[styles.signalBadge, { backgroundColor: signalBg }]}>
            <Text style={[styles.signalText, { color: signalColor }]}>
              {signal}
            </Text>
          </View>
          <Text style={[styles.scoreChip, { color: signalColor }]}>
            {rec.composite_score.toFixed(0)}/100
          </Text>
        </View>
      </View>

      {/* Compact price row — full plan opens on tap */}
      <View style={styles.priceRow}>
        <PriceCell label="CMP" value={rec.current_price} big />
        <PriceCell
          label="Entry"
          value={`${rec.entry_low}–${rec.entry_high}`}
          isRange
        />
        <PriceCell label="Stop" value={rec.stop_loss} isNegative />
      </View>

      {!compact && rec.ai_explanation ? null : null}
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
  big = false,
}: {
  label: string;
  value: number | string;
  isRange?: boolean;
  isPositive?: boolean;
  isNegative?: boolean;
  isHighlight?: boolean;
  big?: boolean;
}) {
  const color = isPositive
    ? Colors.profit
    : isNegative
      ? Colors.loss
      : isHighlight
        ? Colors.primary
        : Colors.textPrimary;

  const displayValue =
    typeof value === "number"
      ? `₹${value.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`
      : value;

  return (
    <View style={[styles.priceCell, big && styles.priceCellBig]}>
      <Text style={styles.priceCellLabel}>{label}</Text>
      <Text
        style={[
          styles.priceCellValue,
          big && styles.priceCellValueBig,
          { color },
        ]}
      >
        {displayValue}
      </Text>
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
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
    marginBottom: Spacing.sm,
  },
  stockInfo: { flex: 1, marginRight: Spacing.sm },
  symbol: {
    fontSize: 18,
    fontWeight: "700",
    color: Colors.textPrimary,
    letterSpacing: 0.5,
  },
  stockName: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  sinceText: {
    fontSize: 11,
    color: Colors.textMuted,
    marginTop: 2,
  },
  rightBlock: { alignItems: "flex-end" },
  scoreChip: {
    fontSize: 12,
    fontWeight: "700",
    marginTop: 6,
  },
  priceRow: {
    flexDirection: "row",
    gap: 8,
    marginTop: Spacing.sm,
  },
  priceCell: {
    flex: 1,
    paddingVertical: Spacing.xs,
    paddingHorizontal: Spacing.xs,
    backgroundColor: Colors.bgInput,
    borderRadius: Radius.sm,
  },
  priceCellBig: { flex: 1.4 },
  priceCellValueBig: { fontSize: 16 },
  priceCellLabel: {
    fontSize: 10,
    color: Colors.textMuted,
    textTransform: "uppercase",
    letterSpacing: 0.5,
  },
  priceCellValue: {
    fontSize: 13,
    fontWeight: "600",
    marginTop: 2,
  },
  signalBadge: {
    paddingHorizontal: 12,
    paddingVertical: 5,
    borderRadius: Radius.full,
  },
  signalText: {
    fontSize: 13,
    fontWeight: "700",
    letterSpacing: 1,
  },
});
