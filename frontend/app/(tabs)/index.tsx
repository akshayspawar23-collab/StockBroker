/**
 * Screen 1: Today's Picks
 * Best 5–10 stock opportunities from the latest market scan.
 */

import React, { useCallback } from "react";
import {
  View,
  Text,
  FlatList,
  StyleSheet,
  RefreshControl,
  ActivityIndicator,
  Pressable,
} from "react-native";
import { useQuery } from "@tanstack/react-query";
import { router } from "expo-router";

import { fetchTodaysPicks } from "../../services/api";
import { RecommendationCard as RecType } from "../../types";
import { RecommendationCardComponent } from "../../components/cards/RecommendationCard";
import { DisclaimerBanner } from "../../components/ui/DisclaimerBanner";
import { MarketRegimeBadge } from "../../components/ui/MarketRegimeBadge";
import { useAppStore } from "../../store";
import { Colors, Spacing, Typography } from "../../constants/theme";

export default function TodaysPicksScreen() {
  const setCachedPicks = useAppStore((s) => s.setCachedPicks);
  const cachedPicks = useAppStore((s) => s.cachedPicks);

  const { data, isLoading, isError, refetch, isRefetching } = useQuery({
    queryKey: ["today-picks"],
    queryFn: fetchTodaysPicks,
    staleTime: 5 * 60 * 1000, // 5 minutes
  });

  // Keep offline cache in sync
  React.useEffect(() => {
    if (data?.recommendations) setCachedPicks(data.recommendations);
  }, [data]);

  const picks = data?.recommendations ?? cachedPicks;

  const handlePress = useCallback((id: number) => {
    router.push(`/recommendation/${id}`);
  }, []);

  // Derived market-state fields (explicit API fields, not disclaimer text)
  const marketState = data?.market_state ?? "CLOSED";
  const marketStatusLabel = data?.market_status_label ?? "";
  const scannedCount = data?.total_scanned ?? 0;
  const fromDateMatch = data?.disclaimer?.match(/Showing signals from (.+?)\./);
  const fromDate = fromDateMatch ? fromDateMatch[1] : null;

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
          ? picks.length > 0
            ? `${picks.length} signals from ${data.total_scanned} stocks scanned`
            : fromDate
              ? `📋 Signals from ${fromDate}`
              : marketState === "OPEN"
                ? `No signals yet — scanning ${data.total_scanned} NSE stocks`
                : marketStatusLabel || "Market closed"
          : "Loading market data..."}
      </Text>
      <DisclaimerBanner />
    </View>
  );

  if (isLoading && picks.length === 0) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color={Colors.primary} />
        <Text style={styles.loadingText}>
          Scanning {scannedCount || 175} stocks...
        </Text>
      </View>
    );
  }

  if (isError && picks.length === 0) {
    return (
      <View style={styles.errorContainer}>
        <Text style={styles.errorIcon}>📡</Text>
        <Text style={styles.errorTitle}>Backend not reachable</Text>
        <Text style={styles.errorText}>
          Make sure you are connected to the internet. The server is hosted on
          Railway and runs 24/7.
        </Text>
        <Pressable style={styles.retryButton} onPress={() => refetch()}>
          <Text style={styles.retryText}>Retry</Text>
        </Pressable>
      </View>
    );
  }

  // Parse legacy fallback (only when explicit fields are missing)
  const marketClosed = data?.market_state
    ? data.market_state === "CLOSED"
    : (data?.disclaimer?.includes("🔴") ?? false);

  if (picks.length === 0) {
    const marketOpen = data?.market_open ?? marketClosed === false;
    const preMarket = marketState === "PRE_MARKET";
    return (
      <View style={styles.emptyContainer}>
        {renderHeader()}
        <Text style={styles.emptyIcon}>
          {marketOpen ? "📈" : preMarket ? "🌅" : "🌙"}
        </Text>
        <Text style={styles.emptyTitle}>
          {marketOpen
            ? "No Signals Yet"
            : preMarket
              ? "Pre-Market"
              : "Market is Closed"}
        </Text>
        <Text style={styles.emptyText}>
          {marketOpen
            ? `NSE is open. Signals appear here as the scanner completes its pass over ${scannedCount} stocks.`
            : preMarket
              ? "NSE opens at 9:15 AM IST today. The first scan runs at 9:30 AM IST."
              : "NSE/BSE trades Mon–Fri, 9:15 AM – 3:30 PM IST.\n\nSignals are kept from the last session until the next scan."}
        </Text>
        <View style={styles.marketInfoBox}>
          <Text style={styles.marketInfoText}>⏰ Next scan: 9:30 AM IST</Text>
          <Text style={styles.marketInfoText}>📅 Monday – Friday only</Text>
          <Text style={styles.marketInfoText}>
            🔄 App refreshes automatically
          </Text>
        </View>
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <FlatList
        data={picks}
        keyExtractor={(item) => item.id.toString()}
        renderItem={({ item }) => (
          <RecommendationCardComponent
            recommendation={item}
            onPress={() => handlePress(item.id)}
          />
        )}
        ListHeaderComponent={renderHeader}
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
    marginBottom: Spacing.sm,
  },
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
  },
  retryText: { color: Colors.textInverse, fontWeight: "700", fontSize: 15 },
  emptyContainer: { flex: 1, backgroundColor: Colors.bg, alignItems: "center" },
  emptyIcon: { fontSize: 48, marginTop: Spacing.xxl },
  emptyTitle: { ...Typography.h3, marginTop: Spacing.md },
  emptyText: {
    ...Typography.bodySmall,
    textAlign: "center",
    maxWidth: 280,
    marginTop: Spacing.sm,
    lineHeight: 20,
  },
  marketInfoBox: {
    marginTop: Spacing.lg,
    backgroundColor: Colors.bgCard,
    borderRadius: 12,
    padding: Spacing.md,
    borderWidth: 1,
    borderColor: Colors.border,
    alignItems: "center",
    gap: 8,
  },
  marketInfoText: {
    fontSize: 14,
    color: Colors.textSecondary,
    fontWeight: "500",
  },
});
