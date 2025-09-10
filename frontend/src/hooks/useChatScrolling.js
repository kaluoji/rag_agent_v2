/**
 * Custom hook for managing chat scrolling behavior
 * Handles both regular and virtualized chat modes
 */
import { useRef, useEffect, useCallback } from 'react';

export const useChatScrolling = (chatHistoryLength, useVirtualization) => {
  const messagesEndRef = useRef(null);
  const messageContainerRef = useRef(null);
  const virtualizedChatRef = useRef(null);

  const scrollToBottom = useCallback(() => {
    if (useVirtualization && virtualizedChatRef.current) {
      virtualizedChatRef.current.scrollToBottom();
    } else {
      messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [useVirtualization]);

  // Auto-scroll for new messages with performance optimization
  useEffect(() => {
    if (chatHistoryLength > 0) {
      const scrollTimeout = setTimeout(scrollToBottom, 50);
      return () => clearTimeout(scrollTimeout);
    }
  }, [chatHistoryLength, scrollToBottom]);

  // Performance monitoring for large chat histories
  useEffect(() => {
    if (process.env.NODE_ENV === 'development' && chatHistoryLength >= 50) {
      console.log(`ChatInterface: Virtualization ${useVirtualization ? 'ENABLED' : 'DISABLED'} for ${chatHistoryLength} messages`);
    }
  }, [chatHistoryLength, useVirtualization]);

  return {
    messagesEndRef,
    messageContainerRef,
    virtualizedChatRef,
    scrollToBottom
  };
};