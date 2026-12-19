/**
 * Screen 1: Today's Picks — with Buy / Watch / Exit segments.
 * Buy & Watch filter today's signals; Exit shows open positions with their
 * exit plans. List auto-refreshes (fast while market is open) and the header
 * shows when data was last fetched. Cards stay minimal (name + price);
 * full details open on tap.
 */

import React, { useEffect, useState } from "react";
import {
  View,
  Text,
  FlatList,
  StyleSheet,
  RefreshControl,
  ActivityIndicator,
  Pressable,
  AppState,
} from "react-native";
import { useQuery } from "@tanstack/react-query";
import { router } from "expo-router";

import { fetchTodaysPicks, fetchOrders } from "../../services/api";
import { RecommendationCard as RecType, Order } from "../../types";
import { RecommendationCardComponent } from "../../components/cards/RecommendationCard";
import { DisclaimerBanner } from "../../components/ui/DisclaimerBanner";
import { MarketRegimeBadge } from "../../components/ui/MarketRegimeBadge";
import { useAppStore } from "../../store";
import { Colors, Spacing, Typography, Radius } from "../../constants/theme";

type Segment = "ALL" | "BUY" | "WATCH" | "EXIT";

const fmtTime = (iso?: string | null) =>
  iso
    ? new Date(iso).toLocaleString("en-IN", {
        dateStyle: "medium",
        timeStyle: "short",
      })
    : null;

