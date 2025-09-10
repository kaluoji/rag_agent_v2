/**
 * Document upload display component
 * Shows uploaded document status and confirmation for GAP analysis
 */
import React from 'react';
import { 
  Box, 
  Typography, 
  Collapse,
  IconButton
} from '@mui/material';
import AnalyticsIcon from '@mui/icons-material/Analytics';
import DeleteIcon from '@mui/icons-material/Delete';

/**
 * Compact document upload confirmation display
 * Shows when a document is loaded for GAP analysis
 */
const DocumentUploadDisplay = ({ 
  showDocumentUploader, 
  uploadedDocuments, 
  onClearDocuments 
}) => {
  return (
    <Collapse in={showDocumentUploader && uploadedDocuments.length > 0}>
      <Box sx={{ 
        p: 2, 
        borderTop: '1px solid rgba(0,0,0,0.1)',
        backgroundColor: 'rgba(79, 6, 42, 0.02)'
      }}>
        <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <Box sx={{ display: 'flex', alignItems: 'center' }}>
            <AnalyticsIcon sx={{ mr: 1, fontSize: '1.2rem', color: '#4F062A' }} />
            <Box>
              <Typography variant="subtitle2" sx={{ 
                color: '#4F062A',
                fontWeight: 600,
                lineHeight: 1.2
              }}>
                Análisis GAP activado
              </Typography>
              <Typography variant="caption" color="text.secondary">
                {uploadedDocuments[0]?.name} cargado correctamente
              </Typography>
            </Box>
          </Box>
          <IconButton
            size="small"
            onClick={onClearDocuments}
            sx={{ color: 'text.secondary' }}
            aria-label="Eliminar documento"
          >
            <DeleteIcon fontSize="small" />
          </IconButton>
        </Box>
      </Box>
    </Collapse>
  );
};

export default DocumentUploadDisplay;