/**
 * Screen: My Positions
 * User's actual portfolio: open positions with live P&L and explicit exit
 * strategy, closed positions with realized P&L, manual "Add position" entry,
 * partial/full sell (live price or explicit), and portfolio totals.
 * Shows when data was last refreshed.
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
  Modal,
  TextInput,
  Alert,
  AppState,
} from "react-native";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { router } from "expo-router";

import {
  fetchOrders,
  sellOrder,
  createOrder,
  updateOrder,
  deleteOrder,
} from "../../services/api";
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

function exitStatus(order: Order): { text: string; color: string } {
  const live = order.current_price;
  if (live == null)
    return { text: "Awaiting price refresh", color: Colors.textMuted };
  if (order.stop_loss != null && live <= order.stop_loss)
    return { text: "Exit now — stop breached", color: Colors.loss };
  if (order.target2 != null && live >= order.target2)
    return { text: "Exit now — full target reached", color: Colors.profit };
  if (order.target1 != null && live >= order.target1)
    return { text: "Book partial profit — Target 1 hit", color: Colors.profit };
  return { text: "Hold — plan intact", color: Colors.watch };
}

function OrderRow({
  order,
  onSell,
  onEdit,
  onDelete,
}: {
  order: Order;
  onSell: (o: Order) => void;
  onEdit: (o: Order) => void;
  onDelete: (o: Order) => void;
}) {
  const isOpen = order.status === "OPEN";
  const pnl = isOpen ? order.unrealized_pnl : order.realized_pnl;
  const pnlPct = isOpen ? order.unrealized_pnl_pct : order.realized_pnl_pct;
  const live = isOpen ? order.current_price : order.sell_price;
  const status = isOpen ? exitStatus(order) : null;

  return (
    <View style={styles.card}>
      <View style={styles.cardTop}>
        <View style={styles.cardLeft}>
          <Text style={styles.symbol}>{order.symbol}</Text>
          <Text style={styles.sub}>
            {order.quantity} @ ₹{fmt(order.buy_price)}
            {order.signal ? ` · ${order.signal}` : " · manual"}
          </Text>
        </View>
        <View style={styles.cardRight}>
          <Text style={[styles.pnl, { color: pnlColor(pnl) }]}>
            {pnl == null
              ? "—"
              : `${pnl >= 0 ? "+" : "−"}₹${fmt(Math.abs(pnl), 0)}`}
          </Text>
          <Text style={[styles.pnlPct, { color: pnlColor(pnlPct) }]}>
            {pnlPct == null
              ? "price n/a"
              : `${pnlPct >= 0 ? "+" : ""}${pnlPct.toFixed(2)}%`}
          </Text>
        </View>
      </View>

      {/* Explicit exit strategy */}
      <View style={styles.planBox}>
        <Text style={styles.planTitle}>
          {isOpen ? "Exit strategy" : "Closed"}
        </Text>
        {isOpen ? (
          <>
            <Text style={styles.planText}>
              Stop ₹{fmt(order.stop_loss)} · Partial ₹{fmt(order.target1)} ·
              Full ₹{fmt(order.target2)}
              {order.suggested_holding_days != null
                ? ` · horizon ${order.suggested_holding_days}d`
                : ""}
            </Text>
            <Text style={[styles.planStatus, { color: status!.color }]}>
              {status!.text} {live != null ? `(live ₹${fmt(live)})` : ""}
            </Text>
          </>
        ) : (
          <Text style={styles.planText}>
            Sold ₹{fmt(live)} · realized ₹{fmt(order.realized_pnl)} (
            {order.realized_pnl_pct?.toFixed(2) ?? "—"}%)
            {order.close_reason === "EXIT_SIGNAL"
              ? " · auto-closed by engine"
              : ""}
          </Text>
        )}
      </View>

      {isOpen && (
        <View style={styles.actionsRow}>
          <Pressable style={styles.actionSell} onPress={() => onSell(order)}>
            <Text style={styles.actionTextSell}>Sell</Text>
          </Pressable>
          <Pressable style={styles.actionBtn} onPress={() => onEdit(order)}>
            <Text style={styles.actionText}>Edit</Text>
          </Pressable>
        </View>
      )}
      <Pressable style={styles.deleteBtn} onPress={() => onDelete(order)}>
        <Text style={styles.deleteText}>Delete record</Text>
      </Pressable>
    </View>
  );
}

