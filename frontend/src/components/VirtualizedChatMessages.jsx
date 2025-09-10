import React, { useRef, useEffect, useImperativeHandle, forwardRef, useMemo, useCallback } from 'react';
import { FixedSizeList as List, VariableSizeList } from 'react-window';
import { Box, Typography, Avatar, Paper, Fade } from '@mui/material';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';
import VisibilityIcon from '@mui/icons-material/Visibility';
import DescriptionIcon from '@mui/icons-material/Description';
import IconButton from '@mui/material/IconButton';
import Tooltip from '@mui/material/Tooltip';
import agentAvatar from '../assets/a.png';

// Message height estimation cache for better performance
const messageHeightCache = new Map();
const ESTIMATED_MESSAGE_HEIGHT = 120; // Base estimation in pixels
const MIN_MESSAGE_HEIGHT = 80;
const MAX_MESSAGE_HEIGHT = 2000;

/**
 * Individual chat message component optimized for virtualization
 * Memoized to prevent unnecessary re-renders
 */
const ChatMessage = React.memo(({ 
  message, 
  isUser, 
  onViewReport, 
  style,
  index,
  measureRef 
}) => {
  const messageRef = useRef(null);
  
  // Calculate estimated height based on message content
  const estimatedHeight = useMemo(() => {
    if (!message) return MIN_MESSAGE_HEIGHT;
    
    // Simple height estimation based on content length
    const baseHeight = MIN_MESSAGE_HEIGHT;
    const contentLength = message.length;
    const estimatedContentHeight = Math.ceil(contentLength / 100) * 20; // ~20px per 100 chars
    
    // Add extra height for special content types
    let extraHeight = 0;
    if (message.includes('|') && message.includes('---')) {
      extraHeight += 100; // Table content
    }
    if (message.includes('```')) {
      extraHeight += 50; // Code blocks
    }
    if (message.includes('Título:') && message.includes('Ubicación:')) {
      extraHeight += 60; // Report info
    }
    
    return Math.min(MAX_MESSAGE_HEIGHT, Math.max(MIN_MESSAGE_HEIGHT, baseHeight + estimatedContentHeight + extraHeight));
  }, [message]);

  // Report info detection (moved from parent component)
  const reportInfo = useMemo(() => {
    if (!message || isUser) return null;
    
    const hasTitulo = message.includes('Título:');
    const hasUbicacion = message.includes('Ubicación:');
    
    if (hasTitulo && hasUbicacion) {
      try {
        const titleMatch = message.match(/Título:\s+([^\n]+)/);
        const locationMatch = message.match(/Ubicación:\s+([^\n]+)/);
        
        if (titleMatch && locationMatch) {
          return {
            title: titleMatch[1].trim(),
            path: locationMatch[1].trim()
          };
        }
      } catch (error) {
        console.error('Error parsing report info:', error);
      }
    }
    return null;
  }, [message, isUser]);

  // Measure actual height after render for accuracy
  useEffect(() => {
    if (messageRef.current && measureRef) {
      const actualHeight = messageRef.current.scrollHeight;
      if (actualHeight > 0 && actualHeight !== estimatedHeight) {
        measureRef(index, actualHeight);
      }
    }
  }, [message, index, measureRef, estimatedHeight]);

  return (
    <div style={style}>
      <Box 
        ref={messageRef}
        sx={{ 
          display: 'flex', 
          mb: 2,
          mx: 2,
          flexDirection: isUser ? 'row-reverse' : 'row',
          minHeight: MIN_MESSAGE_HEIGHT
        }}
        className="virtualized-chat-message"
      >
        {/* Avatar */}
        {isUser ? (
          <Avatar 
            sx={{ 
              bgcolor: '#4F062A',
              width: 38,
              height: 38,
              mr: isUser ? 0 : 1,
              ml: isUser ? 1 : 0,
              flexShrink: 0
            }}
          >
            U
          </Avatar>
        ) : (
          <Box
            sx={{
              width: 38,
              height: 38,
              mr: 1,
              borderRadius: '50%',
              bgcolor: '#4F062A',
              display: 'flex',
              justifyContent: 'center',
              alignItems: 'center',
              overflow: 'hidden',
              flexShrink: 0
            }}
          >
            <Box
              component="img"
              src={agentAvatar}
              alt="Agent"
              sx={{
                width: '80%',
                height: '80%',
                objectFit: 'contain'
              }}
            />
          </Box>
        )}

        {/* Message Content */}
        <Paper 
          elevation={1} 
          sx={{ 
            p: 2, 
            maxWidth: '80%',
            minWidth: '200px',
            bgcolor: isUser ? '#4F062A' : 'grey.100',
            color: isUser ? 'white' : 'inherit',
            borderRadius: '16px',
            flex: 1
          }}
        >
          {isUser ? (
            <Typography 
              variant="body1" 
              sx={{ 
                whiteSpace: 'pre-line', 
                color: 'inherit', 
                fontSize: '1.05rem',
                wordBreak: 'break-word'
              }}
            >
              {message.split(/(\¿Listo para hablar compliance\?)/).map((part, idx) => {
                if (part === '¿Listo para hablar compliance?') {
                  return <span key={idx} className="highlighted-text">{part}</span>;
                }
                return part;
              })}
            </Typography>
          ) : (
            <Box 
              className="markdown-content" 
              sx={{ 
                '& p': { mt: 0, mb: 2, fontSize: '1.05rem', wordBreak: 'break-word' },
                '& ul, & ol': { mt: 0, mb: 2, pl: 3 },
                '& code': { 
                  p: 0.5, 
                  borderRadius: 1, 
                  bgcolor: 'rgba(0, 0, 0, 0.04)', 
                  fontFamily: 'monospace',
                  wordBreak: 'break-all'
                },
                '& pre': { 
                  p: 1.5, 
                  borderRadius: 1, 
                  bgcolor: 'rgba(0, 0, 0, 0.04)', 
                  overflowX: 'auto',
                  '& code': { p: 0, bgcolor: 'transparent' }
                },
                '& blockquote': { 
                  borderLeft: '4px solid #e0e0e0', 
                  pl: 2, 
                  ml: 0, 
                  fontStyle: 'italic' 
                },
                '& h1, & h2, & h3, & h4, & h5, & h6': { 
                  mt: 2, 
                  mb: 1 
                },
                '& mark': {
                  backgroundColor: '#ffeb3b',
                  padding: '2px 4px',
                  fontSize: '1.4em',
                  fontWeight: 500,
                  borderRadius: '3px'
                },

                // Enhanced table styles for virtualized context
                '& table': {
                  width: '100%',
                  borderCollapse: 'collapse',
                  margin: '16px 0',
                  boxShadow: '0 1px 3px rgba(0,0,0,0.1)',
                  overflow: 'hidden',
                  borderRadius: '8px',
                  fontSize: '0.85rem' // Smaller font for virtualized context
                },
                '& thead': {
                  backgroundColor: '#4F062A',
                  color: 'white'
                },
                '& th': {
                  padding: '8px 12px', // Reduced padding
                  textAlign: 'left',
                  fontWeight: 600,
                  fontSize: '0.8rem',
                  borderBottom: 'none'
                },
                '& td': {
                  padding: '8px 12px', // Reduced padding
                  borderBottom: '1px solid #e0e0e0',
                  fontSize: '0.8rem',
                  verticalAlign: 'top',
                  wordBreak: 'break-word'
                },
                '& tbody tr': {
                  backgroundColor: '#fff',
                  transition: 'background-color 0.2s ease',
                  '&:hover': {
                    backgroundColor: '#f9f9f9'
                  },
                  '&:last-child td': {
                    borderBottom: 'none'
                  }
                },
                '& tbody tr:nth-of-type(even)': {
                  backgroundColor: '#f8f9fa'
                },
      
                position: 'relative',
              }}
            >
              <ReactMarkdown 
                remarkPlugins={[remarkGfm]}
                rehypePlugins={[rehypeRaw]}
              >
                {message}
              </ReactMarkdown>
              
              {/* Report preview button */}
              {reportInfo && (
                <Box sx={{ 
                  mt: 2, 
                  display: 'flex', 
                  alignItems: 'center',
                  p: 1,
                  borderTop: '1px solid rgba(0,0,0,0.1)'
                }}>
                  <DescriptionIcon sx={{ mr: 1, color: '#4F062A', fontSize: 18 }} />
                  <Typography variant="body2" sx={{ flexGrow: 1, fontSize: '0.85rem' }}>
                    {reportInfo.title.split('/').pop()}
                  </Typography>
                  <Tooltip title="Ver documento">
                    <IconButton 
                      size="small"
                      onClick={() => onViewReport(reportInfo)}
                      sx={{ 
                        color: '#4F062A',
                        backgroundColor: 'rgba(79, 6, 42, 0.1)',
                        '&:hover': {
                          backgroundColor: 'rgba(79, 6, 42, 0.2)',
                        },
                        p: 0.5
                      }}
                    >
                      <VisibilityIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                </Box>
              )}
            </Box>
          )}
        </Paper>
      </Box>
    </div>
  );
});

