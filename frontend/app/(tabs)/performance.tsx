/**
 * Screen 3: Performance
 * Total simulated P&L, win rate, drawdown, strategy performance.
 * Includes all losing trades — no cherry-picking.
 */

import React, { useEffect } from "react";
import {
  View,
  Text,
  ScrollView,
  StyleSheet,
  RefreshControl,
  ActivityIndicator,
  AppState,
} from "react-native";
import { useQuery } from "@tanstack/react-query";

import { fetchPerformanceSummary } from "../../services/api";
import { StrategyPerformance } from "../../types";
import {
  Colors,
  Spacing,
  Typography,
  Radius,
  Shadow,
} from "../../constants/theme";

const pnlColor = (v: number | null | undefined) =>
  v == null ? Colors.textMuted : v >= 0 ? Colors.profit : Colors.loss;

export default function PerformanceScreen() {
  const { data, isLoading, isError, refetch, isRefetching } = useQuery({
    queryKey: ["performance"],
    queryFn: fetchPerformanceSummary,
    staleTime: 5 * 60 * 1000,
    refetchInterval: 5 * 60 * 1000,
  });

  // Auto-refresh whenever the app returns to the foreground
  useEffect(() => {
    const sub = AppState.addEventListener("change", (state) => {
      if (state === "active") refetch();
    });
    return () => sub.remove();
  }, [refetch]);

  if (isLoading) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color={Colors.primary} />
        <Text style={styles.errorText}>Loading performance data...</Text>
      </View>
    );
  }

  if (isError || !data) {
    return (
      <View style={styles.loadingContainer}>
        <Text style={{ fontSize: 48, marginBottom: 16 }}>📊</Text>
        <Text
          style={[
            styles.errorText,
            { fontWeight: "700", fontSize: 16, marginBottom: 8 },
          ]}
        >
          No performance data yet
        </Text>
        <Text
          style={[styles.errorText, { textAlign: "center", maxWidth: 260 }]}
        >
          Performance stats appear after the first market scan completes on
          Monday 9:30 AM IST.
        </Text>
      </View>
    );
  }

  const isProfit = data.expectancy_pct >= 0;

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={styles.content}
      refreshControl={
        <RefreshControl
          refreshing={isRefetching}
          onRefresh={refetch}
          tintColor={Colors.primary}
        />
      }
      showsVerticalScrollIndicator={false}
    >
      <Text style={styles.title}>Performance</Text>
      {data.as_of && (
        <Text style={styles.asOfLabel}>
          Updated{" "}
          {new Date(data.as_of).toLocaleString("en-IN", {
            dateStyle: "medium",
            timeStyle: "short",
          })}
        </Text>
      )}
      <Text style={styles.disclaimer}>{data.disclaimer}</Text>

      {/* Portfolio — the user's actual trades */}
      {(data.orders_open ?? 0) + (data.orders_closed ?? 0) > 0 && (
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Your Portfolio</Text>
          <View style={styles.overviewGrid}>
            <MetricCard
              label="Realized P&L"
              value={`${(data.orders_realized_pnl ?? 0) >= 0 ? "+" : "−"}₹${Math.abs(data.orders_realized_pnl ?? 0).toFixed(0)}`}
              color={pnlColor(data.orders_realized_pnl ?? 0)}
              sub={`${data.orders_closed ?? 0} closed trades`}
            />
            <MetricCard
              label="Unrealized P&L"
              value={
                data.orders_unrealized_pnl == null
                  ? "—"
                  : `${data.orders_unrealized_pnl >= 0 ? "+" : "−"}₹${Math.abs(data.orders_unrealized_pnl).toFixed(0)}`
              }
              color={pnlColor(data.orders_unrealized_pnl ?? 0)}
              sub="open positions"
            />
            <MetricCard
              label="Invested"
              value={`₹${(data.orders_invested_value ?? 0).toFixed(0)}`}
              color={Colors.textPrimary}
              sub={`${data.orders_open ?? 0} open positions`}
            />
            <MetricCard
              label="Overall P&L"
              value={`${(data.orders_realized_pnl ?? 0) + (data.orders_unrealized_pnl ?? 0) >= 0 ? "+" : "−"}₹${Math.abs(
                (data.orders_realized_pnl ?? 0) +
                  (data.orders_unrealized_pnl ?? 0),
              ).toFixed(0)}`}
              color={pnlColor(
                (data.orders_realized_pnl ?? 0) +
                  (data.orders_unrealized_pnl ?? 0),
              )}
              sub="realized + unrealized"
            />
          </View>
        </View>
      )}

      {/* Overview Cards */}
      <View style={styles.overviewGrid}>
        <MetricCard
          label="Win Rate"
          value={`${data.win_rate_pct.toFixed(1)}%`}
          color={data.win_rate_pct >= 50 ? Colors.profit : Colors.loss}
          sub={`${data.closed} closed trades`}
        />
        <MetricCard
          label="Expectancy"
          value={`${data.expectancy_pct >= 0 ? "+" : ""}${data.expectancy_pct.toFixed(2)}%`}
          color={isProfit ? Colors.profit : Colors.loss}
          sub="per trade avg"
        />
        <MetricCard
          label="Avg Profit"
          value={`+${data.avg_profit_pct.toFixed(2)}%`}
          color={Colors.profit}
        />
        <MetricCard
          label="Avg Loss"
          value={`${data.avg_loss_pct.toFixed(2)}%`}
          color={Colors.loss}
        />
        <MetricCard
          label="Max Drawdown"
          value={`${data.max_drawdown_pct.toFixed(2)}%`}
          color={Colors.loss}
        />
        <MetricCard
          label="Best Trade"
          value={`+${data.best_trade_pct.toFixed(2)}%`}
          color={Colors.profit}
        />
      </View>

      {/* Summary Row */}
      <View style={styles.summaryRow}>
        <SummaryPill
          label="Total Signals"
          value={data.total_recommendations.toString()}
        />
        <SummaryPill label="Active" value={data.active.toString()} />
        <SummaryPill
          label="Avg Hold"
          value={
            data.avg_holding_days ? `${data.avg_holding_days.toFixed(0)}d` : "—"
          }
        />
      </View>

      {/* Strategy Performance */}
      {data.strategy_performance.length > 0 && (
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Strategy Performance</Text>
          <Text style={styles.sectionSubtitle}>
            Weights are updated nightly by the self-learning engine. All losing
            trades are included.
          </Text>
          {data.strategy_performance.map((s) => (
            <StrategyRow key={s.name} strategy={s} />
          ))}
        </View>
      )}

      {/* Empty state */}
      {data.closed === 0 && (
        <View style={styles.emptySection}>
          <Text style={styles.emptyIcon}>📊</Text>
          <Text style={styles.emptyTitle}>No closed trades yet</Text>
          <Text style={styles.emptyText}>
            Performance stats will appear once recommendations close (hit
            target, stop-loss, or expire). Run a scan and check back tomorrow.
          </Text>
        </View>
      )}
    </ScrollView>
  );
}

