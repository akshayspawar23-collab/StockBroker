/**
 * Screen: My Positions
 * Orders the user marked as bought, with live unrealized P&L for open
 * positions and realized P&L for closed ones. Sell closes at live price.
 */

import React from "react";
import {
  View,
  Text,
  FlatList,
  StyleSheet,
  RefreshControl,
  ActivityIndicator,
  Pressable,
  Alert,
} from "react-native";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";

import { fetchOrders, sellOrder } from "../../services/api";
import { Order } from "../../types";
import {
  Colors,
  Spacing,
  Typography,
  Radius,
  Shadow,
} from "../../constants/theme";

const fmt = (n: number | null | undefined, digits = 2) =>
  n == null
    ? "—"
    : n.toLocaleString("en-IN", { maximumFractionDigits: digits });

const pnlColor = (v: number | null | undefined) =>
  v == null ? Colors.textMuted : v >= 0 ? Colors.profit : Colors.loss;

function OrderRow({
  order,
  onSell,
}: {
  order: Order;
  onSell: (o: Order) => void;
}) {
  const isOpen = order.status === "OPEN";
  const pnl = isOpen ? order.unrealized_pnl : order.realized_pnl;
  const pnlPct = isOpen ? order.unrealized_pnl_pct : order.realized_pnl_pct;
  const live = isOpen ? order.current_price : order.sell_price;

  return (
    <View style={styles.card}>
      <View style={styles.cardTop}>
        <View style={styles.cardLeft}>
          <Text style={styles.symbol}>{order.symbol}</Text>
          <Text style={styles.sub}>
            {order.quantity} @ ₹{fmt(order.buy_price)}
            {order.signal ? ` · ${order.signal}` : ""}
          </Text>
        </View>
        <View style={styles.cardRight}>
          <Text style={[styles.pnl, { color: pnlColor(pnl) }]}>
            {pnl == null
              ? "—"
              : `${pnl >= 0 ? "+" : "−"}₹${fmt(Math.abs(pnl))}`}
          </Text>
          <Text style={[styles.pnlPct, { color: pnlColor(pnlPct) }]}>
            {pnlPct == null
              ? "price n/a"
              : `${pnlPct >= 0 ? "+" : ""}${pnlPct.toFixed(2)}%`}
          </Text>
        </View>
      </View>

      <View style={styles.metaRow}>
        <Text style={styles.meta}>
          {isOpen ? `Live ₹${fmt(live)}` : `Sold ₹${fmt(live)}`}
        </Text>
        {isOpen && order.stop_loss != null && (
          <Text style={[styles.meta, { color: Colors.loss }]}>
            SL ₹{fmt(order.stop_loss)}
          </Text>
        )}
        {isOpen && order.target2 != null && (
          <Text style={[styles.meta, { color: Colors.profit }]}>
            T2 ₹{fmt(order.target2)}
          </Text>
        )}
        <Text style={styles.meta}>
          {isOpen
            ? "OPEN"
            : order.close_reason === "EXIT_SIGNAL"
              ? "AUTO-CLOSED"
              : "CLOSED"}
        </Text>
      </View>

      {isOpen && (
        <Pressable style={styles.sellButton} onPress={() => onSell(order)}>
          <Text style={styles.sellText}>Sell at live price</Text>
        </Pressable>
      )}
    </View>
  );
}

