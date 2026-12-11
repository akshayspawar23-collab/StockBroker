/**
 * Screen 2: My Recommendations
 * All active BUY, WATCH, and EXIT signals with filter tabs.
 */

import React, { useState, useCallback } from 'react';
import {
  View,
  Text,
  FlatList,
  StyleSheet,
  RefreshControl,
  Pressable,
  ActivityIndicator,
} from 'react-native';
import { useQuery } from '@tanstack/react-query';
import { router } from 'expo-router';

import { fetchActiveRecommendations } from '../../services/api';
import { RecommendationCardComponent } from '../../components/cards/RecommendationCard';
import { DisclaimerBanner } from '../../components/ui/DisclaimerBanner';
import { Colors, Spacing, Typography, Radius } from '../../constants/theme';

const FILTERS = [
  { key: null, label: 'All' },
  { key: 'BUY', label: '🟢 BUY' },
  { key: 'WATCH', label: '🟡 WATCH' },
  { key: 'EXIT', label: '🔴 EXIT' },
];

export default function RecommendationsScreen() {
  const [filter, setFilter] = useState<string | null>(null);

  const { data, isLoading, refetch, isRefetching } = useQuery({
    queryKey: ['active-recs', filter],
    queryFn: () => fetchActiveRecommendations(filter ?? undefined),
    staleTime: 2 * 60 * 1000,
  });

  const recs = data ?? [];

  return (
    <View style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <Text style={styles.title}>My Recommendations</Text>
        <Text style={styles.subtitle}>{recs.length} active signals</Text>
      </View>

      {/* Filter tabs */}
      <View style={styles.filterRow}>
        {FILTERS.map(({ key, label }) => (
          <Pressable
            key={label}
            style={[styles.filterTab, filter === key && styles.filterTabActive]}
            onPress={() => setFilter(key)}
          >
            <Text style={[styles.filterText, filter === key && styles.filterTextActive]}>
              {label}
            </Text>
          </Pressable>
        ))}
      </View>

      <DisclaimerBanner />

      {isLoading ? (
        <View style={styles.loadingContainer}>
          <ActivityIndicator color={Colors.primary} />
        </View>
      ) : (
        <FlatList
          data={recs}
          keyExtractor={(item) => item.id.toString()}
          renderItem={({ item }) => (
            <RecommendationCardComponent
              recommendation={item}
              onPress={() => router.push(`/recommendation/${item.id}`)}
            />
          )}
          contentContainerStyle={styles.listContent}
          refreshControl={
            <RefreshControl
              refreshing={isRefetching}
              onRefresh={refetch}
              tintColor={Colors.primary}
              colors={[Colors.primary]}
            />
          }
          ListEmptyComponent={
            <View style={styles.emptyContainer}>
              <Text style={styles.emptyIcon}>📋</Text>
              <Text style={styles.emptyText}>
                No {filter ?? 'active'} recommendations found.
                {'\n'}Run a scan to generate new signals.
              </Text>
            </View>
          }
          showsVerticalScrollIndicator={false}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.bg },
  header: { paddingHorizontal: Spacing.md, paddingTop: Spacing.md, marginBottom: Spacing.sm },
  title: { ...Typography.h1 },
  subtitle: { ...Typography.bodySmall, marginTop: 4 },
  filterRow: {
    flexDirection: 'row',
    paddingHorizontal: Spacing.md,
    marginBottom: Spacing.sm,
    gap: 8,
  },
  filterTab: {
    paddingHorizontal: 14,
    paddingVertical: 7,
    borderRadius: Radius.full,
    backgroundColor: Colors.bgInput,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  filterTabActive: {
    backgroundColor: 'rgba(0, 208, 156, 0.15)',
    borderColor: Colors.primary,
  },
  filterText: { fontSize: 13, color: Colors.textSecondary, fontWeight: '500' },
  filterTextActive: { color: Colors.primary, fontWeight: '700' },
  listContent: { paddingHorizontal: Spacing.md, paddingBottom: Spacing.xxl },
  loadingContainer: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  emptyContainer: { paddingTop: Spacing.xxl, alignItems: 'center' },
  emptyIcon: { fontSize: 48, marginBottom: Spacing.md },
  emptyText: {
    ...Typography.bodySmall,
    textAlign: 'center',
    lineHeight: 22,
    maxWidth: 240,
  },
});