export default function PositionsScreen() {
  const queryClient = useQueryClient();

  const { data, isLoading, isError, refetch, isRefetching, dataUpdatedAt } =
    useQuery({
      queryKey: ["orders"],
      queryFn: () => fetchOrders(),
      staleTime: 60 * 1000,
      refetchInterval: 60 * 1000,
    });

  const [sellTarget, setSellTarget] = useState<Order | null>(null);
  const [sellQty, setSellQty] = useState("");
  const [sellPrice, setSellPrice] = useState("");

  const [editTarget, setEditTarget] = useState<Order | null>(null);
  const [editQty, setEditQty] = useState("");
  const [editPrice, setEditPrice] = useState("");

  const [addVisible, setAddVisible] = useState(false);
  const [addSymbol, setAddSymbol] = useState("");
  const [addQty, setAddQty] = useState("");
  const [addPrice, setAddPrice] = useState("");

  const sellMutation = useMutation({
    mutationFn: ({
      order,
      qty,
      price,
    }: {
      order: Order;
      qty?: number;
      price?: number;
    }) =>
      sellOrder(order.id, {
        quantity: qty,
        sell_price: price,
      }),
    onSuccess: () => {
      setSellTarget(null);
      queryClient.invalidateQueries({ queryKey: ["orders"] });
    },
    onError: (e: Error) => Alert.alert("Sell failed", e.message),
  });

  const addMutation = useMutation({
    mutationFn: () =>
      createOrder({
        symbol: addSymbol.trim().toUpperCase(),
        quantity: parseFloat(addQty),
        buy_price: parseFloat(addPrice),
      }),
    onSuccess: () => {
      setAddVisible(false);
      setAddSymbol("");
      setAddQty("");
      setAddPrice("");
      queryClient.invalidateQueries({ queryKey: ["orders"] });
      Alert.alert(
        "Position added",
        "An exit strategy has been prepared for it.",
      );
    },
    onError: (e: Error) => Alert.alert("Could not add position", e.message),
  });

  const editMutation = useMutation({
    mutationFn: ({
      order,
      qty,
      price,
    }: {
      order: Order;
      qty: number;
      price: number;
    }) => updateOrder(order.id, { quantity: qty, buy_price: price }),
    onSuccess: () => {
      setEditTarget(null);
      queryClient.invalidateQueries({ queryKey: ["orders"] });
    },
    onError: (e: Error) => Alert.alert("Update failed", e.message),
  });

  const deleteMutation = useMutation({
    mutationFn: (order: Order) => deleteOrder(order.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["orders"] }),
    onError: (e: Error) => Alert.alert("Delete failed", e.message),
  });

  const openEdit = (order: Order) => {
    setEditQty(String(order.quantity));
    setEditPrice(String(order.buy_price));
    setEditTarget(order);
  };

  const confirmDelete = (order: Order) => {
    Alert.alert(
      `Delete ${order.symbol}?`,
      order.status === "OPEN"
        ? "This removes the position record and its P&L tracking. Prefer Sell to record the trade outcome."
        : "This removes the closed trade from your history.",
      [
        { text: "Cancel", style: "cancel" },
        {
          text: "Delete",
          style: "destructive",
          onPress: () => deleteMutation.mutate(order),
        },
      ],
    );
  };

  const openSell = (order: Order) => {
    setSellQty(String(order.quantity));
    setSellPrice(
      order.current_price != null ? String(order.current_price) : "",
    );
    setSellTarget(order);
  };

  const validEdit =
    !!editTarget &&
    !isNaN(parseFloat(editQty)) &&
    parseFloat(editQty) > 0 &&
    !isNaN(parseFloat(editPrice)) &&
    parseFloat(editPrice) > 0;

  const validSell =
    !!sellTarget &&
    !isNaN(parseFloat(sellQty)) &&
    parseFloat(sellQty) > 0 &&
    parseFloat(sellQty) <= sellTarget.quantity &&
    (sellPrice.trim() === "" ||
      (!isNaN(parseFloat(sellPrice)) && parseFloat(sellPrice) > 0));

  const validAdd =
    addSymbol.trim().length >= 2 &&
    !isNaN(parseFloat(addQty)) &&
    parseFloat(addQty) > 0 &&
    !isNaN(parseFloat(addPrice)) &&
    parseFloat(addPrice) > 0;

  const orders = data ?? [];
  const open = orders.filter((o) => o.status === "OPEN");
  const closed = orders.filter((o) => o.status === "CLOSED");
  const realized = closed.reduce((s, o) => s + (o.realized_pnl ?? 0), 0);
  const unrealized = open.reduce((s, o) => s + (o.unrealized_pnl ?? 0), 0);
  const invested = open.reduce(
    (s, o) => s + (o.investment_value ?? o.buy_price * o.quantity),
    0,
  );
  const overall = realized + unrealized;

  const updatedLabel = dataUpdatedAt
    ? new Date(dataUpdatedAt).toLocaleString("en-IN", {
        dateStyle: "medium",
        timeStyle: "short",
      })
    : null;

  // Auto-refresh whenever the app returns to the foreground
  useEffect(() => {
    const sub = AppState.addEventListener("change", (state) => {
      if (state === "active") refetch();
    });
    return () => sub.remove();
  }, [refetch]);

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
    <View style={styles.container}>
      <FlatList
        data={[...open, ...closed]}
        keyExtractor={(item) => item.id.toString()}
        renderItem={({ item }) => (
          <OrderRow
            order={item}
            onSell={openSell}
            onEdit={openEdit}
            onDelete={confirmDelete}
          />
        )}
        ListHeaderComponent={
          <View style={styles.header}>
            <Text style={styles.title}>My Positions</Text>
            {updatedLabel && (
              <Text style={styles.updatedLabel}>Updated {updatedLabel}</Text>
            )}

            {orders.length > 0 && (
              <View style={styles.totalsGrid}>
                <TotalBox label="Open positions" value={String(open.length)} />
                <TotalBox label="Invested" value={`₹${fmt(invested, 0)}`} />
                <TotalBox
                  label="Unrealized"
                  value={`${unrealized >= 0 ? "+" : "−"}₹${fmt(Math.abs(unrealized), 0)}`}
                  color={pnlColor(unrealized)}
                />
                <TotalBox
                  label="Realized"
                  value={
                    closed.length
                      ? `${realized >= 0 ? "+" : "−"}₹${fmt(Math.abs(realized), 0)}`
                      : "—"
                  }
                  color={pnlColor(realized)}
                />
                <TotalBox
                  label="Overall P&L"
                  value={`${overall >= 0 ? "+" : "−"}₹${fmt(Math.abs(overall), 0)}`}
                  color={pnlColor(overall)}
                />
                <TotalBox label="Closed trades" value={String(closed.length)} />
              </View>
            )}

            <Pressable
              style={styles.addButton}
              onPress={() => setAddVisible(true)}
            >
              <Text style={styles.addText}>＋ Add a stock to my portfolio</Text>
            </Pressable>

            {orders.length === 0 && (
              <View style={styles.emptyBox}>
                <Text style={styles.emptyIcon}>🧾</Text>
                <Text style={styles.emptyTitle}>No positions yet</Text>
                <Text style={styles.emptyText}>
                  Mark a signal as Bought from its detail screen, or add any
                  stock you already hold — an exit strategy is prepared
                  automatically and P&L is tracked live.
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

      {/* Sell modal: quantity + optional explicit price */}
      <Modal
        visible={!!sellTarget}
        transparent
        animationType="fade"
        onRequestClose={() => setSellTarget(null)}
      >
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>Sell {sellTarget?.symbol}</Text>
            <Text style={styles.modalSub}>
              Held qty {sellTarget?.quantity} @ ₹{fmt(sellTarget?.buy_price)}.
              Enter the quantity to sell and optionally your fill price (leave
              blank to use live price).
            </Text>
            <Text style={styles.inputLabel}>Quantity to sell</Text>
            <TextInput
              style={styles.input}
              keyboardType="decimal-pad"
              value={sellQty}
              onChangeText={setSellQty}
            />
            <Text style={styles.inputLabel}>Sell price (optional)</Text>
            <TextInput
              style={styles.input}
              keyboardType="decimal-pad"
              value={sellPrice}
              onChangeText={setSellPrice}
              placeholder="Live price"
              placeholderTextColor={Colors.textMuted}
            />
            <View style={styles.modalActions}>
              <Pressable
                style={styles.cancelButton}
                onPress={() => setSellTarget(null)}
              >
                <Text style={styles.cancelText}>Cancel</Text>
              </Pressable>
              <Pressable
                style={[
                  styles.saveButton,
                  (!validSell || sellMutation.isPending) && { opacity: 0.5 },
                ]}
                disabled={!validSell || sellMutation.isPending}
                onPress={() =>
                  sellTarget &&
                  sellMutation.mutate({
                    order: sellTarget,
                    qty: parseFloat(sellQty),
                    price:
                      sellPrice.trim() === ""
                        ? undefined
                        : parseFloat(sellPrice),
                  })
                }
              >
                <Text style={styles.saveText}>
                  {sellMutation.isPending ? "Selling…" : "Confirm sell"}
                </Text>
              </Pressable>
            </View>
          </View>
        </View>
      </Modal>

      {/* Edit modal for an open position */}
      <Modal
        visible={!!editTarget}
        transparent
        animationType="fade"
        onRequestClose={() => setEditTarget(null)}
      >
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>Edit {editTarget?.symbol}</Text>
            <Text style={styles.modalSub}>
              Correct the recorded quantity or average buy price. Exit strategy
              and P&L recalculate automatically.
            </Text>
            <Text style={styles.inputLabel}>Quantity</Text>
            <TextInput
              style={styles.input}
              keyboardType="decimal-pad"
              value={editQty}
              onChangeText={setEditQty}
            />
            <Text style={styles.inputLabel}>Average buy price (₹)</Text>
            <TextInput
              style={styles.input}
              keyboardType="decimal-pad"
              value={editPrice}
              onChangeText={setEditPrice}
            />
            <View style={styles.modalActions}>
              <Pressable
                style={styles.cancelButton}
                onPress={() => setEditTarget(null)}
              >
                <Text style={styles.cancelText}>Cancel</Text>
              </Pressable>
              <Pressable
                style={[
                  styles.saveButton,
                  (!validEdit || editMutation.isPending) && { opacity: 0.5 },
                ]}
                disabled={!validEdit || editMutation.isPending}
                onPress={() =>
                  editTarget &&
                  editMutation.mutate({
                    order: editTarget,
                    qty: parseFloat(editQty),
                    price: parseFloat(editPrice),
                  })
                }
              >
                <Text style={styles.saveText}>
                  {editMutation.isPending ? "Saving…" : "Save changes"}
                </Text>
              </Pressable>
            </View>
          </View>
        </View>
      </Modal>

      {/* Add-position modal for stocks already held */}
      <Modal
        visible={addVisible}
        transparent
        animationType="fade"
        onRequestClose={() => setAddVisible(false)}
      >
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>Add a stock you hold</Text>
            <Text style={styles.modalSub}>
              Enter the NSE symbol, quantity and your average buy price. An exit
              strategy (stop / partial / full target) is generated
              automatically.
            </Text>
            <Text style={styles.inputLabel}>NSE symbol</Text>
            <TextInput
              style={styles.input}
              autoCapitalize="characters"
              value={addSymbol}
              onChangeText={setAddSymbol}
              placeholder="e.g. TCS"
              placeholderTextColor={Colors.textMuted}
            />
            <Text style={styles.inputLabel}>Quantity</Text>
            <TextInput
              style={styles.input}
              keyboardType="decimal-pad"
              value={addQty}
              onChangeText={setAddQty}
              placeholder="e.g. 10"
              placeholderTextColor={Colors.textMuted}
            />
            <Text style={styles.inputLabel}>Average buy price (₹)</Text>
            <TextInput
              style={styles.input}
              keyboardType="decimal-pad"
              value={addPrice}
              onChangeText={setAddPrice}
              placeholder="e.g. 3400"
              placeholderTextColor={Colors.textMuted}
            />
            <View style={styles.modalActions}>
              <Pressable
                style={styles.cancelButton}
                onPress={() => setAddVisible(false)}
              >
                <Text style={styles.cancelText}>Cancel</Text>
              </Pressable>
              <Pressable
                style={[
                  styles.saveButton,
                  (!validAdd || addMutation.isPending) && { opacity: 0.5 },
                ]}
                disabled={!validAdd || addMutation.isPending}
                onPress={() => addMutation.mutate()}
              >
                <Text style={styles.saveText}>
                  {addMutation.isPending ? "Adding…" : "Add position"}
                </Text>
              </Pressable>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

function TotalBox({
  label,
  value,
  color,
}: {
  label: string;
  value: string;
  color?: string;
}) {
  return (
    <View style={styles.totalBox}>
      <Text style={styles.totalLabel}>{label}</Text>
      <Text style={[styles.totalValue, color ? { color } : undefined]}>
        {value}
      </Text>
    </View>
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
  title: { ...Typography.h1, marginBottom: Spacing.xs },
  updatedLabel: {
    fontSize: 11,
    color: Colors.textMuted,
    marginBottom: Spacing.sm,
  },
  totalsGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: Spacing.sm,
    marginBottom: Spacing.sm,
  },
  totalBox: {
    width: "31%",
    backgroundColor: Colors.bgCard,
    borderRadius: Radius.md,
    borderWidth: 1,
    borderColor: Colors.border,
    padding: Spacing.sm,
    alignItems: "center",
  },
  totalLabel: { fontSize: 10, color: Colors.textMuted, marginBottom: 2 },
  totalValue: { fontSize: 14, fontWeight: "700", color: Colors.textPrimary },
  addButton: {
    backgroundColor: Colors.primaryDim,
    borderRadius: Radius.md,
    paddingVertical: 12,
    alignItems: "center",
    marginBottom: Spacing.sm,
  },
  addText: { color: "#FFFFFF", fontWeight: "700", fontSize: 14 },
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
  planBox: {
    backgroundColor: Colors.bgInput,
    borderRadius: Radius.sm,
    padding: Spacing.sm,
    marginTop: Spacing.sm,
  },
  planTitle: {
    fontSize: 11,
    color: Colors.textMuted,
    textTransform: "uppercase",
    marginBottom: 3,
  },
  planText: { fontSize: 13, color: Colors.textPrimary, lineHeight: 18 },
  planStatus: { fontSize: 13, fontWeight: "700", marginTop: 4 },
  sellButton: {
    backgroundColor: Colors.exit,
    borderRadius: Radius.sm,
    paddingVertical: 8,
    alignItems: "center",
    marginTop: Spacing.sm,
  },
  actionsRow: {
    flexDirection: "row",
    gap: Spacing.sm,
    marginTop: Spacing.sm,
  },
  actionSell: {
    flex: 1.4,
    backgroundColor: Colors.exit,
    borderRadius: Radius.sm,
    paddingVertical: 8,
    alignItems: "center",
  },
  actionBtn: {
    flex: 1,
    backgroundColor: Colors.bgInput,
    borderRadius: Radius.sm,
    paddingVertical: 8,
    alignItems: "center",
    borderWidth: 1,
    borderColor: Colors.border,
  },
  actionText: { color: Colors.textPrimary, fontWeight: "700", fontSize: 13 },
  actionTextSell: { color: "#FFFFFF", fontWeight: "700", fontSize: 13 },
  deleteBtn: {
    borderRadius: Radius.sm,
    paddingVertical: 6,
    alignItems: "center",
    marginTop: 6,
  },
  deleteText: { fontSize: 12, color: Colors.textMuted },
  sellText: { color: "#FFFFFF", fontWeight: "700", fontSize: 14 },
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