export default function PositionsScreen() {
  const queryClient = useQueryClient();

  const { data, isLoading, isError, refetch, isRefetching } = useQuery({
    queryKey: ["orders"],
    queryFn: () => fetchOrders(),
    staleTime: 60 * 1000,
  });

  const sellMutation = useMutation({
    mutationFn: (order: Order) => sellOrder(order.id, {}),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["orders"] }),
    onError: (e: Error) => Alert.alert("Sell failed", e.message),
  });

  const confirmSell = (order: Order) => {
    Alert.alert(
      `Sell ${order.symbol}`,
      `Close ${order.quantity} share(s) bought at ₹${fmt(order.buy_price)} at the current live price?`,
      [
        { text: "Cancel", style: "cancel" },
        {
          text: "Sell",
          style: "destructive",
          onPress: () => sellMutation.mutate(order),
        },
      ],
    );
  };

  const orders = data ?? [];
  const open = orders.filter((o) => o.status === "OPEN");
  const closed = orders.filter((o) => o.status === "CLOSED");

  const totalRealized = closed.reduce((s, o) => s + (o.realized_pnl ?? 0), 0);
  const totalUnrealized = open.reduce((s, o) => s + (o.unrealized_pnl ?? 0), 0);

  if (isLoading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color={Colors.primary} />
      </View>
    );
  }

  if (isError) {
    return (
      <View style={styles.center}>
        <Text style={styles.emptyTitle}>Could not load positions</Text>
        <Pressable style={styles.sellButton} onPress={() => refetch()}>
          <Text style={styles.sellText}>Retry</Text>
        </Pressable>
      </View>
    );
  }

  return (
    <FlatList
      style={styles.container}
      data={[...open, ...closed]}
      keyExtractor={(item) => item.id.toString()}
      renderItem={({ item }) => <OrderRow order={item} onSell={confirmSell} />}
      ListHeaderComponent={
        <View style={styles.header}>
          <Text style={styles.title}>My Positions</Text>
          {orders.length > 0 ? (
            <View style={styles.summaryRow}>
              <View style={styles.summaryBox}>
                <Text style={styles.summaryLabel}>Open positions</Text>
                <Text style={styles.summaryValue}>{open.length}</Text>
              </View>
              <View style={styles.summaryBox}>
                <Text style={styles.summaryLabel}>Unrealized</Text>
                <Text
                  style={[
                    styles.summaryValue,
                    { color: pnlColor(totalUnrealized) },
                  ]}
                >
                  {totalUnrealized === 0 && open.length === 0
                    ? "—"
                    : `${totalUnrealized >= 0 ? "+" : "−"}₹${fmt(Math.abs(totalUnrealized))}`}
                </Text>
              </View>
              <View style={styles.summaryBox}>
                <Text style={styles.summaryLabel}>Realized</Text>
                <Text
                  style={[
                    styles.summaryValue,
                    { color: pnlColor(totalRealized) },
                  ]}
                >
                  {closed.length === 0
                    ? "—"
                    : `${totalRealized >= 0 ? "+" : "−"}₹${fmt(Math.abs(totalRealized))}`}
                </Text>
              </View>
            </View>
          ) : null}
          {orders.length === 0 && (
            <View style={styles.emptyBox}>
              <Text style={styles.emptyIcon}>🧾</Text>
              <Text style={styles.emptyTitle}>No positions yet</Text>
              <Text style={styles.emptyText}>
                Open a signal from Today's Picks or Signals, tap "Mark as
                Bought", and enter your purchase price and quantity. It will be
                tracked here with live P&L and sell suggestions.
              </Text>
            </View>
          )}
        </View>
      }
      contentContainerStyle={styles.listContent}
      refreshControl={
        <RefreshControl
          refreshing={isRefetching}
          onRefresh={refetch}
          tintColor={Colors.primary}
          colors={[Colors.primary]}
        />
      }
      showsVerticalScrollIndicator={false}
    />
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.bg },
  center: {
    flex: 1,
    justifyContent: "center",
    alignItems: "center",
    backgroundColor: Colors.bg,
  },
  listContent: { padding: Spacing.md, paddingBottom: Spacing.xxl },
  header: { marginBottom: Spacing.md },
  title: { ...Typography.h1, marginBottom: Spacing.sm },
  summaryRow: {
    flexDirection: "row",
    gap: Spacing.sm,
    marginBottom: Spacing.md,
  },
  summaryBox: {
    flex: 1,
    backgroundColor: Colors.bgCard,
    borderRadius: Radius.md,
    borderWidth: 1,
    borderColor: Colors.border,
    padding: Spacing.sm,
    alignItems: "center",
  },
  summaryLabel: { fontSize: 11, color: Colors.textMuted, marginBottom: 2 },
  summaryValue: { fontSize: 15, fontWeight: "700", color: Colors.textPrimary },
  emptyBox: {
    backgroundColor: Colors.bgCard,
    borderRadius: Radius.md,
    borderWidth: 1,
    borderColor: Colors.border,
    padding: Spacing.lg,
    alignItems: "center",
    ...Shadow.card,
  },
  emptyIcon: { fontSize: 44, marginBottom: Spacing.sm },
  emptyTitle: { ...Typography.h3, marginBottom: Spacing.xs },
  emptyText: { ...Typography.bodySmall, textAlign: "center", lineHeight: 19 },
  card: {
    backgroundColor: Colors.bgCard,
    borderRadius: Radius.md,
    borderWidth: 1,
    borderColor: Colors.border,
    padding: Spacing.md,
    marginBottom: Spacing.sm,
    ...Shadow.card,
  },
  cardTop: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
  },
  cardLeft: { flex: 1 },
  cardRight: { alignItems: "flex-end" },
  symbol: { fontSize: 18, fontWeight: "800", color: Colors.textPrimary },
  sub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  pnl: { fontSize: 18, fontWeight: "800", color: Colors.textPrimary },
  pnlPct: {
    fontSize: 12,
    fontWeight: "600",
    marginTop: 2,
    color: Colors.textSecondary,
  },
  metaRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    marginTop: Spacing.sm,
    marginBottom: Spacing.xs,
  },
  meta: { fontSize: 12, color: Colors.textMuted },
  sellButton: {
    backgroundColor: Colors.exit,
    borderRadius: Radius.sm,
    paddingVertical: 8,
    alignItems: "center",
    marginTop: Spacing.xs,
  },
  sellText: { color: "#FFFFFF", fontWeight: "700", fontSize: 14 },
});
