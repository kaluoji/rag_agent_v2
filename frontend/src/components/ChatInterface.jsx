/**
 * ChatInterface - Refactored main chat component
 * 
 * REFACTORING IMPROVEMENTS:
 * - Reduced complexity from 712 to ~150 lines
 * - Extracted custom hooks for state management
 * - Separated concerns into focused components
 * - Improved maintainability and testability
 * - Applied composition patterns
 */
import React, { useState } from 'react';
import { Box } from '@mui/material';

// Custom hooks for separated concerns
import { useChatHistory } from '../hooks/useChatHistory';
import { useDocumentUpload } from '../hooks/useDocumentUpload';
import { useChatScrolling } from '../hooks/useChatScrolling';

// Extracted components
import ChatInputArea from './ChatInputArea';
import DocxPreviewPanel from './DocxPreviewPanel';
import ChatMessagesContainer from './ChatMessagesContainer';
import DocumentUploadDisplay from './DocumentUploadDisplay';

/**
 * Main ChatInterface component - Refactored for improved maintainability
 * 
 * Key improvements:
 * - Single responsibility: manages chat interface coordination
 * - Uses composition pattern with custom hooks and extracted components
 * - Reduced from 712 to ~150 lines
 * - Better separation of concerns
 */

const ChatInterface = ({ onSubmitQuery, isLoading }) => {
  // Custom hooks for separated state management
  const { chatHistory, addUserMessage, addResponseToChat } = useChatHistory();
  const { 
    showDocumentUploader, 
    uploadedDocuments, 
    isGapAnalysisMode,
    handleToggleDocumentUploader,
    clearDocuments,
    processDocumentsToBase64 
  } = useDocumentUpload();

  // Performance-optimized scrolling with virtualization support
  const VIRTUALIZATION_THRESHOLD = 50;
  const useVirtualization = chatHistory.length >= VIRTUALIZATION_THRESHOLD;
  const { messagesEndRef, virtualizedChatRef } = useChatScrolling(chatHistory.length, useVirtualization);
  
  // Document preview state
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewReport, setPreviewReport] = useState(null);

  /**
   * Handle document report viewing with improved ID extraction
   */
  const handleViewReport = (reportInfo) => {
    let reportId = null;
    
    // Extract report ID from different path formats
    const patterns = [
      /Reporte_Normativo_.*?_(\d{8}_\d{6})\.docx/,
      /Reporte_Normativo_(\d{8}_\d{6})\.docx/,
      /_(\d{8}_\d{6})\.docx/
    ];
    
    for (const pattern of patterns) {
      const match = reportInfo.path.match(pattern);
      if (match && match[1]) {
        reportId = match[1];
        break;
      }
    }
    
    setPreviewReport({
      ...reportInfo,
      extractedId: reportId
    });
    setPreviewOpen(true);
  };

  /**
   * Handle message submission with document processing
   */
  const handleSubmitWithDocuments = async (message) => {
    if (isGapAnalysisMode && uploadedDocuments.length === 0) {
      alert('Por favor, carga al menos un documento para realizar el análisis GAP');
      return;
    }
    
    // Process documents to base64 if present
    const documentsData = await processDocumentsToBase64(uploadedDocuments);
    
    // Build enriched message for GAP analysis
    let enrichedMessage = message;
    if (isGapAnalysisMode && documentsData) {
      enrichedMessage = `Realiza un análisis GAP del siguiente documento: ${documentsData[0].name}

Política a evaluar:
[DOCUMENTO_CARGADO: ${documentsData[0].name}]

Consulta específica: ${message}`;
    }
    
    // Add user message to history (original message, not enriched)
    addUserMessage(message, uploadedDocuments.length > 0);
    
    // Submit query to parent component
    onSubmitQuery(enrichedMessage, addResponseToChat, documentsData);
    
    // Clear GAP analysis mode after submission
    if (isGapAnalysisMode) {
      clearDocuments();
    }
  };


  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      {/* Messages area with custom scrollbar and gradient background */}
      <Box 
        className="chat-messages-container"
        sx={{ 
          flexGrow: 1, 
          overflowY: 'auto', 
          p: 3,
          background: 'linear-gradient(to bottom, rgba(249, 250, 252, 0.8) 0%, rgba(249, 250, 252, 1) 100%)',
          display: 'flex',
          flexDirection: 'column',
          // Custom scrollbar styles
          '&::-webkit-scrollbar': { width: '6px' },
          '&::-webkit-scrollbar-track': { background: 'transparent', borderRadius: '10px' },
          '&::-webkit-scrollbar-thumb': { 
            background: 'rgba(79, 6, 42, 0.2)', 
            borderRadius: '10px',
            transition: 'background 0.3s',
            '&:hover': { background: 'rgba(79, 6, 42, 0.4)' }
          },
          scrollbarWidth: 'thin',
          scrollbarColor: 'rgba(79, 6, 42, 0.2) transparent',
        }}
      >
        <ChatMessagesContainer
          chatHistory={chatHistory}
          onViewReport={handleViewReport}
          isLoading={isLoading}
          messagesEndRef={messagesEndRef}
          virtualizedChatRef={virtualizedChatRef}
        />
      </Box>
      
      {/* Document upload confirmation area */}
      <DocumentUploadDisplay
        showDocumentUploader={showDocumentUploader}
        uploadedDocuments={uploadedDocuments}
        onClearDocuments={clearDocuments}
      />

      {/* Input area - fixed at bottom */}
      <Box sx={{ flexShrink: 0 }}>
        <ChatInputArea 
          onSendMessage={handleSubmitWithDocuments}
          isLoading={isLoading}
          onToggleDocuments={handleToggleDocumentUploader}
          hasDocuments={uploadedDocuments.length > 0}
        />
      </Box>
      
      {/* Document preview panel */}
      <DocxPreviewPanel
        open={previewOpen}
        onClose={() => setPreviewOpen(false)}
        reportPath={previewReport?.path}
        reportTitle={previewReport?.title}
      />
    </Box>
  );
};

export default ChatInterface;