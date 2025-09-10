/**
 * Custom hook for managing document upload state and operations
 * Extracted from ChatInterface component to separate document handling logic
 */
import { useState, useCallback } from 'react';

export const useDocumentUpload = () => {
  const [showDocumentUploader, setShowDocumentUploader] = useState(false);
  const [uploadedDocuments, setUploadedDocuments] = useState([]);
  const [isGapAnalysisMode, setIsGapAnalysisMode] = useState(false);

  const handleDirectFileSelection = useCallback(async (file) => {
    // Validate file
    const maxSize = 10 * 1024 * 1024; // 10MB
    const allowedTypes = ['.pdf', '.docx', '.txt'];
    
    if (file.size > maxSize) {
      alert('El archivo es demasiado grande. Máximo 10MB.');
      return false;
    }
    
    const extension = '.' + file.name.split('.').pop().toLowerCase();
    if (!allowedTypes.includes(extension)) {
      alert(`Tipo de archivo no permitido. Tipos válidos: ${allowedTypes.join(', ')}`);
      return false;
    }

    // Create file object
    const fileObject = {
      id: Date.now() + Math.random(),
      file: file,
      name: file.name,
      size: file.size,
      type: file.type,
      uploadedAt: new Date()
    };
    
    setUploadedDocuments([fileObject]);
    setIsGapAnalysisMode(true);
    setShowDocumentUploader(true);
    
    return true;
  }, []);

  const handleToggleDocumentUploader = useCallback(() => {
    if (uploadedDocuments.length > 0) {
      setShowDocumentUploader(!showDocumentUploader);
      setIsGapAnalysisMode(!isGapAnalysisMode);
      
      if (showDocumentUploader) {
        setUploadedDocuments([]);
      }
    } else {
      // Open file selector if no documents
      const fileInput = document.createElement('input');
      fileInput.type = 'file';
      fileInput.accept = '.pdf,.docx,.txt';
      fileInput.onchange = (e) => {
        const file = e.target.files[0];
        if (file) {
          handleDirectFileSelection(file);
        }
      };
      fileInput.click();
    }
  }, [uploadedDocuments.length, showDocumentUploader, isGapAnalysisMode, handleDirectFileSelection]);

  const clearDocuments = useCallback(() => {
    setUploadedDocuments([]);
    setIsGapAnalysisMode(false);
    setShowDocumentUploader(false);
  }, []);

  const processDocumentsToBase64 = useCallback(async (documents) => {
    if (documents.length === 0) return null;

    return Promise.all(
      documents.map(async (fileObj) => {
        return new Promise((resolve) => {
          const reader = new FileReader();
          reader.onload = (e) => {
            resolve({
              name: fileObj.name,
              type: fileObj.type,
              content: e.target.result.split(',')[1],
              size: fileObj.size
            });
          };
          reader.readAsDataURL(fileObj.file);
        });
      })
    );
  }, []);

  return {
    showDocumentUploader,
    uploadedDocuments,
    isGapAnalysisMode,
    handleDirectFileSelection,
    handleToggleDocumentUploader,
    clearDocuments,
    processDocumentsToBase64,
    setUploadedDocuments
  };
};