export default function TodaysPicksScreen() {
  const [segment, setSegment] = useState<Segment>("ALL");

  const setCachedPicks = useAppStore((s) => s.setCachedPicks);
  const cachedPicks = useAppStore((s) => s.cachedPicks);

  const picksQuery = useQuery({
    queryKey: ["today-picks"],
    queryFn: fetchTodaysPicks,
    staleTime: 60 * 1000,
    // Auto-refresh every minute in the foreground — new signals appear as
    // scans run and market state stays current.
    refetchInterval: 60 * 1000,
  });
  const { data, isLoading, isError, refetch, isRefetching, dataUpdatedAt } =
    picksQuery;

  const ordersQuery = useQuery({
    queryKey: ["orders"],
    queryFn: () => fetchOrders("OPEN"),
    enabled: segment === "EXIT",
    staleTime: 60 * 1000,
    refetchInterval: segment === "EXIT" ? 60 * 1000 : false,
  });

  // Auto-refresh whenever the app returns to the foreground
  React.useEffect(() => {
    const sub = AppState.addEventListener("change", (state) => {
      if (state === "active") {
        refetch();
        if (segment === "EXIT") ordersQuery.refetch();
      }
    });
    return () => sub.remove();
  }, [refetch, segment, ordersQuery]);

  // Keep offline cache in sync
  React.useEffect(() => {
    if (data?.recommendations) setCachedPicks(data.recommendations);
  }, [data]);

  const picks = data?.recommendations ?? cachedPicks;
  const openOrders = ordersQuery.data ?? [];
  const scannedCount = data?.total_scanned ?? 0;

  const handlePress = useCallbackRecPress();

  const buyPicks = picks.filter((p) => p.signal === "BUY");
  const watchPicks = picks.filter((p) => p.signal === "WATCH");

  const segmentData: Record<Segment, { title: string; count: number }> = {
    ALL: { title: "All recommended signals", count: picks.length },
    BUY: { title: "Buy signals", count: buyPicks.length },
    WATCH: { title: "Watch signals", count: watchPicks.length },
    EXIT: { title: "Exit plans · open positions", count: openOrders.length },
  };

  // Flag stale scans so the timestamp is never silently outdated
  const stale =
    !!data?.last_scan_at &&
    Date.now() - new Date(data.last_scan_at).getTime() > 24 * 60 * 60 * 1000;

  const updatedLabel =
    fmtTime(data?.last_scan_at) ??
    (dataUpdatedAt ? fmtTime(new Date(dataUpdatedAt).toISOString()) : null);

  const renderHeader = () => (
    <View style={styles.headerContainer}>
      <View style={styles.titleRow}>
        <Text style={styles.title}>Today's Picks</Text>
        {data?.market_regime && (
          <MarketRegimeBadge regime={data.market_regime} />
        )}
      </View>
      <Text style={styles.subtitle}>
        {data
          ? `${data.market_status_label || ""}${data.market_open ? "" : ""}`
          : "Loading market data..."}
      </Text>
      {updatedLabel && (
        <Text style={styles.updatedLabel}>
          Data as of {updatedLabel}
          {stale ? " — awaiting next market scan" : ""}
        </Text>
      )}
      {segmentData[segment].count > 0 && (
        <Text style={styles.segmentNote}>
          {segment === "EXIT"
            ? `${segmentData.EXIT.count} tracked position(s) — tap a plan for its signal details`
            : `${segmentData[segment].count} signal(s) from ${data?.total_scanned ?? "—"} stocks scanned`}
        </Text>
      )}
      {/* Segment selector: Buy | Watch | Exit */}
      <View style={styles.segmentRow}>
        {(["ALL", "BUY", "WATCH", "EXIT"] as Segment[]).map((s) => (
          <Pressable
            key={s}
            style={[
              styles.segmentChip,
              segment === s && styles.segmentChipActive,
            ]}
            onPress={() => setSegment(s)}
          >
            <Text
              style={[
                styles.segmentText,
                segment === s && styles.segmentTextActive,
              ]}
            >
              {s === "ALL"
                ? "All"
                : s === "EXIT"
                  ? "Exit"
                  : s.charAt(0) + s.slice(1).toLowerCase()}
            </Text>
          </Pressable>
        ))}
      </View>
      <DisclaimerBanner />
    </View>
  );

  if (isLoading && picks.length === 0 && segment !== "EXIT") {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color={Colors.primary} />
        <Text style={styles.loadingText}>
          Scanning {scannedCount || 175} stocks...
        </Text>
      </View>
    );
  }

  if (isError && picks.length === 0 && segment !== "EXIT") {
    return (
      <View style={styles.errorContainer}>
        <Text style={styles.errorIcon}>📡</Text>
        <Text style={styles.errorTitle}>Backend not reachable</Text>
        <Text style={styles.errorText}>
          Check your internet connection and retry — the server is hosted on
          Railway.
        </Text>
        <Pressable style={styles.retryButton} onPress={() => refetch()}>
          <Text style={styles.retryText}>Retry</Text>
        </Pressable>
      </View>
    );
  }

  const listData =
    segment === "BUY" ? buyPicks : segment === "WATCH" ? watchPicks : picks; // ALL — every recommended signal

  return (
    <View style={styles.container}>
      <FlatList
        data={segment === "EXIT" ? openOrders : listData}
        keyExtractor={(item: any) => item.id.toString()}
        renderItem={({ item }) =>
          segment === "EXIT" ? (
            <ExitPlanCard
              order={item as Order}
              onPress={
                item.recommendation_id
                  ? () =>
                      router.push(`/recommendation/${item.recommendation_id}`)
                  : undefined
              }
            />
          ) : (
            <RecommendationCardComponent
              recommendation={item as RecType}
              onPress={() => handlePress(item.id)}
            />
          )
        }
        ListHeaderComponent={renderHeader}
        ListEmptyComponent={
          <SegmentEmpty segment={segment} onRefresh={refetch} />
        }
        contentContainerStyle={styles.listContent}
        refreshControl={
          <RefreshControl
            refreshing={isRefetching || ordersQuery.isRefetching}
            onRefresh={() => {
              refetch();
              if (segment === "EXIT") ordersQuery.refetch();
            }}
            tintColor={Colors.primary}
            colors={[Colors.primary]}
          />
        }
        showsVerticalScrollIndicator={false}
      />
    </View>
  );
}

function useCallbackRecPress() {
  return React.useCallback((id: number) => {
    router.push(`/recommendation/${id}`);
  }, []);
}

