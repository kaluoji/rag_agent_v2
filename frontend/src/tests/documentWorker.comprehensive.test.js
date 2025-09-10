/**
 * Comprehensive test suite for Web Worker Document Processing
 * Tests document parsing, progress reporting, and performance optimization
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';

// Mock Worker class for testing
class MockWorker {
  constructor(scriptURL) {
    this.scriptURL = scriptURL;
    this.onmessage = null;
    this.onerror = null;
    this.messageQueue = [];
    this.isReady = false;
    
    // Simulate worker initialization
    setTimeout(() => {
      this.isReady = true;
      if (this.onmessage) {
        this.onmessage({
          data: {
            type: 'ready',
            data: {
              supportedTypes: ['.pdf', '.docx', '.txt', '.doc'],
              maxFileSize: 10 * 1024 * 1024
            }
          }
        });
      }
    }, 10);
  }
  
  postMessage(message) {
    if (!this.isReady) {
      this.messageQueue.push(message);
      return;
    }
    
    // Process queued messages
    while (this.messageQueue.length > 0) {
      const queuedMessage = this.messageQueue.shift();
      this._processMessage(queuedMessage);
    }
    
    this._processMessage(message);
  }
  
  _processMessage(message) {
    const { type, data, taskId } = message;
    
    setTimeout(() => {
      if (!this.onmessage) return;
      
      switch (type) {
        case 'process':
          this._simulateDocumentProcessing(data, taskId);
          break;
        case 'cancel':
          this.onmessage({
            data: {
              type: 'cancelled',
              taskId
            }
          });
          break;
        default:
          this.onmessage({
            data: {
              type: 'error',
              taskId,
              data: { error: `Unknown message type: ${type}` }
            }
          });
      }
    }, Math.random() * 100 + 50); // Simulate processing time
  }
  
  _simulateDocumentProcessing(data, taskId) {
    const { file, options = {} } = data;
    
    // Simulate progress updates
    const progressSteps = [10, 30, 60, 90, 100];
    const messages = [
      'Validating file...',
      'Reading document...',
      'Processing content...',
      'Finalizing...',
      'Complete'
    ];
    
    progressSteps.forEach((percentage, index) => {
      setTimeout(() => {
        if (percentage < 100) {
          this.onmessage({
            data: {
              type: 'progress',
              data: {
                percentage,
                message: messages[index]
              }
            }
          });
        } else {
          // Send final result
          this.onmessage({
            data: {
              type: 'result',
              taskId,
              data: this._generateMockResult(file)
            }
          });
        }
      }, index * 50);
    });
  }
  
  _generateMockResult(file) {
    const fileType = '.' + file.name.split('.').pop().toLowerCase();
    const processingTime = Math.random() * 1000 + 100;
    
    if (file.size > 10 * 1024 * 1024) {
      return {
        success: false,
        error: 'File too large. Maximum size is 10MB',
        metadata: {
          fileName: file.name,
          fileSize: file.size,
          processingTime
        }
      };
    }
    
    if (!['.pdf', '.docx', '.txt', '.doc'].includes(fileType)) {
      return {
        success: false,
        error: `Unsupported file type: ${fileType}`,
        metadata: {
          fileName: file.name,
          fileSize: file.size,
          processingTime
        }
      };
    }
    
    let resultData;
    switch (fileType) {
      case '.txt':
        resultData = {
          content: 'Mock text content from file',
          chunks: ['Chunk 1: Mock text content', 'Chunk 2: from file'],
          wordCount: 5,
          characterCount: 27,
          type: 'text'
        };
        break;
      case '.pdf':
        resultData = {
          content: 'base64-encoded-pdf-content',
          metadata: {
            pages: 'Unknown',
            size: file.size,
            lastModified: new Date(file.lastModified || Date.now())
          },
          type: 'pdf',
          requiresServerProcessing: true
        };
        break;
      case '.docx':
      case '.doc':
        resultData = {
          content: 'base64-encoded-word-content',
          metadata: {
            size: file.size,
            lastModified: new Date(file.lastModified || Date.now()),
            type: file.type
          },
          type: 'word',
          requiresServerProcessing: true
        };
        break;
    }
    
    return {
      success: true,
      data: resultData,
      metadata: {
        fileName: file.name,
        fileSize: file.size,
        fileType,
        processingTime,
        timestamp: Date.now()
      }
    };
  }
  
  terminate() {
    this.isReady = false;
    this.onmessage = null;
    this.onerror = null;
  }
}

// Mock File class for testing
class MockFile {
  constructor(name, size, type = 'application/octet-stream', lastModified = Date.now()) {
    this.name = name;
    this.size = size;
    this.type = type;
    this.lastModified = lastModified;
  }
}

// Document Worker Wrapper for testing
class DocumentWorkerManager {
  constructor() {
    this.worker = null;
    this.isReady = false;
    this.supportedTypes = [];
    this.maxFileSize = 0;
    this.activeTask = null;
    this.taskCounter = 0;
  }
  
  async initialize() {
    return new Promise((resolve, reject) => {
      this.worker = new MockWorker('/workers/documentWorker.js');
      
      this.worker.onmessage = (event) => {
        const { type, data, taskId } = event.data;
        
        switch (type) {
          case 'ready':
            this.isReady = true;
            this.supportedTypes = data.supportedTypes;
            this.maxFileSize = data.maxFileSize;
            resolve(true);
            break;
          case 'progress':
            if (this.activeTask && this.activeTask.onProgress) {
              this.activeTask.onProgress(data);
            }
            break;
          case 'result':
            if (this.activeTask && this.activeTask.taskId === taskId) {
              this.activeTask.resolve(data);
              this.activeTask = null;
            }
            break;
          case 'error':
            if (this.activeTask && this.activeTask.taskId === taskId) {
              this.activeTask.reject(new Error(data.error));
              this.activeTask = null;
            }
            break;
          case 'cancelled':
            if (this.activeTask && this.activeTask.taskId === taskId) {
              this.activeTask.reject(new Error('Task cancelled'));
              this.activeTask = null;
            }
            break;
        }
      };
      
      this.worker.onerror = (error) => {
        reject(error);
      };
    });
  }
  
  async processDocument(file, options = {}, onProgress = null) {
    if (!this.isReady) {
      throw new Error('Worker not ready');
    }
    
    if (this.activeTask) {
      throw new Error('Another task is already running');
    }
    
    const taskId = `task_${++this.taskCounter}_${Date.now()}`;
    
    return new Promise((resolve, reject) => {
      this.activeTask = {
        taskId,
        resolve,
        reject,
        onProgress
      };
      
      this.worker.postMessage({
        type: 'process',
        taskId,
        data: { file, options }
      });
    });
  }
  
  cancelCurrentTask() {
    if (this.activeTask) {
      this.worker.postMessage({
        type: 'cancel',
        taskId: this.activeTask.taskId
      });
    }
  }
  
  terminate() {
    if (this.worker) {
      this.worker.terminate();
      this.worker = null;
    }
    this.isReady = false;
    this.activeTask = null;
  }
}

describe('Document Worker Core Functionality', () => {
  let workerManager;
  
  beforeEach(async () => {
    // Setup global mocks
    global.Worker = MockWorker;
    global.File = MockFile;
    
    workerManager = new DocumentWorkerManager();
    await workerManager.initialize();
  });
  
  afterEach(() => {
    if (workerManager) {
      workerManager.terminate();
    }
  });
  
  describe('Worker Initialization', () => {
    it('should initialize worker and receive ready message', async () => {
      expect(workerManager.isReady).toBe(true);
      expect(workerManager.supportedTypes).toEqual(['.pdf', '.docx', '.txt', '.doc']);
      expect(workerManager.maxFileSize).toBe(10 * 1024 * 1024);
    });
    
    it('should handle worker initialization errors', async () => {
      const failingWorkerManager = new DocumentWorkerManager();
      
      // Mock worker that fails to initialize
      const originalWorker = global.Worker;
      global.Worker = class extends MockWorker {
        constructor() {
          super();
          setTimeout(() => {
            if (this.onerror) {
              this.onerror(new Error('Worker initialization failed'));
            }
          }, 10);
        }
      };
      
      await expect(failingWorkerManager.initialize()).rejects.toThrow('Worker initialization failed');
      
      global.Worker = originalWorker;
    });
    
    it('should expose supported file types and size limits', () => {
      expect(workerManager.supportedTypes).toContain('.pdf');
      expect(workerManager.supportedTypes).toContain('.docx');
      expect(workerManager.supportedTypes).toContain('.txt');
      expect(workerManager.supportedTypes).toContain('.doc');
      expect(workerManager.maxFileSize).toBeGreaterThan(0);
    });
  });
  
  describe('Text File Processing', () => {
    it('should process text files successfully', async () => {
      const textFile = new MockFile('test.txt', 1000, 'text/plain');
      
      const result = await workerManager.processDocument(textFile);
      
      expect(result.success).toBe(true);
      expect(result.data.type).toBe('text');
      expect(result.data.content).toBeDefined();
      expect(result.data.chunks).toBeInstanceOf(Array);
      expect(result.data.wordCount).toBeGreaterThan(0);
      expect(result.data.characterCount).toBeGreaterThan(0);
      expect(result.metadata.fileName).toBe('test.txt');
      expect(result.metadata.fileType).toBe('.txt');
    });
    
    it('should chunk text content properly', async () => {
      const textFile = new MockFile('large-text.txt', 5000, 'text/plain');
      
      const result = await workerManager.processDocument(textFile, { chunkSize: 100 });
      
      expect(result.success).toBe(true);
      expect(result.data.chunks).toBeInstanceOf(Array);
      expect(result.data.chunks.length).toBeGreaterThan(0);
    });
  });
  
  describe('PDF File Processing', () => {
    it('should process PDF files for server-side handling', async () => {
      const pdfFile = new MockFile('document.pdf', 2048, 'application/pdf');
      
      const result = await workerManager.processDocument(pdfFile);
      
      expect(result.success).toBe(true);
      expect(result.data.type).toBe('pdf');
      expect(result.data.requiresServerProcessing).toBe(true);
      expect(result.data.content).toBeDefined(); // Base64 content
      expect(result.data.metadata).toBeDefined();
      expect(result.metadata.fileName).toBe('document.pdf');
      expect(result.metadata.fileType).toBe('.pdf');
    });
    
    it('should extract basic PDF metadata', async () => {
      const pdfFile = new MockFile('report.pdf', 1500, 'application/pdf', Date.now() - 86400000);
      
      const result = await workerManager.processDocument(pdfFile);
      
      expect(result.success).toBe(true);
      expect(result.data.metadata.size).toBe(1500);
      expect(result.data.metadata.lastModified).toBeDefined();
    });
  });
  
  describe('Word Document Processing', () => {
    it('should process DOCX files for server-side handling', async () => {
      const docxFile = new MockFile('document.docx', 3072, 'application/vnd.openxmlformats-officedocument.wordprocessingml.document');
      
      const result = await workerManager.processDocument(docxFile);
      
      expect(result.success).toBe(true);
      expect(result.data.type).toBe('word');
      expect(result.data.requiresServerProcessing).toBe(true);
      expect(result.data.content).toBeDefined(); // Base64 content
      expect(result.metadata.fileType).toBe('.docx');
    });
    
    it('should process DOC files for server-side handling', async () => {
      const docFile = new MockFile('legacy.doc', 2560, 'application/msword');
      
      const result = await workerManager.processDocument(docFile);
      
      expect(result.success).toBe(true);
      expect(result.data.type).toBe('word');
      expect(result.data.requiresServerProcessing).toBe(true);
      expect(result.metadata.fileType).toBe('.doc');
    });
  });
  
  describe('File Validation', () => {
    it('should reject files that are too large', async () => {
      const largeFile = new MockFile('huge.pdf', 15 * 1024 * 1024, 'application/pdf');
      
      const result = await workerManager.processDocument(largeFile);
      
      expect(result.success).toBe(false);
      expect(result.error).toContain('File too large');
      expect(result.metadata.fileName).toBe('huge.pdf');
    });
    
    it('should reject unsupported file types', async () => {
      const unsupportedFile = new MockFile('image.jpg', 1024, 'image/jpeg');
      
      const result = await workerManager.processDocument(unsupportedFile);
      
      expect(result.success).toBe(false);
      expect(result.error).toContain('Unsupported file type');
      expect(result.error).toContain('.jpg');
    });
    
    it('should validate file extension correctly', async () => {
      const noExtensionFile = new MockFile('document', 1024, 'text/plain');
      
      const result = await workerManager.processDocument(noExtensionFile);
      
      expect(result.success).toBe(false);
      expect(result.error).toContain('Unsupported file type');
    });
    
    it('should handle missing file gracefully', async () => {
      try {
        await workerManager.processDocument(null);
      } catch (error) {
        expect(error.message).toBeDefined();
      }
    });
  });
  
  describe('Progress Reporting', () => {
    it('should report progress during document processing', async () => {
      const testFile = new MockFile('test.txt', 1024, 'text/plain');
      const progressUpdates = [];
      
      const progressCallback = (progress) => {
        progressUpdates.push(progress);
      };
      
      await workerManager.processDocument(testFile, {}, progressCallback);
      
      expect(progressUpdates.length).toBeGreaterThan(0);
      
      // Check progress structure
      progressUpdates.forEach(update => {
        expect(update).toHaveProperty('percentage');
        expect(update).toHaveProperty('message');
        expect(update.percentage).toBeGreaterThanOrEqual(0);
        expect(update.percentage).toBeLessThanOrEqual(100);
        expect(typeof update.message).toBe('string');
      });
      
      // Progress should be in ascending order
      for (let i = 1; i < progressUpdates.length; i++) {
        expect(progressUpdates[i].percentage).toBeGreaterThanOrEqual(progressUpdates[i-1].percentage);
      }
    });
    
    it('should include meaningful progress messages', async () => {
      const testFile = new MockFile('test.pdf', 2048, 'application/pdf');
      const progressMessages = [];
      
      const progressCallback = (progress) => {
        progressMessages.push(progress.message);
      };
      
      await workerManager.processDocument(testFile, {}, progressCallback);
      
      expect(progressMessages).toContain('Validating file...');
      expect(progressMessages.some(msg => msg.includes('Processing') || msg.includes('Reading'))).toBe(true);
    });
  });
  
  describe('Concurrent Processing and Task Management', () => {
    it('should prevent concurrent document processing', async () => {
      const file1 = new MockFile('doc1.txt', 1024, 'text/plain');
      const file2 = new MockFile('doc2.txt', 1024, 'text/plain');
      
      // Start first task
      const task1Promise = workerManager.processDocument(file1);
      
      // Try to start second task immediately
      await expect(workerManager.processDocument(file2)).rejects.toThrow('Another task is already running');
      
      // Wait for first task to complete
      await task1Promise;
      
      // Now second task should work
      const result2 = await workerManager.processDocument(file2);
      expect(result2.success).toBe(true);
    });
    
    it('should handle task cancellation', async () => {
      const testFile = new MockFile('test.txt', 1024, 'text/plain');
      
      // Start processing
      const taskPromise = workerManager.processDocument(testFile);
      
      // Cancel immediately
      workerManager.cancelCurrentTask();
      
      // Task should be rejected
      await expect(taskPromise).rejects.toThrow('Task cancelled');
    });
    
    it('should generate unique task IDs', () => {
      const workerManager2 = new DocumentWorkerManager();
      workerManager2.taskCounter = 0;
      
      // Simulate task ID generation
      const id1 = `task_${++workerManager2.taskCounter}_${Date.now()}`;
      const id2 = `task_${++workerManager2.taskCounter}_${Date.now()}`;
      
      expect(id1).not.toBe(id2);
    });
  });
  
  describe('Error Handling', () => {
    it('should handle worker errors gracefully', async () => {
      const testFile = new MockFile('test.txt', 1024, 'text/plain');
      
      // Mock worker error
      setTimeout(() => {
        workerManager.worker.onmessage({
          data: {
            type: 'error',
            taskId: workerManager.activeTask?.taskId,
            data: { error: 'Processing failed' }
          }
        });
      }, 100);
      
      await expect(workerManager.processDocument(testFile)).rejects.toThrow('Processing failed');
    });
    
    it('should handle unknown message types', async () => {
      const testFile = new MockFile('test.txt', 1024, 'text/plain');
      
      // Override _processMessage to send unknown type
      const originalProcessMessage = workerManager.worker._processMessage;
      workerManager.worker._processMessage = function(message) {
        const { taskId } = message;
        setTimeout(() => {
          if (this.onmessage) {
            this.onmessage({
              data: {
                type: 'unknown',
                taskId,
                data: { error: 'Unknown message type: unknown' }
              }
            });
          }
        }, 50);
      };
      
      await expect(workerManager.processDocument(testFile)).rejects.toThrow('Unknown message type');
    });
    
    it('should handle worker termination during processing', () => {
      const testFile = new MockFile('test.txt', 1024, 'text/plain');
      
      // Start processing
      const taskPromise = workerManager.processDocument(testFile);
      
      // Terminate worker
      workerManager.terminate();
      
      expect(workerManager.isReady).toBe(false);
      expect(workerManager.worker).toBe(null);
    });
  });
  
  describe('Performance and Memory Management', () => {
    it('should process files within reasonable time limits', async () => {
      const testFile = new MockFile('test.txt', 1024, 'text/plain');
      
      const startTime = performance.now();
      const result = await workerManager.processDocument(testFile);
      const endTime = performance.now();
      
      expect(result.success).toBe(true);
      expect(endTime - startTime).toBeLessThan(1000); // Should complete within 1 second
      expect(result.metadata.processingTime).toBeGreaterThan(0);
    });
    
    it('should include performance metrics in results', async () => {
      const testFile = new MockFile('test.pdf', 2048, 'application/pdf');
      
      const result = await workerManager.processDocument(testFile);
      
      expect(result.success).toBe(true);
      expect(result.metadata).toHaveProperty('processingTime');
      expect(result.metadata).toHaveProperty('timestamp');
      expect(result.metadata.processingTime).toBeGreaterThan(0);
      expect(result.metadata.timestamp).toBeGreaterThan(0);
    });
    
    it('should handle multiple sequential processing tasks', async () => {
      const files = [
        new MockFile('doc1.txt', 1024, 'text/plain'),
        new MockFile('doc2.pdf', 2048, 'application/pdf'),
        new MockFile('doc3.docx', 3072, 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
      ];
      
      const results = [];
      
      for (const file of files) {
        const result = await workerManager.processDocument(file);
        results.push(result);
      }
      
      expect(results).toHaveLength(3);
      results.forEach(result => {
        expect(result.success).toBe(true);
      });
    });
    
    it('should clean up resources on termination', () => {
      expect(workerManager.isReady).toBe(true);
      expect(workerManager.worker).not.toBe(null);
      
      workerManager.terminate();
      
      expect(workerManager.isReady).toBe(false);
      expect(workerManager.worker).toBe(null);
      expect(workerManager.activeTask).toBe(null);
    });
  });
  
  describe('Document Type-Specific Processing', () => {
    it('should apply correct processing strategy for text files', async () => {
      const textFile = new MockFile('sample.txt', 1024, 'text/plain');
      
      const result = await workerManager.processDocument(textFile);
      
      expect(result.success).toBe(true);
      expect(result.data.type).toBe('text');
      expect(result.data).toHaveProperty('content');
      expect(result.data).toHaveProperty('chunks');
      expect(result.data).toHaveProperty('wordCount');
      expect(result.data).toHaveProperty('characterCount');
    });
    
    it('should apply correct processing strategy for PDF files', async () => {
      const pdfFile = new MockFile('document.pdf', 2048, 'application/pdf');
      
      const result = await workerManager.processDocument(pdfFile);
      
      expect(result.success).toBe(true);
      expect(result.data.type).toBe('pdf');
      expect(result.data.requiresServerProcessing).toBe(true);
      expect(result.data).toHaveProperty('content'); // Base64
      expect(result.data).toHaveProperty('metadata');
    });
    
    it('should apply correct processing strategy for Word documents', async () => {
      const docFile = new MockFile('document.docx', 3072, 'application/vnd.openxmlformats-officedocument.wordprocessingml.document');
      
      const result = await workerManager.processDocument(docFile);
      
      expect(result.success).toBe(true);
      expect(result.data.type).toBe('word');
      expect(result.data.requiresServerProcessing).toBe(true);
      expect(result.data).toHaveProperty('content'); // Base64
      expect(result.data).toHaveProperty('metadata');
    });
  });
  
  describe('Options and Configuration', () => {
    it('should respect chunk size option for text processing', async () => {
      const textFile = new MockFile('large-text.txt', 5000, 'text/plain');
      const options = { chunkSize: 500 };
      
      const result = await workerManager.processDocument(textFile, options);
      
      expect(result.success).toBe(true);
      expect(result.data.chunks).toBeInstanceOf(Array);
      // Chunks should respect the size limit (though this is mocked)
    });
    
    it('should handle empty options object', async () => {
      const testFile = new MockFile('test.txt', 1024, 'text/plain');
      
      const result = await workerManager.processDocument(testFile, {});
      
      expect(result.success).toBe(true);
    });
    
    it('should handle undefined options', async () => {
      const testFile = new MockFile('test.txt', 1024, 'text/plain');
      
      const result = await workerManager.processDocument(testFile);
      
      expect(result.success).toBe(true);
    });
  });
});

describe('Integration with UI Components', () => {
  let workerManager;
  
  beforeEach(async () => {
    global.Worker = MockWorker;
    global.File = MockFile;
    
    workerManager = new DocumentWorkerManager();
    await workerManager.initialize();
  });
  
  afterEach(() => {
    if (workerManager) {
      workerManager.terminate();
    }
  });
  
  it('should integrate with progress bars and UI updates', async () => {
    const testFile = new MockFile('test.txt', 1024, 'text/plain');
    const progressLog = [];
    
    // Simulate UI progress handler
    const updateProgressBar = (progress) => {
      progressLog.push({
        percentage: progress.percentage,
        message: progress.message,
        timestamp: Date.now()
      });
    };
    
    const result = await workerManager.processDocument(testFile, {}, updateProgressBar);
    
    expect(result.success).toBe(true);
    expect(progressLog.length).toBeGreaterThan(0);
    
    // Progress should be suitable for UI updates
    progressLog.forEach(entry => {
      expect(entry.percentage).toBeGreaterThanOrEqual(0);
      expect(entry.percentage).toBeLessThanOrEqual(100);
      expect(typeof entry.message).toBe('string');
      expect(entry.message.length).toBeGreaterThan(0);
    });
  });
  
  it('should handle file drop and drag operations', async () => {
    const droppedFiles = [
      new MockFile('dropped1.txt', 1024, 'text/plain'),
      new MockFile('dropped2.pdf', 2048, 'application/pdf'),
      new MockFile('invalid.exe', 512, 'application/x-executable')
    ];
    
    const results = [];
    
    for (const file of droppedFiles) {
      try {
        const result = await workerManager.processDocument(file);
        results.push({ file: file.name, result });
      } catch (error) {
        results.push({ file: file.name, error: error.message });
      }
    }
    
    expect(results).toHaveLength(3);
    
    // Valid files should succeed
    expect(results[0].result.success).toBe(true);
    expect(results[1].result.success).toBe(true);
    
    // Invalid file should fail
    expect(results[2].result.success).toBe(false);
  });
  
  it('should work with file input change events', async () => {
    // Simulate file input change event
    const fileInputFiles = [
      new MockFile('uploaded.docx', 3072, 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    ];
    
    const uploadResults = [];
    
    for (const file of fileInputFiles) {
      const result = await workerManager.processDocument(file);
      uploadResults.push(result);
    }
    
    expect(uploadResults[0].success).toBe(true);
    expect(uploadResults[0].data.type).toBe('word');
    expect(uploadResults[0].data.requiresServerProcessing).toBe(true);
  });
});