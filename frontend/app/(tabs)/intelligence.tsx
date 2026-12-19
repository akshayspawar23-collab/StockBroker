/**
 * Screen 4: AI Intelligence
 * Natural language Q&A about stocks and market conditions.
 * All answers are grounded in real (delayed) market data.
 */

import React, { useState, useRef, useCallback } from "react";
import {
  View,
  Text,
  TextInput,
  FlatList,
  StyleSheet,
  Pressable,
  KeyboardAvoidingView,
  Platform,
  ActivityIndicator,
  Keyboard,
} from "react-native";
import { useMutation } from "@tanstack/react-query";

import { askAI } from "../../services/api";
import {
  Colors,
  Spacing,
  Typography,
  Radius,
  Shadow,
} from "../../constants/theme";

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
  metadata?: {
    data_sources?: string[];
    data_delay?: string;
    disclaimer?: string;
  };
}

const QUICK_QUESTIONS = [
  "What are my exit plans?",
  "Show me the top picks",
  "How is my portfolio performing?",
  "What is the market trend right now?",
  "What is the plan for PNB?",
];

export default function IntelligenceScreen() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [extractedSymbols, setExtractedSymbols] = useState<string[]>([]);
  const listRef = useRef<FlatList>(null);

  const mutation = useMutation({
    mutationFn: ({
      question,
      symbols,
    }: {
      question: string;
      symbols: string[];
    }) => askAI(question, symbols),
    onSuccess: (data, variables) => {
      const assistantMessage: Message = {
        id: Date.now().toString() + "_ai",
        role: "assistant",
        content: data.answer,
        timestamp: new Date(),
        metadata: {
          data_sources: data.data_sources,
          data_delay: data.data_delay,
          disclaimer: data.disclaimer,
        },
      };
      setMessages((prev) => [...prev, assistantMessage]);
      setTimeout(() => listRef.current?.scrollToEnd({ animated: true }), 100);
    },
    onError: (error: Error) => {
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now().toString() + "_err",
          role: "assistant",
          content: `Error: ${error.message}`,
          timestamp: new Date(),
        },
      ]);
    },
  });

  const extractSymbols = useCallback((text: string): string[] => {
    // Simple uppercase word extraction for NSE-style symbols
    const matches = text.match(/\b[A-Z]{2,10}\b/g) || [];
    return matches.filter((m) => m.length >= 3).slice(0, 3);
  }, []);

  const sendMessage = useCallback(() => {
    const q = input.trim();
    if (!q || mutation.isPending) return;

    const symbols = extractSymbols(q);
    const userMessage: Message = {
      id: Date.now().toString(),
      role: "user",
      content: q,
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    Keyboard.dismiss();

    mutation.mutate({ question: q, symbols });
    setTimeout(() => listRef.current?.scrollToEnd({ animated: true }), 100);
  }, [input, mutation, extractSymbols]);

  const renderMessage = useCallback(({ item: msg }: { item: Message }) => {
    const isUser = msg.role === "user";
    return (
      <View
        style={[
          styles.messageContainer,
          isUser ? styles.userContainer : styles.aiContainer,
        ]}
      >
        {!isUser && (
          <View style={styles.aiBadge}>
            <Text style={styles.aiBadgeText}>AI</Text>
          </View>
        )}
        <View
          style={[styles.bubble, isUser ? styles.userBubble : styles.aiBubble]}
        >
          <Text style={[styles.messageText, isUser && styles.userMessageText]}>
            {msg.content}
          </Text>
          {msg.metadata?.data_sources &&
            msg.metadata.data_sources.length > 0 && (
              <Text style={styles.dataSources}>
                📊 {msg.metadata.data_sources.join(" · ")}
              </Text>
            )}
          {msg.metadata?.data_delay && (
            <Text style={styles.delayNote}>
              ⏱ Data delayed ~{msg.metadata.data_delay}
            </Text>
          )}
          {msg.metadata?.disclaimer && (
            <Text style={styles.disclaimerText}>
              ⚠️ {msg.metadata.disclaimer}
            </Text>
          )}
        </View>
      </View>
    );
  }, []);

  return (
    <KeyboardAvoidingView
      style={styles.container}
      behavior={Platform.OS === "ios" ? "padding" : "height"}
      keyboardVerticalOffset={90}
    >
      {/* Header */}
      <View style={styles.header}>
        <Text style={styles.title}>AI Intelligence</Text>
        <Text style={styles.subtitle}>
          Ask about stocks, signals, and market conditions. Answers use real
          (delayed) data — not predictions.
        </Text>
      </View>

      {/* Quick Questions */}
      {messages.length === 0 && (
        <View style={styles.quickContainer}>
          <Text style={styles.quickLabel}>Suggested questions:</Text>
          {QUICK_QUESTIONS.map((q) => (
            <Pressable
              key={q}
              style={styles.quickChip}
              onPress={() => {
                setInput(q);
              }}
            >
              <Text style={styles.quickChipText}>{q}</Text>
            </Pressable>
          ))}
        </View>
      )}

      {/* Messages */}
      <FlatList
        ref={listRef}
        data={messages}
        keyExtractor={(item) => item.id}
        renderItem={renderMessage}
        contentContainerStyle={styles.messagesList}
        showsVerticalScrollIndicator={false}
      />

      {/* Typing indicator */}
      {mutation.isPending && (
        <View style={styles.typingIndicator}>
          <ActivityIndicator size="small" color={Colors.primary} />
          <Text style={styles.typingText}>Fetching market data...</Text>
        </View>
      )}

      {/* Input */}
      <View style={styles.inputContainer}>
        <TextInput
          style={styles.input}
          value={input}
          onChangeText={setInput}
          placeholder="Ask about any stock or market..."
          placeholderTextColor={Colors.textMuted}
          multiline
          maxLength={500}
          returnKeyType="send"
          onSubmitEditing={sendMessage}
        />
        <Pressable
          style={[
            styles.sendButton,
            (!input.trim() || mutation.isPending) && styles.sendButtonDisabled,
          ]}
          onPress={sendMessage}
          disabled={!input.trim() || mutation.isPending}
        >
          <Text style={styles.sendIcon}>↑</Text>
        </Pressable>
      </View>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.bg },
  header: { padding: Spacing.md, paddingBottom: Spacing.sm },
  title: { ...Typography.h1 },
  subtitle: { ...Typography.bodySmall, marginTop: 4, lineHeight: 18 },
  quickContainer: { paddingHorizontal: Spacing.md, paddingBottom: Spacing.sm },
  quickLabel: {
    fontSize: 12,
    color: Colors.textMuted,
    marginBottom: Spacing.sm,
  },
  quickChip: {
    backgroundColor: Colors.bgCard,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: Radius.md,
    padding: Spacing.sm,
    marginBottom: 8,
  },
  quickChipText: { fontSize: 14, color: Colors.textSecondary },
  messagesList: { padding: Spacing.md, paddingBottom: 8 },
  messageContainer: { marginBottom: Spacing.sm },
  userContainer: { alignItems: "flex-end" },
  aiContainer: { alignItems: "flex-start", flexDirection: "row" },
  aiBadge: {
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: Colors.primary,
    justifyContent: "center",
    alignItems: "center",
    marginRight: 8,
    marginTop: 2,
  },
  aiBadgeText: { fontSize: 10, fontWeight: "700", color: Colors.textInverse },
  bubble: {
    maxWidth: "85%",
    borderRadius: Radius.md,
    padding: Spacing.sm,
  },
  userBubble: {
    backgroundColor: Colors.primary,
    borderBottomRightRadius: 4,
  },
  aiBubble: {
    backgroundColor: Colors.bgCard,
    borderWidth: 1,
    borderColor: Colors.border,
    borderBottomLeftRadius: 4,
    flex: 1,
    ...Shadow.card,
  },
  messageText: { fontSize: 15, color: Colors.textPrimary, lineHeight: 21 },
  userMessageText: { color: Colors.textInverse },
  dataSources: { fontSize: 11, color: Colors.textMuted, marginTop: 6 },
  delayNote: { fontSize: 11, color: Colors.watch, marginTop: 2 },
  disclaimerText: {
    fontSize: 11,
    color: Colors.warning,
    marginTop: 4,
    lineHeight: 15,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
    paddingTop: 4,
  },
  typingIndicator: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: Spacing.md,
    paddingBottom: Spacing.xs,
  },
  typingText: { fontSize: 12, color: Colors.textMuted, marginLeft: 8 },
  inputContainer: {
    flexDirection: "row",
    padding: Spacing.sm,
    paddingHorizontal: Spacing.md,
    backgroundColor: Colors.bgCard,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
    alignItems: "flex-end",
  },
  input: {
    flex: 1,
    backgroundColor: Colors.bgInput,
    borderRadius: Radius.md,
    padding: Spacing.sm,
    paddingTop: 10,
    color: Colors.textPrimary,
    fontSize: 15,
    maxHeight: 100,
    marginRight: Spacing.sm,
  },
  sendButton: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: Colors.primary,
    justifyContent: "center",
    alignItems: "center",
  },
  sendButtonDisabled: { opacity: 0.4 },
  sendIcon: { fontSize: 20, color: Colors.textInverse, fontWeight: "700" },
});
