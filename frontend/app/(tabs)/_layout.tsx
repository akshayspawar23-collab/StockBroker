import React from "react";
import { Tabs } from "expo-router";
import { Colors } from "../../constants/theme";

export default function TabLayout() {
  return (
    <Tabs
      screenOptions={{
        tabBarActiveTintColor: Colors.primary,
        tabBarInactiveTintColor: Colors.textMuted,
        tabBarStyle: {
          backgroundColor: Colors.bgCard,
          borderTopColor: Colors.border,
          borderTopWidth: 1,
          height: 60,
          paddingBottom: 8,
        },
        tabBarLabelStyle: {
          fontSize: 11,
          fontWeight: "600",
        },
        headerStyle: {
          backgroundColor: Colors.bg,
          borderBottomColor: Colors.border,
          borderBottomWidth: 1,
        },
        headerTintColor: Colors.textPrimary,
        headerTitleStyle: { fontWeight: "700", fontSize: 17 },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: "Today's Picks",
          tabBarLabel: "Picks",
          tabBarIcon: ({ color, size }) => <TabIcon emoji="🎯" color={color} />,
          headerTitle: "Stock Analyzer",
        }}
      />
      <Tabs.Screen
        name="recommendations"
        options={{
          title: "My Recommendations",
          tabBarLabel: "Signals",
          tabBarIcon: ({ color }) => <TabIcon emoji="📋" color={color} />,
        }}
      />
      <Tabs.Screen
        name="orders"
        options={{
          title: "My Positions",
          tabBarLabel: "Positions",
          tabBarIcon: ({ color }) => <TabIcon emoji="🧾" color={color} />,
        }}
      />
      <Tabs.Screen
        name="performance"
        options={{
          title: "Performance",
          tabBarLabel: "Performance",
          tabBarIcon: ({ color }) => <TabIcon emoji="📊" color={color} />,
        }}
      />
      <Tabs.Screen
        name="intelligence"
        options={{
          title: "AI Intelligence",
          tabBarLabel: "AI Chat",
          tabBarIcon: ({ color }) => <TabIcon emoji="🤖" color={color} />,
        }}
      />
    </Tabs>
  );
}

function TabIcon({ emoji, color }: { emoji: string; color: string }) {
  const { Text } = require("react-native");
  return (
    <Text style={{ fontSize: 20, opacity: color === Colors.primary ? 1 : 0.5 }}>
      {emoji}
    </Text>
  );
}
