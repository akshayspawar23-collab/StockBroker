/**
 * Zustand global store.
 * Minimal state: offline cache for recommendations + user preferences.
 */

import { create } from 'zustand';
import { RecommendationCard, PerformanceSummary } from '../types';

interface AppState {
  // Offline cache
  cachedPicks: RecommendationCard[];
  cachedActiveRecs: RecommendationCard[];
  cachedPerformance: PerformanceSummary | null;
  lastCacheTime: Date | null;

  // UI state
  activeSignalFilter: string | null;
  isFirstLaunch: boolean;

  // Actions
  setCachedPicks: (picks: RecommendationCard[]) => void;
  setCachedActiveRecs: (recs: RecommendationCard[]) => void;
  setCachedPerformance: (perf: PerformanceSummary) => void;
  setActiveSignalFilter: (filter: string | null) => void;
  markLaunched: () => void;
}

export const useAppStore = create<AppState>((set) => ({
  cachedPicks: [],
  cachedActiveRecs: [],
  cachedPerformance: null,
  lastCacheTime: null,
  activeSignalFilter: null,
  isFirstLaunch: true,

  setCachedPicks: (picks) =>
    set({ cachedPicks: picks, lastCacheTime: new Date() }),
  setCachedActiveRecs: (recs) =>
    set({ cachedActiveRecs: recs, lastCacheTime: new Date() }),
  setCachedPerformance: (perf) => set({ cachedPerformance: perf }),
  setActiveSignalFilter: (filter) => set({ activeSignalFilter: filter }),
  markLaunched: () => set({ isFirstLaunch: false }),
}));