function MetricCard({
  label,
  value,
  color,
  sub,
}: {
  label: string;
  value: string;
  color: string;
  sub?: string;
}) {
  return (
    <View style={metricStyles.card}>
      <Text style={metricStyles.label}>{label}</Text>
      <Text style={[metricStyles.value, { color }]}>{value}</Text>
      {sub && <Text style={metricStyles.sub}>{sub}</Text>}
    </View>
  );
}

function SummaryPill({ label, value }: { label: string; value: string }) {
  return (
    <View style={metricStyles.pill}>
      <Text style={metricStyles.pillLabel}>{label}</Text>
      <Text style={metricStyles.pillValue}>{value}</Text>
    </View>
  );
}

function StrategyRow({ strategy: s }: { strategy: StrategyPerformance }) {
  const isGood = s.win_rate >= 50;
  return (
    <View style={stratStyles.row}>
      <View style={stratStyles.left}>
        <Text style={stratStyles.name}>{s.name.replace(/_/g, " ")}</Text>
        <Text style={stratStyles.signals}>{s.total_signals} signals</Text>
      </View>
      <View style={stratStyles.right}>
        <Text
          style={[
            stratStyles.winRate,
            { color: isGood ? Colors.profit : Colors.loss },
          ]}
        >
          {s.win_rate.toFixed(1)}% WR
        </Text>
        <Text
          style={[
            stratStyles.pnl,
            { color: s.avg_pnl >= 0 ? Colors.profit : Colors.loss },
          ]}
        >
          {s.avg_pnl >= 0 ? "+" : ""}
          {s.avg_pnl.toFixed(2)}% avg
        </Text>
      </View>
      <View style={stratStyles.weightContainer}>
        <Text style={stratStyles.weightLabel}>Weight</Text>
        <View style={stratStyles.weightBar}>
          <View
            style={[
              stratStyles.weightFill,
              {
                width: `${Math.min((s.weight / 2.0) * 100, 100)}%`,
                backgroundColor: isGood ? Colors.profit : Colors.watch,
              },
            ]}
          />
        </View>
        <Text style={stratStyles.weightValue}>{s.weight.toFixed(2)}x</Text>
      </View>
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
  title: { ...Typography.h1, marginBottom: Spacing.xs },
  asOfLabel: {
    fontSize: 11,
    color: Colors.textMuted,
    marginBottom: Spacing.sm,
  },
  disclaimer: {
    fontSize: 11,
    color: Colors.textMuted,
    lineHeight: 16,
    marginBottom: Spacing.md,
    backgroundColor: Colors.bgInput,
    padding: Spacing.sm,
    borderRadius: Radius.sm,
  },
  overviewGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 10,
    marginBottom: Spacing.md,
  },
  summaryRow: {
    flexDirection: "row",
    gap: 10,
    marginBottom: Spacing.md,
  },
  section: { marginBottom: Spacing.lg },
  sectionTitle: { ...Typography.h3, marginBottom: 4 },
  sectionSubtitle: {
    fontSize: 12,
    color: Colors.textMuted,
    marginBottom: Spacing.sm,
    lineHeight: 17,
  },
  emptySection: { alignItems: "center", paddingTop: Spacing.xl },
  emptyIcon: { fontSize: 48, marginBottom: Spacing.md },
  emptyTitle: { ...Typography.h3, marginBottom: Spacing.sm },
  emptyText: {
    ...Typography.bodySmall,
    textAlign: "center",
    lineHeight: 20,
    maxWidth: 280,
  },
  errorText: { ...Typography.bodySmall },
});