function SegmentEmpty({
  segment,
  onRefresh,
}: {
  segment: Segment;
  onRefresh: () => void;
}) {
  const copy: Record<Segment, { icon: string; title: string; body: string }> = {
    ALL: {
      icon: "🎯",
      title: "No recommended signals yet",
      body: "Signals appear here as market scans run. Use the Buy / Watch segments to narrow the view, and Exit for your open positions' exit plans.",
    },
    BUY: {
      icon: "🎯",
      title: "No BUY signals right now",
      body: "The scanner only issues BUY above a strict score bar. Signals refresh automatically — this list fills as new stocks clear the criteria.",
    },
    WATCH: {
      icon: "👀",
      title: "No WATCH signals right now",
      body: "Watch-level setups appear here as scans run during market hours.",
    },
    EXIT: {
      icon: "🧾",
      title: "No open positions",
      body: 'Open a signal, tap "Mark as Bought", or add any stock you hold from the Positions tab — its exit plan will show here.',
    },
  };
  const c = copy[segment];
  return (
    <View style={styles.emptyBox}>
      <Text style={styles.emptyIcon}>{c.icon}</Text>
      <Text style={styles.emptyTitle}>{c.title}</Text>
      <Text style={styles.emptyText}>{c.body}</Text>
      <Pressable style={styles.retryButton} onPress={onRefresh}>
        <Text style={styles.retryText}>Refresh</Text>
      </Pressable>
    </View>
  );
}

function ExitPlanCard({
  order,
  onPress,
}: {
  order: Order;
  onPress?: () => void;
}) {
  const live = order.current_price;
  const pnl = order.unrealized_pnl;
  const pnlPct = order.unrealized_pnl_pct;
  const pnlColor =
    pnl == null ? Colors.textMuted : pnl >= 0 ? Colors.profit : Colors.loss;

  let status = "Hold — monitor";
  let statusColor = Colors.watch;
  if (live != null && order.stop_loss != null && live <= order.stop_loss) {
    status = "Exit — stop breached";
    statusColor = Colors.loss;
  } else if (live != null && order.target2 != null && live >= order.target2) {
    status = "Exit — target reached";
    statusColor = Colors.profit;
  } else if (live != null && order.target1 != null && live >= order.target1) {
    status = "Book partial — T1 hit";
    statusColor = Colors.profit;
  }

  return (
    <Pressable
      style={({ pressed }) => [styles.card, pressed && { opacity: 0.85 }]}
      onPress={onPress}
      disabled={!onPress}
    >
      <View style={styles.cardTop}>
        <View style={{ flex: 1 }}>
          <Text style={styles.symbol}>{order.symbol}</Text>
          <Text style={styles.sub}>
            {order.quantity} @ ₹{order.buy_price}
            {order.signal ? ` · ${order.signal}` : " · manual"}
          </Text>
        </View>
        <View style={{ alignItems: "flex-end" }}>
          <Text style={[styles.pnl, { color: pnlColor }]}>
            {pnl == null
              ? "—"
              : `${pnl >= 0 ? "+" : "−"}₹${Math.abs(pnl).toFixed(0)}`}
          </Text>
          <Text style={[styles.sub, { color: pnlColor }]}>
            {pnlPct == null
              ? live != null
                ? `live ₹${live}`
                : "price n/a"
              : `${pnlPct >= 0 ? "+" : ""}${pnlPct.toFixed(2)}%`}
          </Text>
        </View>
      </View>

      {(order.stop_loss != null || order.target1 != null) && (
        <View style={styles.planRow}>
          {order.stop_loss != null && (
            <PlanChip label="Stop" value={`₹${order.stop_loss}`} tone="loss" />
          )}
          {order.target1 != null && (
            <PlanChip
              label="Partial"
              value={`₹${order.target1}`}
              tone="profit"
            />
          )}
          {order.target2 != null && (
            <PlanChip
              label="Full exit"
              value={`₹${order.target2}`}
              tone="profit"
            />
          )}
          {order.suggested_holding_days != null && (
            <PlanChip
              label="Horizon"
              value={`${order.suggested_holding_days}d`}
              tone="neutral"
            />
          )}
        </View>
      )}

      <View style={styles.statusRow}>
        <Text style={[styles.statusText, { color: statusColor }]}>
          {status}
        </Text>
        <Text style={styles.sinceText}>
          Since{" "}
          {new Date(order.bought_at).toLocaleDateString("en-IN", {
            day: "2-digit",
            month: "short",
          })}
        </Text>
      </View>
    </Pressable>
  );
}

