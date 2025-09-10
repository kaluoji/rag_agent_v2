import React, { useState, useCallback, useEffect } from 'react';
import { 
  Box, 
  Button, 
  Typography, 
  Paper, 
  Alert, 
  LinearProgress,
  IconButton,
  Chip,
  List,
  ListItem,
  ListItemText,
  ListItemSecondaryAction,
  Tooltip,
  CircularProgress
} from '@mui/material';
import CloudUploadIcon from '@mui/icons-material/CloudUpload';
import DeleteIcon from '@mui/icons-material/Delete';
import DescriptionIcon from '@mui/icons-material/Description';
import SpeedIcon from '@mui/icons-material/Speed';
import WorkerIcon from '@mui/icons-material/Memory';
import { styled } from '@mui/material/styles';
import { useDocumentWorker } from '../hooks/useDocumentWorker';

// Componente estilizado para el área de drag and drop
const UploadArea = styled(Paper)(({ theme, isDragActive }) => ({
  padding: theme.spacing(3),
  textAlign: 'center',
  cursor: 'pointer',
  border: `2px dashed ${isDragActive ? theme.palette.primary.main : theme.palette.grey[300]}`,
  backgroundColor: isDragActive ? theme.palette.primary.light + '10' : theme.palette.background.default,
  transition: 'all 0.3s ease',
  '&:hover': {
    borderColor: theme.palette.primary.main,
    backgroundColor: theme.palette.primary.light + '05',
  }
}));

