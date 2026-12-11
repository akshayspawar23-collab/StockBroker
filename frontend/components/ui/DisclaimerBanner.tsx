import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { Colors, Spacing, Radius } from '../../constants/theme';

export function DisclaimerBanner() {
  return (
    <View style={styles.container}>
      <Text style={styles.icon}>⚠️</Text>
      <Text style={styles.text}>
        Educational use only. Data is delayed ~15 min. Not investment advice.
        Consult a SEBI-registered advisor before investing.
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    backgroundColor: 'rgba(245, 158, 11, 0.08)',
    borderWidth: 1,
    borderColor: 'rgba(245, 158, 11, 0.2)',
    borderRadius: Radius.sm,
    padding: Spacing.sm,
    marginHorizontal: Spacing.md,
    marginBottom: Spacing.sm,
    alignItems: 'flex-start',
  },
  icon: { fontSize: 13, marginRight: 6, marginTop: 1 },
  text: {
    flex: 1,
    fontSize: 11,
    color: Colors.warning,
    lineHeight: 16,
  },
});
