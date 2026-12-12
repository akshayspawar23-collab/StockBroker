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
          ? `${picks.length} signals from ${data.total_scanned} stocks scanned`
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
          Scanning {data?.total_scanned ?? 175} stocks...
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
          Start the FastAPI server: uvicorn app.main:app --reload
        </Text>
        <Pressable style={styles.retryButton} onPress={() => refetch()}>
          <Text style={styles.retryText}>Retry</Text>
        </Pressable>
      </View>
    );
  }

  if (picks.length === 0) {
    const isClosed = !data || data.disclaimer.includes("Market closed");
    return (
      <View style={styles.emptyContainer}>
        {renderHeader()}
        <Text style={styles.emptyIcon}>{isClosed ? "🌙" : "🔍"}</Text>
        <Text style={styles.emptyTitle}>
          {isClosed ? "Market is closed" : "No strong setups today"}
        </Text>
        <Text style={styles.emptyText}>
          {isClosed
            ? "NSE/BSE trading hours are 9:15 AM – 3:30 PM IST, Monday to Friday.\n\nSignals will refresh automatically when the market opens tomorrow."
            : "The engine found no opportunities meeting minimum quality criteria. This is a valid signal — no trade is better than a bad trade."}
        </Text>
        {isClosed && (
          <View style={styles.marketInfoBox}>
            <Text style={styles.marketInfoText}>⏰ Next scan: 9:30 AM IST</Text>
            <Text style={styles.marketInfoText}>📅 Mon – Fri only</Text>
            <Text style={styles.marketInfoText}>🔄 Auto-refreshes on open</Text>
          </View>
        )}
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
