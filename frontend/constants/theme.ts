/**
 * Design system constants — institutional dark theme.
 * Colors chosen for financial data legibility.
 */

export const Colors = {
  // Background hierarchy
  bg: '#0A0E1A',          // deepest background
  bgCard: '#111827',      // card surface
  bgInput: '#1F2937',     // input fields
  bgHighlight: '#1A2340', // subtle highlight

  // Brand
  primary: '#00D09C',     // emerald green — positive / BUY
  primaryDim: '#00855F',  // darker green

  // Signal colors
  buy: '#00D09C',         // green
  watch: '#F59E0B',       // amber
  exit: '#EF4444',        // red
  hold: '#6366F1',        // indigo

  // Text
  textPrimary: '#F9FAFB',
  textSecondary: '#9CA3AF',
  textMuted: '#6B7280',
  textInverse: '#0A0E1A',

  // Semantic
  profit: '#00D09C',
  loss: '#EF4444',
  neutral: '#9CA3AF',
  warning: '#F59E0B',

  // Chart
  chartLine: '#00D09C',
  chartGrid: '#1F2937',
  chartVolume: 'rgba(99, 102, 241, 0.4)',

  // Borders
  border: '#1F2937',
  borderLight: '#374151',
};

export const Typography = {
  h1: { fontSize: 28, fontWeight: '700' as const, color: Colors.textPrimary },
  h2: { fontSize: 22, fontWeight: '700' as const, color: Colors.textPrimary },
  h3: { fontSize: 18, fontWeight: '600' as const, color: Colors.textPrimary },
  body: { fontSize: 15, fontWeight: '400' as const, color: Colors.textPrimary },
  bodySmall: { fontSize: 13, fontWeight: '400' as const, color: Colors.textSecondary },
  caption: { fontSize: 11, fontWeight: '400' as const, color: Colors.textMuted },
  number: { fontSize: 20, fontWeight: '700' as const, fontVariant: ['tabular-nums'] as const },
  numberSmall: { fontSize: 15, fontWeight: '600' as const, fontVariant: ['tabular-nums'] as const },
};

export const Spacing = {
  xs: 4,
  sm: 8,
  md: 16,
  lg: 24,
  xl: 32,
  xxl: 48,
};

export const Radius = {
  sm: 6,
  md: 12,
  lg: 16,
  full: 999,
};

export const Shadow = {
  card: {
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.3,
    shadowRadius: 8,
    elevation: 4,
  },
};
