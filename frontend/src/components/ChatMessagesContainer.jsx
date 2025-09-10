/**
 * Chat messages container component
 * Handles message display with virtualization support for performance
 */
import React from 'react';
import { Box } from '@mui/material';
import ChatMessage from './ChatMessage';
import VirtualizedChatMessages from './VirtualizedChatMessages';
import WelcomeScreen from './WelcomeScreen';

/**
 * Loading indicator component
 */
const LoadingIndicator = () => (
  <Box sx={{ display: 'flex', justifyContent: 'flex-start', mb: 2 }}>
    <Box
      sx={{
        display: 'flex',
        p: 2,
        borderRadius: '16px',
        bgcolor: 'grey.100',
        alignItems: 'center',
        maxWidth: '80%'
      }}
    >
      <Box className="typing-indicator" sx={{ mx: 2 }}>
        <span></span>
        <span></span>
        <span></span>
      </Box>
    </Box>
  </Box>
);

/**
 * Regular chat messages component for smaller chat histories
 */
const RegularChatMessages = ({ chatHistory, onViewReport, isLoading, messagesEndRef }) => (
  <Box sx={{ width: '100%' }}>
    {chatHistory.map((msg, index) => (
      <ChatMessage 
        key={index} 
        message={msg.text} 
        isUser={msg.isUser}
        onViewReport={onViewReport}
      />
    ))}
    
    {isLoading && <LoadingIndicator />}
    
    <div ref={messagesEndRef} />
  </Box>
);

/**
 * Chat messages container with performance optimization
 * Switches between regular and virtualized rendering based on message count
 */
const ChatMessagesContainer = ({ 
  chatHistory, 
  onViewReport, 
  isLoading, 
  messagesEndRef,
  virtualizedChatRef
}) => {
  const VIRTUALIZATION_THRESHOLD = 50;
  const useVirtualization = chatHistory.length >= VIRTUALIZATION_THRESHOLD;

  // Empty state
  if (chatHistory.length === 0) {
    return <WelcomeScreen />;
  }

  // Choose rendering method based on performance requirements
  return useVirtualization ? (
    <VirtualizedChatMessages
      ref={virtualizedChatRef}
      messages={chatHistory}
      onViewReport={onViewReport}
      isLoading={isLoading}
      height={window.innerHeight - 300}
      width="100%"
    />
  ) : (
    <RegularChatMessages
      chatHistory={chatHistory}
      onViewReport={onViewReport}
      isLoading={isLoading}
      messagesEndRef={messagesEndRef}
    />
  );
};

export default ChatMessagesContainer;