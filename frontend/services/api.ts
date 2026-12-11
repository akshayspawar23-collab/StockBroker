/**
 * API client — all backend communication goes through here.
 * Handles errors, offline fallback, and response typing.
 */

import axios, { AxiosError } from 'axios';
import {
  AIQueryResponse,
  PerformanceSummary,
  RecommendationCard,
  RecommendationDetail,
  TodaysPicks,
  QuoteResponse,
} from '../types';

// Update this to your backend URL
const BASE_URL = process.env.EXPO_PUBLIC_API_URL || 'http://localhost:8000/api/v1';

export const apiClient = axios.create({
  baseURL: BASE_URL,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
});

// Global error handler
apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    if (!error.response) {
      // Network error — backend not reachable
      throw new Error('Unable to connect to server. Check your connection.');
    }
    const message = (error.response.data as any)?.detail || 'An error occurred';
    throw new Error(message);
  }
);

// ── Recommendations ───────────────────────────────────────────────────────────

export const fetchTodaysPicks = async (): Promise<TodaysPicks> => {
  const { data } = await apiClient.get('/recommendations/today');
  return data;
};

export const fetchActiveRecommendations = async (
  signal?: string
): Promise<RecommendationCard[]> => {
  const params = signal ? { signal } : {};
  const { data } = await apiClient.get('/recommendations/active', { params });
  return data;
};

export const fetchRecommendationDetail = async (
  id: number
): Promise<RecommendationDetail> => {
  const { data } = await apiClient.get(`/recommendations/${id}`);
  return data;
};

export const fetchPerformanceSummary = async (): Promise<PerformanceSummary> => {
  const { data } = await apiClient.get('/recommendations/performance/summary');
  return data;
};

// ── AI Intelligence ───────────────────────────────────────────────────────────

export const askAI = async (
  question: string,
  symbols?: string[]
): Promise<AIQueryResponse> => {
  const { data } = await apiClient.post('/ai/ask', { question, symbols });
  return data;
};

// ── Stocks ────────────────────────────────────────────────────────────────────

export const fetchQuote = async (
  symbol: string,
  exchange = 'NSE'
): Promise<QuoteResponse> => {
  const { data } = await apiClient.get(`/stocks/${symbol}/quote`, {
    params: { exchange },
  });
  return data;
};

export const searchStocks = async (query: string) => {
  const { data } = await apiClient.get('/stocks/search', { params: { q: query } });
  return data;
};

// ── Scanner ───────────────────────────────────────────────────────────────────

export const triggerScan = async () => {
  const { data } = await apiClient.post('/scanner/run');
  return data;
};