ChatMessage.displayName = 'ChatMessage';

/**
 * Virtualized chat messages component using react-window
 * Handles thousands of messages efficiently
 */
const VirtualizedChatMessages = forwardRef(({ 
  messages, 
  onViewReport,
  isLoading = false,
  height = 600,
  width = '100%'
}, ref) => {
  const listRef = useRef(null);
  const heightCacheRef = useRef(new Map());
  const estimatedHeightRef = useRef(ESTIMATED_MESSAGE_HEIGHT);
  
  // Message rendering function for VariableSizeList
  const renderMessage = useCallback(({ index, style }) => {
    const message = messages[index];
    if (!message) return null;

    return (
      <ChatMessage
        key={`message-${index}`}
        message={message.text}
        isUser={message.isUser}
        onViewReport={onViewReport}
        style={style}
        index={index}
        measureRef={(idx, height) => {
          heightCacheRef.current.set(idx, height);
          if (listRef.current) {
            listRef.current.resetAfterIndex(idx, false);
          }
        }}
      />
    );
  }, [messages, onViewReport]);

  // Get item height for variable size list
  const getItemHeight = useCallback((index) => {
    const cached = heightCacheRef.current.get(index);
    if (cached) return cached;
    
    const message = messages[index];
    if (!message) return ESTIMATED_MESSAGE_HEIGHT;
    
    // Estimate height based on content
    const contentLength = message.text?.length || 0;
    let estimated = MIN_MESSAGE_HEIGHT + Math.ceil(contentLength / 80) * 16;
    
    // Adjust for special content
    if (message.text?.includes('|') && message.text?.includes('---')) {
      estimated += 100; // Tables
    }
    if (message.text?.includes('```')) {
      estimated += 50; // Code blocks
    }
    if (!message.isUser && message.text?.includes('Título:')) {
      estimated += 60; // Report cards
    }
    
    return Math.min(MAX_MESSAGE_HEIGHT, Math.max(MIN_MESSAGE_HEIGHT, estimated));
  }, [messages]);

  // Scroll to bottom when new messages arrive
  const scrollToBottom = useCallback(() => {
    if (listRef.current && messages.length > 0) {
      listRef.current.scrollToItem(messages.length - 1, 'end');
    }
  }, [messages.length]);

  // Auto-scroll to bottom for new messages (with slight delay for smooth UX)
  useEffect(() => {
    const timeoutId = setTimeout(() => {
      scrollToBottom();
    }, 100);
    
    return () => clearTimeout(timeoutId);
  }, [messages.length, scrollToBottom]);

  // Expose scroll methods to parent component
  useImperativeHandle(ref, () => ({
    scrollToBottom,
    scrollToTop: () => {
      if (listRef.current) {
        listRef.current.scrollToItem(0, 'start');
      }
    },
    scrollToMessage: (index) => {
      if (listRef.current && index >= 0 && index < messages.length) {
        listRef.current.scrollToItem(index, 'center');
      }
    }
  }), [scrollToBottom, messages.length]);

  // Performance monitoring in development
  useEffect(() => {
    if (process.env.NODE_ENV === 'development' && messages.length > 100) {
      console.log(`VirtualizedChat: Rendering ${messages.length} messages efficiently`);
    }
  }, [messages.length]);

  // If no messages, show empty state
  if (messages.length === 0 && !isLoading) {
    return (
      <Box sx={{ 
        height, 
        display: 'flex', 
        alignItems: 'center', 
        justifyContent: 'center',
        background: 'linear-gradient(to bottom, rgba(249, 250, 252, 0.8) 0%, rgba(249, 250, 252, 1) 100%)'
      }}>
        <Typography variant="body1" color="text.secondary">
          No messages yet. Start a conversation!
        </Typography>
      </Box>
    );
  }

  return (
    <Box sx={{ 
      height, 
      width,
      position: 'relative',
      background: 'linear-gradient(to bottom, rgba(249, 250, 252, 0.8) 0%, rgba(249, 250, 252, 1) 100%)',
      // Custom scrollbar styling
      '& .virtualized-chat-messages': {
        '&::-webkit-scrollbar': {
          width: '6px',
        },
        '&::-webkit-scrollbar-track': {
          background: 'transparent',
          borderRadius: '10px',
        },
        '&::-webkit-scrollbar-thumb': {
          background: 'rgba(79, 6, 42, 0.2)',
          borderRadius: '10px',
          transition: 'background 0.3s'
        },
        '&::-webkit-scrollbar-thumb:hover': {
          background: 'rgba(79, 6, 42, 0.4)',
        },
        // For Firefox
        scrollbarWidth: 'thin',
        scrollbarColor: 'rgba(79, 6, 42, 0.2) transparent',
      }
    }}>
      <VariableSizeList
        ref={listRef}
        height={height}
        width={width}
        itemCount={messages.length}
        itemSize={getItemHeight}
        estimatedItemSize={ESTIMATED_MESSAGE_HEIGHT}
        overscanCount={5} // Render 5 extra items for smooth scrolling
        className="virtualized-chat-messages"
      >
        {renderMessage}
      </VariableSizeList>
      
      {/* Loading indicator overlay */}
      {isLoading && (
        <Fade in={isLoading}>
          <Box sx={{
            position: 'absolute',
            bottom: 16,
            left: 16,
            display: 'flex',
            alignItems: 'center',
            backgroundColor: 'grey.100',
            borderRadius: '16px',
            p: 2,
            boxShadow: 1
          }}>
            <Box className="typing-indicator" sx={{ mx: 2 }}>
              <span></span>
              <span></span>
              <span></span>
            </Box>
          </Box>
        </Fade>
      )}
    </Box>
  );
});

VirtualizedChatMessages.displayName = 'VirtualizedChatMessages';

export default VirtualizedChatMessages;