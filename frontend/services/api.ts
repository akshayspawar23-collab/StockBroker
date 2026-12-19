/**
 * API client — all backend communication goes through here.
 */
import axios, { AxiosError } from "axios";
import {
  AIQueryResponse,
  PerformanceSummary,
  RecommendationCard,
  RecommendationDetail,
  TodaysPicks,
  QuoteResponse,
  Order,
  OrderCreatePayload,
  OrderSellPayload,
  OrderUpdatePayload,
  SignalHistory,
} from "../types";

const BASE_URL =
  process.env.EXPO_PUBLIC_API_URL ||
  "https://stockbroker-production-fdcfcf1c.up.railway.app/api/v1";

export const apiClient = axios.create({
  baseURL: BASE_URL,
  timeout: 60000, // 60s — Railway cold-starts can take 15-20s
  headers: { "Content-Type": "application/json" },
});

// Retry once on network error or timeout
apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const config = error.config as any;
    if (!config || config._retried) {
      if (!error.response) {
        throw new Error(
          "Unable to connect to server. Check your internet connection and try again.",
        );
      }
      const message =
        (error.response.data as any)?.detail || "An error occurred";
      throw new Error(message);
    }
    // Retry once after 3 seconds
    config._retried = true;
    await new Promise((r) => setTimeout(r, 3000));
    return apiClient(config);
  },
);

/** Ping the server on app start so Railway wakes up before the user hits a screen. */
export const warmupServer = async (): Promise<void> => {
  try {
    await axios.get(`${BASE_URL.replace("/api/v1", "")}/health`, {
      timeout: 60000,
    });
  } catch {
    // Ignore — warmup is best-effort
  }
};

// ── Recommendations ───────────────────────────────────────────────────────────

export const fetchTodaysPicks = async (): Promise<TodaysPicks> => {
  const { data } = await apiClient.get("/recommendations/today");
  return data;
};

export const fetchActiveRecommendations = async (
  signal?: string,
): Promise<RecommendationCard[]> => {
  const params = signal ? { signal } : {};
  const { data } = await apiClient.get("/recommendations/active", { params });
  return data;
};

export const fetchRecommendationDetail = async (
  id: number,
): Promise<RecommendationDetail> => {
  const { data } = await apiClient.get(`/recommendations/${id}`);
  return data;
};

export const fetchPerformanceSummary =
  async (): Promise<PerformanceSummary> => {
    const { data } = await apiClient.get(
      "/recommendations/performance/summary",
    );
    return data;
  };

export const fetchSignalHistory = async (
  symbol: string,
): Promise<SignalHistory> => {
  const { data } = await apiClient.get(
    `/recommendations/history/${encodeURIComponent(symbol)}`,
  );
  return data;
};

// ── AI Intelligence ───────────────────────────────────────────────────────────

export const askAI = async (
  question: string,
  symbols?: string[],
): Promise<AIQueryResponse> => {
  const { data } = await apiClient.post("/ai/ask", { question, symbols });
  return data;
};

// ── Stocks ────────────────────────────────────────────────────────────────────

export const fetchQuote = async (
  symbol: string,
  exchange = "NSE",
): Promise<QuoteResponse> => {
  const { data } = await apiClient.get(`/stocks/${symbol}/quote`, {
    params: { exchange },
  });
  return data;
};

export const searchStocks = async (query: string) => {
  const { data } = await apiClient.get("/stocks/search", {
    params: { q: query },
  });
  return data;
};

// ── Orders / Positions ─────────────────────────────────────────────────────────

export const createOrder = async (
  payload: OrderCreatePayload,
): Promise<Order> => {
  const { data } = await apiClient.post("/orders", payload);
  return data;
};

export const fetchOrders = async (
  status?: "OPEN" | "CLOSED",
): Promise<Order[]> => {
  const params = status ? { status } : {};
  const { data } = await apiClient.get("/orders", { params });
  return data;
};

export const sellOrder = async (
  orderId: number,
  payload: OrderSellPayload = {},
): Promise<Order[]> => {
  const { data } = await apiClient.post(`/orders/${orderId}/sell`, payload);
  return data;
};

export const updateOrder = async (
  orderId: number,
  payload: OrderUpdatePayload,
): Promise<Order> => {
  const { data } = await apiClient.patch(`/orders/${orderId}`, payload);
  return data;
};

export const deleteOrder = async (orderId: number): Promise<void> => {
  await apiClient.delete(`/orders/${orderId}`);
};

// ── Scanner ───────────────────────────────────────────────────────────────────

export const triggerScan = async () => {
  const { data } = await apiClient.post("/scanner/run");
  return data;
};