function PlanChip({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: "profit" | "loss" | "neutral";
}) {
  const color =
    tone === "profit"
      ? Colors.profit
      : tone === "loss"
        ? Colors.loss
        : Colors.textSecondary;
  return (
    <View style={styles.planChip}>
      <Text style={styles.planChipLabel}>{label}</Text>
      <Text style={[styles.planChipValue, { color }]}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.bg },
  headerContainer: { paddingTop: Spacing.md },
  titleRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: Spacing.md,
    marginBottom: 4,
  },
  title: { ...Typography.h1 },
  subtitle: {
    ...Typography.bodySmall,
    paddingHorizontal: Spacing.md,
  },
  updatedLabel: {
    fontSize: 11,
    color: Colors.textMuted,
    paddingHorizontal: Spacing.md,
    marginTop: 2,
  },
  segmentNote: {
    fontSize: 11,
    color: Colors.textSecondary,
    paddingHorizontal: Spacing.md,
    marginTop: 4,
    marginBottom: 6,
  },
  segmentRow: {
    flexDirection: "row",
    gap: Spacing.sm,
    paddingHorizontal: Spacing.md,
    marginBottom: Spacing.sm,
  },
  segmentChip: {
    flex: 1,
    backgroundColor: Colors.bgCard,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: Radius.full,
    paddingVertical: 8,
    alignItems: "center",
  },
  segmentChipActive: {
    backgroundColor: Colors.primaryDim,
    borderColor: Colors.primary,
  },
  segmentText: { fontSize: 13, fontWeight: "700", color: Colors.textSecondary },
  segmentTextActive: { color: "#FFFFFF" },
  listContent: { paddingHorizontal: Spacing.md, paddingBottom: Spacing.xxl },
  loadingContainer: {
    flex: 1,
    justifyContent: "center",
    alignItems: "center",
    backgroundColor: Colors.bg,
  },
  loadingText: { ...Typography.bodySmall, marginTop: Spacing.md },
  errorContainer: {
    flex: 1,
    justifyContent: "center",
    alignItems: "center",
    padding: Spacing.xl,
    backgroundColor: Colors.bg,
  },
  errorIcon: { fontSize: 48, marginBottom: Spacing.md },
  errorTitle: { ...Typography.h3, marginBottom: Spacing.sm },
  errorText: {
    ...Typography.bodySmall,
    textAlign: "center",
    marginBottom: Spacing.lg,
  },
  retryButton: {
    backgroundColor: Colors.primary,
    paddingHorizontal: Spacing.xl,
    paddingVertical: Spacing.sm,
    borderRadius: 8,
    marginTop: Spacing.md,
  },
  retryText: { color: Colors.textInverse, fontWeight: "700", fontSize: 15 },
  emptyBox: {
    backgroundColor: Colors.bgCard,
    borderRadius: Radius.md,
    borderWidth: 1,
    borderColor: Colors.border,
    padding: Spacing.lg,
    alignItems: "center",
    marginTop: Spacing.sm,
  },
  emptyIcon: { fontSize: 44, marginBottom: Spacing.sm },
  emptyTitle: { ...Typography.h3, marginBottom: Spacing.xs },
  emptyText: {
    ...Typography.bodySmall,
    textAlign: "center",
    lineHeight: 19,
    maxWidth: 280,
  },
  card: {
    backgroundColor: Colors.bgCard,
    borderRadius: Radius.md,
    borderWidth: 1,
    borderColor: Colors.border,
    padding: Spacing.md,
    marginBottom: Spacing.sm,
  },
  cardTop: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
  },
  symbol: { fontSize: 18, fontWeight: "800", color: Colors.textPrimary },
  sub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  pnl: { fontSize: 18, fontWeight: "800", color: Colors.textPrimary },
  planRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    marginTop: Spacing.sm,
  },
  planChip: {
    backgroundColor: Colors.bgInput,
    borderRadius: Radius.sm,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  planChipLabel: {
    fontSize: 10,
    color: Colors.textMuted,
    textTransform: "uppercase",
  },
  planChipValue: { fontSize: 13, fontWeight: "700", marginTop: 1 },
  statusRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    marginTop: Spacing.sm,
  },
  statusText: { fontSize: 13, fontWeight: "700" },
  sinceText: { fontSize: 11, color: Colors.textMuted },
});