const metricStyles = StyleSheet.create({
  card: {
    width: "48%",
    backgroundColor: Colors.bgCard,
    borderRadius: Radius.md,
    padding: Spacing.md,
    borderWidth: 1,
    borderColor: Colors.border,
    ...Shadow.card,
  },
  label: { fontSize: 12, color: Colors.textMuted, marginBottom: 4 },
  value: { fontSize: 22, fontWeight: "700" },
  sub: { fontSize: 11, color: Colors.textMuted, marginTop: 2 },
  pill: {
    flex: 1,
    backgroundColor: Colors.bgCard,
    borderRadius: Radius.md,
    padding: Spacing.sm,
    alignItems: "center",
    borderWidth: 1,
    borderColor: Colors.border,
  },
  pillLabel: { fontSize: 11, color: Colors.textMuted },
  pillValue: {
    fontSize: 16,
    fontWeight: "700",
    color: Colors.textPrimary,
    marginTop: 2,
  },
});

const stratStyles = StyleSheet.create({
  row: {
    backgroundColor: Colors.bgCard,
    borderRadius: Radius.md,
    padding: Spacing.sm,
    marginBottom: 8,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  left: {
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 4,
  },
  right: {
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 6,
  },
  name: { fontSize: 14, fontWeight: "600", color: Colors.textPrimary },
  signals: { fontSize: 12, color: Colors.textMuted },
  winRate: { fontSize: 14, fontWeight: "700" },
  pnl: { fontSize: 14, fontWeight: "600" },
  weightContainer: { flexDirection: "row", alignItems: "center", gap: 8 },
  weightLabel: { fontSize: 11, color: Colors.textMuted, width: 40 },
  weightBar: {
    flex: 1,
    height: 4,
    backgroundColor: Colors.bgInput,
    borderRadius: 2,
  },
  weightFill: { height: 4, borderRadius: 2 },
  weightValue: {
    fontSize: 12,
    color: Colors.textSecondary,
    width: 35,
    textAlign: "right",
  },
});
