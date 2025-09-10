/**
 * Individual chat message component
 * Extracted from ChatInterface to improve component modularity
 */
import React, { useState, useEffect } from 'react';
import { 
  Box, 
  Typography, 
  Avatar,
  Paper,
  IconButton,
  Tooltip
} from '@mui/material';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';
import VisibilityIcon from '@mui/icons-material/Visibility';
import DescriptionIcon from '@mui/icons-material/Description';

// Import agent avatar
import agentAvatar from '../assets/a.png';

/**
 * Hook for parsing report information from agent messages
 */
const useReportInfo = (message, isUser) => {
  const [reportInfo, setReportInfo] = useState(null);
  
  useEffect(() => {
    if (!isUser && message) {
      const hasTitulo = message.includes('Título:');
      const hasUbicacion = message.includes('Ubicación:');
      
      if (hasTitulo && hasUbicacion) {
        try {
          const titleMatch = message.match(/Título:\s+([^\n]+)/);
          const locationMatch = message.match(/Ubicación:\s+([^\n]+)/);
          
          if (titleMatch && locationMatch) {
            setReportInfo({
              title: titleMatch[1].trim(),
              path: locationMatch[1].trim()
            });
          }
        } catch (error) {
          console.error('Error al analizar información del reporte:', error);
        }
      }
    }
  }, [message, isUser]);

  return reportInfo;
};

/**
 * User avatar component
 */
const UserAvatar = ({ isUser }) => {
  if (isUser) {
    return (
      <Avatar 
        sx={{ 
          bgcolor: '#4F062A',
          width: 38,
          height: 38,
          mr: 0,
          ml: 1
        }}
      >
        U
      </Avatar>
    );
  }

  return (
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
        overflow: 'hidden'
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
  );
};

/**
 * Message content component for user messages
 */
const UserMessageContent = ({ message }) => (
  <Typography variant="body1" sx={{ whiteSpace: 'pre-line', color: 'inherit', fontSize: '1.05rem' }}>
    {message.split(/(\¿Listo para hablar compliance\?)/).map((part, index) => {
      if (part === '¿Listo para hablar compliance?') {
        return <span key={index} className="highlighted-text">{part}</span>;
      }
      return part;
    })}
  </Typography>
);

/**
 * Report preview button component
 */
const ReportPreviewButton = ({ reportInfo, onViewReport }) => (
  <Box sx={{ 
    mt: 2, 
    display: 'flex', 
    alignItems: 'center',
    p: 1,
    borderTop: '1px solid rgba(0,0,0,0.1)'
  }}>
    <DescriptionIcon sx={{ mr: 1, color: '#4F062A' }} />
    <Typography variant="body2" sx={{ flexGrow: 1 }}>
      Documento generado: {reportInfo.title.split('/').pop()}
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
          }
        }}
      >
        <VisibilityIcon fontSize="small" />
      </IconButton>
    </Tooltip>
  </Box>
);

/**
 * Message content component for agent messages with markdown support
 */
const AgentMessageContent = ({ message, reportInfo, onViewReport }) => (
  <Box 
    className="markdown-content" 
    sx={{ 
      '& p': { mt: 0, mb: 2, fontSize: '1.05rem' },
      '& ul, & ol': { mt: 0, mb: 2, pl: 3 },
      '& code': { 
        p: 0.5, 
        borderRadius: 1, 
        bgcolor: 'rgba(0, 0, 0, 0.04)', 
        fontFamily: 'monospace' 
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
      // Table styles
      '& table': {
        width: '100%',
        borderCollapse: 'collapse',
        margin: '16px 0',
        boxShadow: '0 1px 3px rgba(0,0,0,0.1)',
        overflow: 'hidden',
        borderRadius: '8px'
      },
      '& thead': {
        backgroundColor: '#4F062A',
        color: 'white'
      },
      '& th': {
        padding: '12px 16px',
        textAlign: 'left',
        fontWeight: 600,
        fontSize: '0.9rem',
        borderBottom: 'none'
      },
      '& td': {
        padding: '12px 16px',
        borderBottom: '1px solid #e0e0e0',
        fontSize: '0.9rem',
        verticalAlign: 'top'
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
    
    {reportInfo && (
      <ReportPreviewButton reportInfo={reportInfo} onViewReport={onViewReport} />
    )}
  </Box>
);

/**
 * Main ChatMessage component
 * Displays individual chat messages with proper styling and functionality
 */
const ChatMessage = ({ message, isUser, onViewReport }) => {
  const reportInfo = useReportInfo(message, isUser);

  return (
    <Box 
      sx={{ 
        display: 'flex', 
        mb: 2,
        flexDirection: isUser ? 'row-reverse' : 'row',
      }}
      className="chat-message"
    >
      <UserAvatar isUser={isUser} />
      
      <Paper 
        elevation={1} 
        sx={{ 
          p: 2, 
          maxWidth: '80%',
          bgcolor: isUser ? '#4F062A' : 'grey.100',
          color: isUser ? 'white' : 'inherit',
          borderRadius: '16px',
        }}
      >
        {isUser ? (
          <UserMessageContent message={message} />
        ) : (
          <AgentMessageContent 
            message={message} 
            reportInfo={reportInfo} 
            onViewReport={onViewReport} 
          />
        )}
      </Paper>
    </Box>
  );
};

export default ChatMessage;