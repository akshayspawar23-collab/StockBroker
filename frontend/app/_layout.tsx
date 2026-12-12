import React, { useEffect } from "react";
import { Stack } from "expo-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StatusBar } from "expo-status-bar";
import { Colors } from "../constants/theme";
import { warmupServer } from "../services/api";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 3, // retry 3 times before showing error
      retryDelay: 2000, // 2s between retries
      refetchOnWindowFocus: false,
    },
  },
});

export default function RootLayout() {
  useEffect(() => {
    // Ping Railway the moment app opens so it wakes up before user navigates
    warmupServer();
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <StatusBar style="light" backgroundColor={Colors.bg} />
      <Stack
        screenOptions={{
          headerStyle: { backgroundColor: Colors.bg },
          headerTintColor: Colors.textPrimary,
          headerTitleStyle: { fontWeight: "700" },
          contentStyle: { backgroundColor: Colors.bg },
        }}
      >
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        <Stack.Screen
          name="recommendation/[id]"
          options={{ title: "Recommendation Detail", presentation: "card" }}
        />
      </Stack>
    </QueryClientProvider>
  );
}
