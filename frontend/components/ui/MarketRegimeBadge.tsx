import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { Colors, Radius } from '../../constants/theme';

const REGIME_COLORS: Record<string, string> = {
  BULL: Colors.buy,
  BEAR: Colors.exit,
  SIDEWAYS: Colors.watch,
  VOLATILE: '#8B5CF6',
};

export function MarketRegimeBadge({ regime }: { regime: string }) {
  const color = REGIME_COLORS[regime] || Colors.neutral;
  return (
    <View style={[styles.badge, { borderColor: color, backgroundColor: `${color}18` }]}>
      <View style={[styles.dot, { backgroundColor: color }]} />
      <Text style={[styles.text, { color }]}>Market: {regime}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  badge: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: Radius.full,
    borderWidth: 1,
  },
  dot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    marginRight: 5,
  },
  text: {
    fontSize: 12,
    fontWeight: '600',
  },
});
