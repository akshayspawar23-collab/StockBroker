/**
 * Recommendation Detail Screen.
 * Shows full signal breakdown, strategy scores, and live outcome tracking.
 */

import React, { useState } from "react";
import {
  View,
  Text,
  ScrollView,
  StyleSheet,
  ActivityIndicator,
  Pressable,
  Modal,
  TextInput,
  Alert,
} from "react-native";
import { useLocalSearchParams, router } from "expo-router";
import { useQuery, useMutation } from "@tanstack/react-query";

import {
  fetchRecommendationDetail,
  fetchSignalHistory,
  createOrder,
} from "../../services/api";
import {
  Colors,
  Spacing,
  Typography,
  Radius,
  Shadow,
} from "../../constants/theme";
import { SignalType } from "../../types";

const SIGNAL_COLORS: Record<SignalType, string> = {
  BUY: Colors.buy,
  WATCH: Colors.watch,
  EXIT: Colors.exit,
  HOLD: Colors.hold,
  NO_TRADE: Colors.neutral,
};

export default function RecommendationDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();

  const {
    data: rec,
    isLoading,
    isError,
  } = useQuery({
    queryKey: ["rec-detail", id],
    queryFn: () => fetchRecommendationDetail(Number(id)),
    enabled: !!id,
  });

  // Signal history & consistency for this stock — answers "is this stock
  // recommended consistently?" before the user buys.
  const symbol = rec?.stock.symbol;
  const { data: history } = useQuery({
    queryKey: ["signal-history", symbol],
    queryFn: () => fetchSignalHistory(symbol!),
    enabled: !!symbol,
    staleTime: 5 * 60 * 1000,
  });

  // ── Mark as Bought (user order entry) ──────────────────────────────────────
  const [buyModalVisible, setBuyModalVisible] = React.useState(false);
  const [buyPrice, setBuyPrice] = React.useState("");
  const [buyQty, setBuyQty] = React.useState("1");

  const buyMutation = useMutation({
    mutationFn: () =>
      createOrder({
        recommendation_id: Number(id),
        symbol: rec!.stock.symbol,
        quantity: parseFloat(buyQty),
        buy_price: parseFloat(buyPrice),
      }),
    onSuccess: () => {
      setBuyModalVisible(false);
      Alert.alert(
        "Position saved",
        "Your purchase is now tracked in My Positions with live P&L and sell guidance.",
      );
      router.push("/(tabs)/orders");
    },
    onError: (e: Error) => Alert.alert("Could not save position", e.message),
  });

  const openBuyModal = () => {
    setBuyPrice(String(rec?.current_price ?? ""));
    setBuyQty("1");
    setBuyModalVisible(true);
  };

  const buyInputValid =
    !!buyPrice &&
    !!buyQty &&
    !isNaN(parseFloat(buyPrice)) &&
    !isNaN(parseFloat(buyQty)) &&
    parseFloat(buyPrice) > 0 &&
    parseFloat(buyQty) > 0;

  if (isLoading) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color={Colors.primary} />
      </View>
    );
  }

  if (isError || !rec) {
    return (
      <View style={styles.loadingContainer}>
        <Text style={styles.errorText}>Failed to load recommendation</Text>
      </View>
    );
  }

  const signal = rec.signal as SignalType;
  const signalColor = SIGNAL_COLORS[signal] || Colors.neutral;

  return (
    <ScrollView style={styles.container} contentContainerStyle={styles.content}>
      {/* Header */}
      <View style={styles.header}>
        <View>
          <Text style={styles.symbol}>{rec.stock.symbol}</Text>
          <Text style={styles.name}>{rec.stock.name}</Text>
        </View>
        <View
          style={[styles.signalBadge, { backgroundColor: `${signalColor}20` }]}
        >
          <Text style={[styles.signalText, { color: signalColor }]}>
            {signal}
          </Text>
        </View>
      </View>

      {/* Score */}
      <View style={styles.scoreCard}>
        <Text style={styles.scoreLabel}>Composite Score</Text>
        <Text style={[styles.scoreValue, { color: signalColor }]}>
          {rec.composite_score.toFixed(0)}/100
        </Text>
        <View style={styles.scoreBar}>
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
      </View>

      {/* AI Explanation */}
      {rec.ai_explanation && (
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>AI Analysis</Text>
          <Text style={styles.explanation}>{rec.ai_explanation}</Text>
        </View>
      )}

      {/* Trade Parameters */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Trade Parameters</Text>
        <View style={styles.paramGrid}>
          <ParamRow
            label="Current Price"
            value={`₹${rec.current_price.toLocaleString("en-IN")}`}
          />
          <ParamRow
            label="Entry Zone"
            value={`₹${rec.entry_low} – ₹${rec.entry_high}`}
          />
          <ParamRow
            label="Stop Loss"
            value={`₹${rec.stop_loss}`}
            valueColor={Colors.loss}
          />
          <ParamRow
            label="Target 1"
            value={`₹${rec.target1}`}
            valueColor={Colors.profit}
          />
          <ParamRow
            label="Target 2"
            value={`₹${rec.target2}`}
            valueColor={Colors.profit}
          />
          <ParamRow
            label="Risk:Reward"
            value={`${rec.risk_reward_ratio.toFixed(1)}x`}
            valueColor={signalColor}
          />
          <ParamRow
            label="Holding Period"
            value={`~${rec.suggested_holding_days ?? "?"} days`}
          />
          {rec.position_size_pct && (
            <ParamRow
              label="Position Size"
              value={`${rec.position_size_pct.toFixed(1)}% of portfolio`}
            />
          )}
        </View>
      </View>

      {/* Outcome Tracking */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Outcome Tracking</Text>
        <OutcomeRow label="Entry Achieved" value={rec.entry_achieved} />
        <OutcomeRow label="Target 1 Hit" value={rec.target1_achieved} />
        <OutcomeRow label="Target 2 Hit" value={rec.target2_achieved} />
        <OutcomeRow
          label="Stop-Loss Triggered"
          value={rec.stoploss_triggered}
          isNegative
        />
        {rec.realized_pnl_pct != null && (
          <ParamRow
            label="Realized P&L"
            value={`${rec.realized_pnl_pct >= 0 ? "+" : ""}${rec.realized_pnl_pct.toFixed(2)}%`}
            valueColor={rec.realized_pnl_pct >= 0 ? Colors.profit : Colors.loss}
          />
        )}
        {rec.max_profit_pct != null && (
          <ParamRow
            label="Max Profit (peak)"
            value={`+${rec.max_profit_pct.toFixed(2)}%`}
            valueColor={Colors.profit}
          />
        )}
        {rec.max_drawdown_pct != null && (
          <ParamRow
            label="Max Drawdown"
            value={`${rec.max_drawdown_pct.toFixed(2)}%`}
            valueColor={Colors.loss}
          />
        )}
      </View>

      {/* Strategy Breakdown */}
      {rec.signal_strategies &&
        Object.keys(rec.signal_strategies).length > 0 && (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Strategy Scores</Text>
            {Object.entries(rec.signal_strategies)
              .sort(([, a], [, b]) => b - a)
              .map(([name, score]) => (
                <View key={name} style={styles.stratRow}>
                  <Text style={styles.stratName}>
                    {name.replace(/_/g, " ")}
                  </Text>
                  <View style={styles.stratBarContainer}>
                    <View
                      style={[
                        styles.stratBar,
                        {
                          width: `${score}%`,
                          backgroundColor:
                            score >= 60
                              ? Colors.profit
                              : score >= 40
                                ? Colors.watch
                                : Colors.loss,
                        },
                      ]}
                    />
                  </View>
                  <Text style={styles.stratScore}>{score.toFixed(0)}</Text>
                </View>
              ))}
          </View>
        )}

      {/* Signal History & Consistency */}
      {history && (
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Signal History</Text>
          <View style={styles.paramGrid}>
            <ParamRow label="Current stance" value={history.current_stance} />
            <ParamRow
              label="Active for"
              value={
                history.active_since_days != null
                  ? `${history.active_since_days} day(s)`
                  : "—"
              }
            />
            <ParamRow
              label="Signals (30d)"
              value={`${history.signals_last_30d} (${history.buy_signals_last_30d} BUY / ${history.watch_signals_last_30d} WATCH)`}
            />
            {history.avg_score_30d != null && (
              <ParamRow
                label="Avg score (30d)"
                value={`${history.avg_score_30d}/100`}
              />
            )}
          </View>
          {history.history.length > 0 && (
            <View style={{ marginTop: 8 }}>
              {history.history.slice(0, 6).map((h, idx) => (
                <View key={idx} style={styles.historyRow}>
                  <Text style={styles.historyDate}>
                    {new Date(h.generated_at).toLocaleDateString("en-IN", {
                      day: "2-digit",
                      month: "short",
                    })}{" "}
                    · {h.signal} · {h.score?.toFixed(0) ?? "—"}/100
                  </Text>
                  <Text
                    style={[
                      styles.historyStatus,
                      {
                        color:
                          h.status === "ACTIVE"
                            ? Colors.watch
                            : h.close_reason === "STOPLOSS"
                              ? Colors.loss
                              : Colors.profit,
                      },
                    ]}
                  >
                    {h.status === "ACTIVE"
                      ? "still active"
                      : h.close_reason
                        ? h.close_reason
                        : h.status}
                  </Text>
                </View>
              ))}
            </View>
          )}
          <Text style={styles.historyHint}>
            A stock worth acting on tends to stay active across scans. Check
            that the stance has persisted and scores hold above the signal
            threshold before buying.
          </Text>
        </View>
      )}

      {/* Mark as Bought — records the user's actual purchase for tracking */}
      <Pressable style={styles.buyButton} onPress={openBuyModal}>
        <Text style={styles.buyButtonText}>🧾 Mark as Bought</Text>
      </Pressable>

      {/* Data Freshness */}
      <View style={styles.dataFreshnessCard}>
        <Text style={styles.dataFreshnessTitle}>Data Freshness</Text>
        <Text style={styles.dataFreshnessText}>
          Source: {rec.data_source}
          {"\n"}
          Signal generated: {new Date(rec.generated_at).toLocaleString("en-IN")}
          {"\n"}
          ⚠️ {rec.data_delay_warning}
        </Text>
      </View>

      <View style={styles.disclaimer}>
        <Text style={styles.disclaimerText}>
          This signal is for educational and informational purposes only. It is
          NOT investment advice. Market data is delayed. All past performance
          data includes losing trades. Past performance does not guarantee
          future results. Consult a SEBI-registered Research Analyst before
          investing.
        </Text>
      </View>

      {/* Buy-entry modal: purchase price + quantity for order tracking */}
      <Modal
        visible={buyModalVisible}
        transparent
        animationType="fade"
        onRequestClose={() => setBuyModalVisible(false)}
      >
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>Record your purchase</Text>
            <Text style={styles.modalSub}>
              {rec.stock.symbol} — signal plan: entry ₹{rec.entry_low}–₹
              {rec.entry_high}, stop ₹{rec.stop_loss}, targets ₹{rec.target1}/₹
              {rec.target2}
            </Text>

            <Text style={styles.inputLabel}>Buy price per share (₹)</Text>
            <TextInput
              style={styles.input}
              keyboardType="decimal-pad"
              value={buyPrice}
              onChangeText={setBuyPrice}
              placeholder={`e.g. ${rec.current_price}`}
              placeholderTextColor={Colors.textMuted}
            />

            <Text style={styles.inputLabel}>Quantity</Text>
            <TextInput
              style={styles.input}
              keyboardType="number-pad"
              value={buyQty}
              onChangeText={setBuyQty}
              placeholder="e.g. 10"
              placeholderTextColor={Colors.textMuted}
            />

            <View style={styles.modalActions}>
              <Pressable
                style={styles.cancelButton}
                onPress={() => setBuyModalVisible(false)}
              >
                <Text style={styles.cancelText}>Cancel</Text>
              </Pressable>
              <Pressable
                style={[
                  styles.saveButton,
                  (!buyInputValid || buyMutation.isPending) && { opacity: 0.5 },
                ]}
                disabled={!buyInputValid || buyMutation.isPending}
                onPress={() => buyMutation.mutate()}
              >
                <Text style={styles.saveText}>
                  {buyMutation.isPending ? "Saving…" : "Save position"}
                </Text>
              </Pressable>
            </View>
          </View>
        </View>
      </Modal>
    </ScrollView>
  );
}

function ParamRow({
  label,
  value,
  valueColor,
}: {
  label: string;
  value: string;
  valueColor?: string;
}) {
  return (
    <View style={paramStyles.row}>
      <Text style={paramStyles.label}>{label}</Text>
      <Text
        style={[paramStyles.value, valueColor ? { color: valueColor } : {}]}
      >
        {value}
      </Text>
    </View>
  );
}

function OutcomeRow({
  label,
  value,
  isNegative = false,
}: {
  label: string;
  value?: boolean | null;
  isNegative?: boolean;
}) {
  const icon = value == null ? "—" : value ? (isNegative ? "❌" : "✅") : "⏳";
  const color =
    value == null
      ? Colors.textMuted
      : value
        ? isNegative
          ? Colors.loss
          : Colors.profit
        : Colors.textMuted;

  return (
    <View style={paramStyles.row}>
      <Text style={paramStyles.label}>{label}</Text>
      <Text style={[paramStyles.value, { color }]}>{icon}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.bg },
  content: { padding: Spacing.md, paddingBottom: Spacing.xxl },
  loadingContainer: {
    flex: 1,
    justifyContent: "center",
    alignItems: "center",
    backgroundColor: Colors.bg,
  },
  errorText: { ...Typography.bodySmall },
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
    marginBottom: Spacing.md,
  },
  symbol: { fontSize: 26, fontWeight: "800", color: Colors.textPrimary },
  name: { fontSize: 14, color: Colors.textSecondary, marginTop: 2 },
  signalBadge: {
    paddingHorizontal: 14,
    paddingVertical: 7,
    borderRadius: Radius.full,
  },
  signalText: { fontSize: 15, fontWeight: "800", letterSpacing: 1.5 },
  scoreCard: {
    backgroundColor: Colors.bgCard,
    borderRadius: Radius.md,
    padding: Spacing.md,
    marginBottom: Spacing.md,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  scoreLabel: { fontSize: 12, color: Colors.textMuted, marginBottom: 4 },
  scoreValue: { fontSize: 32, fontWeight: "800", marginBottom: Spacing.sm },
  scoreBar: {
    height: 6,
    backgroundColor: Colors.bgInput,
    borderRadius: 3,
  },
  scoreBarFill: { height: 6, borderRadius: 3 },
  section: {
    backgroundColor: Colors.bgCard,
    borderRadius: Radius.md,
    padding: Spacing.md,
    marginBottom: Spacing.md,
    borderWidth: 1,
    borderColor: Colors.border,
    ...Shadow.card,
  },
  sectionTitle: { ...Typography.h3, marginBottom: Spacing.sm },
  historyRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    paddingVertical: 6,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  historyDate: { fontSize: 12, color: Colors.textSecondary },
  historyStatus: { fontSize: 12, fontWeight: "700" },
  historyHint: {
    fontSize: 11,
    color: Colors.textMuted,
    lineHeight: 16,
    marginTop: Spacing.sm,
  },
  explanation: { fontSize: 15, color: Colors.textSecondary, lineHeight: 22 },
  paramGrid: { gap: 2 },
  stratRow: { flexDirection: "row", alignItems: "center", marginBottom: 8 },
  stratName: { fontSize: 12, color: Colors.textSecondary, width: 130 },
  stratBarContainer: {
    flex: 1,
    height: 6,
    backgroundColor: Colors.bgInput,
    borderRadius: 3,
    marginHorizontal: 8,
  },
  stratBar: { height: 6, borderRadius: 3 },
  stratScore: {
    fontSize: 13,
    fontWeight: "700",
    color: Colors.textPrimary,
    width: 25,
    textAlign: "right",
  },
  dataFreshnessCard: {
    backgroundColor: "rgba(99, 102, 241, 0.08)",
    borderRadius: Radius.md,
    padding: Spacing.md,
    marginBottom: Spacing.md,
    borderWidth: 1,
    borderColor: "rgba(99, 102, 241, 0.2)",
  },
  dataFreshnessTitle: {
    fontSize: 13,
    fontWeight: "700",
    color: "#818CF8",
    marginBottom: 4,
  },
  dataFreshnessText: {
    fontSize: 12,
    color: Colors.textSecondary,
    lineHeight: 18,
  },
  disclaimer: {
    padding: Spacing.md,
    backgroundColor: Colors.bgInput,
    borderRadius: Radius.md,
  },
  disclaimerText: { fontSize: 11, color: Colors.textMuted, lineHeight: 17 },
  buyButton: {
    backgroundColor: Colors.primaryDim,
    borderRadius: Radius.md,
    paddingVertical: 14,
    alignItems: "center",
    marginBottom: Spacing.md,
  },
  buyButtonText: { color: "#FFFFFF", fontWeight: "800", fontSize: 15 },
  modalBackdrop: {
    flex: 1,
    backgroundColor: "rgba(3, 7, 18, 0.75)",
    justifyContent: "center",
    alignItems: "center",
    padding: Spacing.lg,
  },
  modalCard: {
    width: "100%",
    backgroundColor: Colors.bgCard,
    borderRadius: Radius.lg,
    borderWidth: 1,
    borderColor: Colors.border,
    padding: Spacing.lg,
  },
  modalTitle: {
    fontSize: 18,
    fontWeight: "800",
    color: Colors.textPrimary,
    marginBottom: 6,
  },
  modalSub: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: Spacing.md,
    lineHeight: 17,
  },
  inputLabel: { fontSize: 12, color: Colors.textMuted, marginBottom: 4 },
  input: {
    backgroundColor: Colors.bgInput,
    borderRadius: Radius.sm,
    borderWidth: 1,
    borderColor: Colors.border,
    color: Colors.textPrimary,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 15,
    marginBottom: Spacing.sm,
  },
  modalActions: {
    flexDirection: "row",
    gap: Spacing.sm,
    marginTop: Spacing.xs,
  },
  cancelButton: {
    flex: 1,
    backgroundColor: Colors.bgInput,
    borderRadius: Radius.sm,
    paddingVertical: 12,
    alignItems: "center",
  },
  cancelText: { color: Colors.textSecondary, fontWeight: "700" },
  saveButton: {
    flex: 2,
    backgroundColor: Colors.primary,
    borderRadius: Radius.sm,
    paddingVertical: 12,
    alignItems: "center",
  },
  saveText: { color: Colors.textInverse, fontWeight: "800" },
});

const paramStyles = StyleSheet.create({
  row: {
    flexDirection: "row",
    justifyContent: "space-between",
    paddingVertical: 8,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  label: { fontSize: 14, color: Colors.textSecondary },
  value: { fontSize: 14, fontWeight: "600", color: Colors.textPrimary },
});