const DocumentUploader = ({ onFilesChange, maxFiles = 5, allowedTypes = ['.pdf', '.docx', '.txt'] }) => {
  const [uploadedFiles, setUploadedFiles] = useState([]);
  const [isDragActive, setIsDragActive] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState(null);
  const [processingFiles, setProcessingFiles] = useState(new Map()); // Track individual file processing
  
  // Use the document worker hook
  const {
    processDocument,
    processDocuments,
    validateFile,
    isFileSupported,
    isWorkerReady,
    hasActiveTasks,
    canProcessFiles,
    getMetrics
  } = useDocumentWorker();

  // Show worker status in development
  useEffect(() => {
    if (process.env.NODE_ENV === 'development') {
      console.log('Document Worker Status:', getMetrics());
    }
  }, [isWorkerReady, hasActiveTasks]);

  // Enhanced file processing with web worker
  const processFiles = useCallback(async (fileList) => {
    if (!isWorkerReady || !canProcessFiles) {
      setError('Document processor is not ready. Please wait and try again.');
      return;
    }

    const files = Array.from(fileList);
    
    if (uploadedFiles.length + files.length > maxFiles) {
      setError(`Máximo ${maxFiles} archivos permitidos`);
      return;
    }

    setError(null);
    setIsUploading(true);
    setUploadProgress(0);

    try {
      const results = [];
      const totalFiles = files.length;
      
      // Process files one by one to avoid overwhelming the worker
      for (let i = 0; i < files.length; i++) {
        const file = files[i];
        const fileId = `${Date.now()}_${i}_${Math.random()}`;
        
        // Validate file using worker validation
        const validation = validateFile(file);
        if (!validation.valid) {
          setError(validation.error);
          setIsUploading(false);
          return;
        }

        // Track file processing state
        setProcessingFiles(prev => new Map(prev.set(fileId, {
          file: file,
          status: 'processing',
          progress: 0
        })));

        try {
          const processedResult = await processDocument(file, {
            onProgress: (progress) => {
              setProcessingFiles(prev => new Map(prev.set(fileId, {
                ...prev.get(fileId),
                progress: progress.percentage,
                message: progress.message
              })));
              
              // Update overall progress
              const baseProgress = (i / totalFiles) * 100;
              const fileProgress = (progress.percentage / totalFiles);
              setUploadProgress(baseProgress + fileProgress);
            }
          });

          // Create enhanced file object with processed data
          const fileObject = {
            id: fileId,
            file: file,
            name: file.name,
            size: file.size,
            type: file.type,
            uploadedAt: new Date(),
            
            // Enhanced data from worker processing
            processed: true,
            processingTime: processedResult.metadata?.processingTime || 0,
            processedData: processedResult.result,
            metadata: processedResult.metadata,
            
            // Worker metrics
            workerProcessed: true,
            requiresServerProcessing: processedResult.result?.requiresServerProcessing || false
          };

          results.push(fileObject);
          
          // Update processing state
          setProcessingFiles(prev => new Map(prev.set(fileId, {
            ...prev.get(fileId),
            status: 'completed',
            progress: 100
          })));

        } catch (processingError) {
          console.error(`Error processing file ${file.name}:`, processingError);
          
          // Create file object even if processing failed (fallback)
          const fileObject = {
            id: fileId,
            file: file,
            name: file.name,
            size: file.size,
            type: file.type,
            uploadedAt: new Date(),
            processed: false,
            processingError: processingError.message,
            workerProcessed: false
          };

          results.push(fileObject);
          
          // Update processing state
          setProcessingFiles(prev => new Map(prev.set(fileId, {
            ...prev.get(fileId),
            status: 'error',
            error: processingError.message
          })));
        }
      }

      // Add processed files to uploaded files
      const newFiles = [...uploadedFiles, ...results];
      setUploadedFiles(newFiles);
      setUploadProgress(100);
      
      // Clear processing states after a delay
      setTimeout(() => {
        setProcessingFiles(new Map());
      }, 2000);
      
      // Notificar al componente padre sobre los cambios
      if (onFilesChange) {
        onFilesChange(newFiles);
      }

    } catch (error) {
      console.error('File processing error:', error);
      setError(`Error processing files: ${error.message}`);
    } finally {
      setIsUploading(false);
      setTimeout(() => setUploadProgress(0), 1000);
    }
  }, [uploadedFiles, maxFiles, isWorkerReady, canProcessFiles, onFilesChange, processDocument, validateFile]);

  // Manejadores de drag and drop
  const handleDragEnter = useCallback((e) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragActive(true);
  }, []);

  const handleDragLeave = useCallback((e) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragActive(false);
  }, []);

  const handleDragOver = useCallback((e) => {
    e.preventDefault();
    e.stopPropagation();
  }, []);

  const handleDrop = useCallback((e) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragActive(false);
    
    const files = e.dataTransfer.files;
    if (files && files.length > 0) {
      processFiles(files);
    }
  }, [processFiles]);

  // Manejador para selección de archivos por click
  const handleFileSelect = useCallback((e) => {
    const files = e.target.files;
    if (files && files.length > 0) {
      processFiles(files);
    }
    // Limpiar el input para permitir cargar el mismo archivo de nuevo
    e.target.value = '';
  }, [processFiles]);

  // Función para eliminar archivo
  const removeFile = useCallback((fileId) => {
    const newFiles = uploadedFiles.filter(f => f.id !== fileId);
    setUploadedFiles(newFiles);
    
    if (onFilesChange) {
      onFilesChange(newFiles);
    }
  }, [uploadedFiles, onFilesChange]);

  // Función para formatear el tamaño del archivo
  const formatFileSize = (bytes) => {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
  };

  return (
    <Box>
      {/* Área de carga */}
      <UploadArea
        isDragActive={isDragActive}
        onDragEnter={handleDragEnter}
        onDragLeave={handleDragLeave}
        onDragOver={handleDragOver}
        onDrop={handleDrop}
        onClick={() => document.getElementById('file-upload-input').click()}
      >
        <input
          id="file-upload-input"
          type="file"
          multiple
          accept={allowedTypes.join(',')}
          onChange={handleFileSelect}
          style={{ display: 'none' }}
        />
        
        <CloudUploadIcon sx={{ fontSize: 48, color: 'primary.main', mb: 2 }} />
        
        <Typography variant="h6" gutterBottom>
          {isDragActive ? 'Suelta los archivos aquí' : 'Arrastra archivos aquí o haz click para seleccionar'}
        </Typography>
        
        <Typography variant="body2" color="text.secondary">
          Tipos permitidos: {allowedTypes.join(', ')} | Máximo {maxFiles} archivos | Tamaño máximo: 10MB
        </Typography>
        
        {/* Worker Status Indicator */}
        <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'center', mt: 1, gap: 2 }}>
          <Tooltip title={isWorkerReady ? 'Web Worker ready - processing in background thread' : 'Web Worker initializing...'}>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
              {isWorkerReady ? (
                <WorkerIcon sx={{ color: 'success.main', fontSize: 16 }} />
              ) : (
                <CircularProgress size={16} />
              )}
              <Typography variant="caption" color={isWorkerReady ? 'success.main' : 'text.secondary'}>
                {isWorkerReady ? 'Fast Processing Ready' : 'Initializing...'}
              </Typography>
            </Box>
          </Tooltip>
          
          {hasActiveTasks && (
            <Tooltip title="Processing documents in background">
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
                <SpeedIcon sx={{ color: 'info.main', fontSize: 16 }} />
                <Typography variant="caption" color="info.main">
                  Processing...
                </Typography>
              </Box>
            </Tooltip>
          )}
        </Box>
        
        <Button
          variant="contained"
          startIcon={<CloudUploadIcon />}
          sx={{ mt: 2 }}
          onClick={(e) => e.stopPropagation()}
        >
          Seleccionar archivos
        </Button>
      </UploadArea>

      {/* Barra de progreso */}
      {isUploading && (
        <Box sx={{ mt: 2 }}>
          <Typography variant="body2" gutterBottom>
            Procesando archivos...
          </Typography>
          <LinearProgress variant="determinate" value={uploadProgress} />
        </Box>
      )}

      {/* Mensajes de error */}
      {error && (
        <Alert severity="error" sx={{ mt: 2 }}>
          {error}
        </Alert>
      )}

      {/* Lista de archivos cargados */}
      {uploadedFiles.length > 0 && (
        <Box sx={{ mt: 3 }}>
          <Typography variant="h6" gutterBottom>
            Documentos cargados ({uploadedFiles.length})
          </Typography>
          
          <List>
            {uploadedFiles.map((fileObj) => (
              <ListItem key={fileObj.id} divider>
                <DescriptionIcon sx={{ mr: 2, color: 'primary.main' }} />
                <ListItemText
                  primary={fileObj.name}
                  secondary={
                    <Box>
                      <Typography variant="caption" display="block">
                        {`${formatFileSize(fileObj.size)} • ${fileObj.uploadedAt.toLocaleTimeString()}`}
                      </Typography>
                      {fileObj.workerProcessed && (
                        <Typography variant="caption" color="success.main" display="block">
                          ⚡ Processed in {fileObj.processingTime?.toFixed(0)}ms
                          {fileObj.processedData?.wordCount && ` • ${fileObj.processedData.wordCount} words`}
                          {fileObj.requiresServerProcessing && ' • Server processing needed'}
                        </Typography>
                      )}
                      {fileObj.processingError && (
                        <Typography variant="caption" color="error.main" display="block">
                          ❌ Processing failed: {fileObj.processingError}
                        </Typography>
                      )}
                    </Box>
                  }
                />
                <ListItemSecondaryAction>
                  <Chip 
                    label={fileObj.name.split('.').pop().toUpperCase()} 
                    size="small" 
                    color="primary" 
                    variant="outlined"
                    sx={{ mr: 1 }}
                  />
                  <IconButton
                    edge="end"
                    aria-label="delete"
                    onClick={() => removeFile(fileObj.id)}
                    color="error"
                  >
                    <DeleteIcon />
                  </IconButton>
                </ListItemSecondaryAction>
              </ListItem>
            ))}
          </List>
        </Box>
      )}
    </Box>
  );
};

export default DocumentUploader;