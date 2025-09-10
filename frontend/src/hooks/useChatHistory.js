/**
 * Custom hook for managing chat history state and operations
 * Extracted from ChatInterface component to improve separation of concerns
 */
import { useState, useCallback } from 'react';

export const useChatHistory = () => {
  const [chatHistory, setChatHistory] = useState([]);

  const addUserMessage = useCallback((message, hasDocuments = false) => {
    setChatHistory(prevHistory => [
      ...prevHistory,
      { isUser: true, text: message, hasDocuments }
    ]);
  }, []);

  const addResponseToChat = useCallback((response) => {
    setChatHistory(prevHistory => [
      ...prevHistory,
      { isUser: false, text: response }
    ]);
  }, []);

  const clearChatHistory = useCallback(() => {
    setChatHistory([]);
  }, []);

  return {
    chatHistory,
    addUserMessage,
    addResponseToChat,
    clearChatHistory
  };
};