/**
 * Unit tests for useDocumentUpload custom hook
 * REFACTORING: Tests for the extracted document upload state management
 */
import { renderHook, act } from '@testing-library/react';
import { useDocumentUpload } from '../useDocumentUpload';

// Mock file for testing
const createMockFile = (name = 'test.pdf', size = 1024, type = 'application/pdf') => {
  return new File(['test content'], name, { type, size });
};

// Mock FileReader
global.FileReader = class FileReader {
  constructor() {
    this.result = null;
    this.readAsDataURL = jest.fn();
    this.onload = null;
  }
  
  readAsDataURL(file) {
    // Simulate FileReader behavior
    setTimeout(() => {
      this.result = `data:${file.type};base64,dGVzdCBjb250ZW50`;
      if (this.onload) {
        this.onload({ target: { result: this.result } });
      }
    }, 0);
  }
};

describe('useDocumentUpload', () => {
  beforeEach(() => {
    // Mock alert to avoid console warnings in tests
    global.alert = jest.fn();
    
    // Mock document.createElement for file input
    global.document.createElement = jest.fn(() => ({
      type: '',
      accept: '',
      onchange: null,
      click: jest.fn()
    }));
  });

  test('should initialize with default state', () => {
    const { result } = renderHook(() => useDocumentUpload());
    
    expect(result.current.showDocumentUploader).toBe(false);
    expect(result.current.uploadedDocuments).toEqual([]);
    expect(result.current.isGapAnalysisMode).toBe(false);
  });

  test('should handle direct file selection with valid file', async () => {
    const { result } = renderHook(() => useDocumentUpload());
    const mockFile = createMockFile('document.pdf', 1024 * 1024); // 1MB
    
    let success;
    await act(async () => {
      success = await result.current.handleDirectFileSelection(mockFile);
    });
    
    expect(success).toBe(true);
    expect(result.current.uploadedDocuments).toHaveLength(1);
    expect(result.current.isGapAnalysisMode).toBe(true);
    expect(result.current.showDocumentUploader).toBe(true);
    expect(result.current.uploadedDocuments[0].name).toBe('document.pdf');
  });

  test('should reject file that is too large', async () => {
    const { result } = renderHook(() => useDocumentUpload());
    const mockFile = createMockFile('large.pdf', 15 * 1024 * 1024); // 15MB
    
    let success;
    await act(async () => {
      success = await result.current.handleDirectFileSelection(mockFile);
    });
    
    expect(success).toBe(false);
    expect(global.alert).toHaveBeenCalledWith('El archivo es demasiado grande. Máximo 10MB.');
    expect(result.current.uploadedDocuments).toHaveLength(0);
  });

  test('should reject file with invalid extension', async () => {
    const { result } = renderHook(() => useDocumentUpload());
    const mockFile = createMockFile('malware.exe', 1024, 'application/executable');
    
    let success;
    await act(async () => {
      success = await result.current.handleDirectFileSelection(mockFile);
    });
    
    expect(success).toBe(false);
    expect(global.alert).toHaveBeenCalledWith('Tipo de archivo no permitido. Tipos válidos: .pdf, .docx, .txt');
    expect(result.current.uploadedDocuments).toHaveLength(0);
  });

  test('should clear documents', () => {
    const { result } = renderHook(() => useDocumentUpload());
    
    // Add a document first
    act(() => {
      result.current.setUploadedDocuments([{ id: 1, name: 'test.pdf' }]);
    });
    
    expect(result.current.uploadedDocuments).toHaveLength(1);
    
    // Clear documents
    act(() => {
      result.current.clearDocuments();
    });
    
    expect(result.current.uploadedDocuments).toEqual([]);
    expect(result.current.isGapAnalysisMode).toBe(false);
    expect(result.current.showDocumentUploader).toBe(false);
  });

  test('should process documents to base64', async () => {
    const { result } = renderHook(() => useDocumentUpload());
    const mockFile = createMockFile('test.pdf', 1024);
    
    const documents = [{
      file: mockFile,
      name: 'test.pdf',
      type: 'application/pdf',
      size: 1024
    }];
    
    let processedDocs;
    await act(async () => {
      processedDocs = await result.current.processDocumentsToBase64(documents);
    });
    
    expect(processedDocs).toHaveLength(1);
    expect(processedDocs[0]).toEqual({
      name: 'test.pdf',
      type: 'application/pdf',
      content: 'dGVzdCBjb250ZW50', // base64 content
      size: 1024
    });
  });

  test('should return null for empty document list', async () => {
    const { result } = renderHook(() => useDocumentUpload());
    
    let processedDocs;
    await act(async () => {
      processedDocs = await result.current.processDocumentsToBase64([]);
    });
    
    expect(processedDocs).toBeNull();
  });
});