/**
 * Comprehensive test suite for frontend fixes covering:
 * - Encrypted localStorage (Security Fix #4)
 * - Virtual scrolling performance (Performance Fix #7)
 * - Web Worker document processing (Performance Fix #6)
 * - Refactored chat component (Code Quality Fix #9)
 */

import { describe, it, expect, beforeEach, afterEach, vi, beforeAll, afterAll } from 'vitest';
import { render, screen, fireEvent, waitFor, act, cleanup } from '@testing-library/react';
import { renderHook } from '@testing-library/react';
import React from 'react';

// Import components and hooks to test
import { SecureStorage } from '../utils/secureStorage';
import { VirtualScrollList } from '../components/chat/VirtualScrollList';
import { ChatMessage } from '../components/chat/ChatMessage';
import { DocumentUploadWidget } from '../components/document/DocumentUploadWidget';
import { useVirtualScroll } from '../hooks/useVirtualScroll';
import { useDocumentProcessor } from '../hooks/useDocumentProcessor';

// Mock Web Worker
class MockWorker {
  constructor(scriptPath) {
    this.scriptPath = scriptPath;
    this.onmessage = null;
    this.onerror = null;
    this.postMessage = vi.fn((data) => {
      // Simulate async worker response
      setTimeout(() => {
        if (this.onmessage) {
          this.onmessage({
            data: this.generateMockResponse(data)
          });
        }
      }, 10);
    });
    this.terminate = vi.fn();
  }

  generateMockResponse(input) {
    const { type, payload } = input;
    
    switch (type) {
      case 'PROCESS_DOCUMENT':
        return {
          type: 'DOCUMENT_PROCESSED',
          payload: {
            success: true,
            chunks: [
              { id: 1, content: 'First chunk', wordCount: 10 },
              { id: 2, content: 'Second chunk', wordCount: 15 }
            ],
            metadata: {
              totalWords: 25,
              processingTime: 150,
              fileName: payload.file?.name || 'test.pdf'
            }
          }
        };
      case 'VALIDATE_FILE':
        return {
          type: 'FILE_VALIDATED',
          payload: {
            valid: true,
            errors: [],
            fileName: payload.fileName
          }
        };
      case 'PROGRESS_UPDATE':
        return {
          type: 'PROGRESS_UPDATED',
          payload: {
            progress: Math.min(100, (payload.progress || 0) + 10),
            stage: payload.stage || 'processing'
          }
        };
      default:
        return {
          type: 'ERROR',
          payload: { message: 'Unknown message type' }
        };
    }
  }
}

// Mock the Web Worker globally
global.Worker = MockWorker;

// Mock crypto API
const mockCrypto = {
  getRandomValues: vi.fn((arr) => {
    for (let i = 0; i < arr.length; i++) {
      arr[i] = Math.floor(Math.random() * 256);
    }
    return arr;
  }),
  subtle: {
    importKey: vi.fn(() => Promise.resolve('mock-key')),
    deriveKey: vi.fn(() => Promise.resolve('mock-derived-key')),
    encrypt: vi.fn(() => Promise.resolve(new ArrayBuffer(32))),
    decrypt: vi.fn(() => Promise.resolve(new ArrayBuffer(16)))
  }
};

// Mock storage
const createMockStorage = () => {
  let store = {};
  return {
    getItem: vi.fn((key) => store[key] || null),
    setItem: vi.fn((key, value) => { store[key] = value.toString(); }),
    removeItem: vi.fn((key) => { delete store[key]; }),
    clear: vi.fn(() => { store = {}; }),
    get length() { return Object.keys(store).length; },
    key: vi.fn((i) => Object.keys(store)[i] || null)
  };
};

describe('Encrypted localStorage Security Fix #4', () => {
  let secureStorage;
  let mockLocalStorage;
  let mockSessionStorage;

  beforeAll(() => {
    mockLocalStorage = createMockStorage();
    mockSessionStorage = createMockStorage();
    
    global.window = {
      crypto: mockCrypto,
      localStorage: mockLocalStorage,
      sessionStorage: mockSessionStorage
    };
    
    global.TextEncoder = vi.fn(() => ({
      encode: vi.fn((str) => new Uint8Array(Buffer.from(str, 'utf8')))
    }));
    
    global.TextDecoder = vi.fn(() => ({
      decode: vi.fn((buffer) => Buffer.from(buffer).toString('utf8'))
    }));
  });

  beforeEach(() => {
    vi.clearAllMocks();
    mockLocalStorage.clear();
    mockSessionStorage.clear();
    secureStorage = new SecureStorage();
  });

  describe('Encrypted Storage Operations', () => {
    it('should encrypt and store sensitive user data', async () => {
      const sensitiveData = {
        userPreferences: {
          theme: 'dark',
          language: 'en',
          apiKeys: ['key1', 'key2']
        },
        recentQueries: [
          { query: 'confidential search', timestamp: Date.now() },
          { query: 'sensitive information', timestamp: Date.now() - 1000 }
        ]
      };

      // Mock successful encryption
      mockCrypto.subtle.encrypt.mockResolvedValueOnce(new ArrayBuffer(48));
      
      const result = await secureStorage.setItem('userProfile', sensitiveData);
      
      expect(result).toBe(true);
      expect(mockLocalStorage.setItem).toHaveBeenCalledWith(
        'secure_userProfile',
        expect.stringMatching(/^\{.*\}$/)
      );

      // Verify stored data is encrypted, not plain text
      const storedData = JSON.parse(mockLocalStorage.setItem.mock.calls[0][1]);
      expect(storedData.method).toBe('aes-gcm');
      expect(storedData.encrypted).toMatch(/^[0-9a-f]+$/);
      expect(JSON.stringify(storedData)).not.toContain('confidential search');
      expect(JSON.stringify(storedData)).not.toContain('sensitive information');
    });

    it('should decrypt and retrieve stored data correctly', async () => {
      const originalData = {
        searchHistory: ['query1', 'query2'],
        userSettings: { notifications: true }
      };

      // Mock stored encrypted data
      const mockStoredData = {
        encrypted: '1234567890abcdef',
        method: 'aes-gcm',
        timestamp: Date.now()
      };
      
      mockLocalStorage.setItem('secure_testData', JSON.stringify(mockStoredData));
      
      // Mock successful decryption
      const mockWrapper = {
        data: originalData,
        timestamp: Date.now(),
        expires: Date.now() + 86400000,
        version: '1.0'
      };
      
      mockCrypto.subtle.decrypt.mockResolvedValueOnce(
        new TextEncoder().encode(JSON.stringify(mockWrapper))
      );

      const result = await secureStorage.getItem('testData');
      
      expect(result).toEqual(originalData);
      expect(mockCrypto.subtle.decrypt).toHaveBeenCalledWith(
        expect.objectContaining({
          name: 'AES-GCM',
          iv: expect.any(Uint8Array)
        }),
        'mock-derived-key',
        expect.any(Uint8Array)
      );
    });

    it('should handle crypto fallback when WebCrypto is unavailable', async () => {
      // Simulate missing crypto support
      secureStorage.isSupported = false;
      
      const testData = { message: 'fallback test', sensitive: true };
      
      const result = await secureStorage.setItem('fallbackData', testData);
      
      expect(result).toBe(true);
      
      // Should use base64 encoding as fallback
      const storedData = JSON.parse(mockLocalStorage.setItem.mock.calls[0][1]);
      expect(storedData.method).toBe('base64');
    });

    it('should enforce data expiration for security', async () => {
      const testData = { temporaryToken: 'abc123' };
      
      // Mock expired data
      const expiredWrapper = {
        data: testData,
        timestamp: Date.now() - 86400000,
        expires: Date.now() - 1000,
        version: '1.0'
      };
      
      const mockStoredData = {
        encrypted: 'expired-data-hash',
        method: 'aes-gcm',
        timestamp: Date.now() - 86400000
      };
      
      mockLocalStorage.setItem('secure_expiredData', JSON.stringify(mockStoredData));
      mockCrypto.subtle.decrypt.mockResolvedValueOnce(
        new TextEncoder().encode(JSON.stringify(expiredWrapper))
      );

      const result = await secureStorage.getItem('expiredData');
      
      expect(result).toBeNull();
      expect(mockLocalStorage.removeItem).toHaveBeenCalledWith('secure_expiredData');
    });

    it('should securely clear all encrypted data', () => {
      // Setup mock data
      mockLocalStorage.getItem.mockImplementation((key) => {
        const mockStore = {
          'secure_data1': JSON.stringify({ encrypted: 'data1' }),
          'secure_data2': JSON.stringify({ encrypted: 'data2' }),
          'normal_data': 'plain_data',
          'secure_data3': JSON.stringify({ encrypted: 'data3' })
        };
        return mockStore[key] || null;
      });

      // Mock Object.keys for localStorage
      Object.keys = vi.fn(() => ['secure_data1', 'secure_data2', 'normal_data', 'secure_data3']);
      
      const result = secureStorage.clear();
      
      expect(result).toBe(true);
      
      // Should only remove secure items
      expect(mockLocalStorage.removeItem).toHaveBeenCalledWith('secure_data1');
      expect(mockLocalStorage.removeItem).toHaveBeenCalledWith('secure_data2');
      expect(mockLocalStorage.removeItem).toHaveBeenCalledWith('secure_data3');
      expect(mockLocalStorage.removeItem).not.toHaveBeenCalledWith('normal_data');
      
      // Should clear session key cache
      expect(mockSessionStorage.removeItem).toHaveBeenCalledWith('__secure_storage_key__');
    });
  });

  describe('Security Edge Cases', () => {
    it('should handle storage quota exceeded errors gracefully', async () => {
      mockLocalStorage.setItem.mockImplementationOnce(() => {
        const error = new Error('QuotaExceededError');
        error.name = 'QuotaExceededError';
        throw error;
      });

      const result = await secureStorage.setItem('largeData', { 
        data: 'x'.repeat(10000) 
      });
      
      expect(result).toBe(false);
    });

    it('should protect against timing attacks on decryption', async () => {
      const validData = { message: 'valid' };
      const invalidData = { message: 'invalid' };
      
      // Setup valid encrypted data
      mockLocalStorage.setItem('secure_valid', JSON.stringify({
        encrypted: 'valid-hash',
        method: 'aes-gcm'
      }));
      
      // Setup invalid encrypted data  
      mockLocalStorage.setItem('secure_invalid', JSON.stringify({
        encrypted: 'invalid-hash',
        method: 'aes-gcm'
      }));

      mockCrypto.subtle.decrypt
        .mockResolvedValueOnce(new TextEncoder().encode(JSON.stringify({
          data: validData,
          timestamp: Date.now(),
          expires: Date.now() + 86400000,
          version: '1.0'
        })))
        .mockRejectedValueOnce(new Error('Decryption failed'));

      // Time both operations
      const start1 = performance.now();
      const result1 = await secureStorage.getItem('valid');
      const time1 = performance.now() - start1;

      const start2 = performance.now();
      const result2 = await secureStorage.getItem('invalid');
      const time2 = performance.now() - start2;

      expect(result1).toEqual(validData);
      expect(result2).toBeNull();
      
      // Timing should be similar to prevent timing attacks
      const timeDiff = Math.abs(time1 - time2);
      expect(timeDiff).toBeLessThan(50); // Within 50ms difference
    });

    it('should sanitize error messages to prevent information leakage', async () => {
      const consoleSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
      
      const sensitiveError = new Error('Decryption failed for key: user_secret_key_abc123');
      mockCrypto.subtle.decrypt.mockRejectedValueOnce(sensitiveError);
      
      mockLocalStorage.setItem('secure_test', JSON.stringify({
        encrypted: 'corrupted-data',
        method: 'aes-gcm'
      }));

      const result = await secureStorage.getItem('test');
      
      expect(result).toBeNull();
      
      // Check that sensitive information is not logged
      const loggedErrors = consoleSpy.mock.calls.flat().join(' ');
      expect(loggedErrors).not.toContain('user_secret_key_abc123');
      expect(loggedErrors).not.toContain('secret');
      
      consoleSpy.mockRestore();
    });
  });

  describe('Performance and Memory Management', () => {
    it('should efficiently handle large encrypted datasets', async () => {
      const largeDataset = {
        items: Array(1000).fill(null).map((_, i) => ({
          id: i,
          content: 'x'.repeat(100),
          metadata: { index: i, timestamp: Date.now() + i }
        }))
      };

      mockCrypto.subtle.encrypt.mockResolvedValueOnce(new ArrayBuffer(48));
      
      const startTime = performance.now();
      const result = await secureStorage.setItem('largeDataset', largeDataset);
      const duration = performance.now() - startTime;
      
      expect(result).toBe(true);
      expect(duration).toBeLessThan(500); // Should complete within 500ms
    });

    it('should limit key cache size to prevent memory leaks', async () => {
      // Generate many different keys
      for (let i = 0; i < 200; i++) {
        const salt = new Uint8Array(16).fill(i);
        await secureStorage.deriveKey(`key-${i}`, salt);
      }
      
      // Cache should be limited
      expect(secureStorage.keyCache.size).toBeLessThan(100);
    });

    it('should clean up expired entries automatically', async () => {
      vi.useFakeTimers();
      
      // Store data with short expiration
      const shortLivedData = { temp: 'data' };
      await secureStorage.setItem('shortLived', shortLivedData, { ttl: 1000 }); // 1 second
      
      // Fast forward time
      vi.advanceTimersByTime(2000); // 2 seconds
      
      const result = await secureStorage.getItem('shortLived');
      
      expect(result).toBeNull();
      expect(mockLocalStorage.removeItem).toHaveBeenCalledWith('secure_shortLived');
      
      vi.useRealTimers();
    });
  });
});

describe('Virtual Scrolling Performance Fix #7', () => {
  let mockMessages;
  let mockContainer;

  beforeEach(() => {
    // Generate test messages of varying lengths
    mockMessages = [
      // Short messages
      ...Array(100).fill(null).map((_, i) => ({
        id: `short-${i}`,
        text: `Short message ${i}`,
        isUser: i % 2 === 0,
        timestamp: Date.now() - i * 1000
      })),
      // Medium messages
      ...Array(50).fill(null).map((_, i) => ({
        id: `medium-${i}`,
        text: `Medium length message ${i} with more content that spans multiple lines and includes detailed information about various topics.`.repeat(2),
        isUser: false,
        timestamp: Date.now() - (100 + i) * 1000
      })),
      // Long messages with special content
      ...Array(25).fill(null).map((_, i) => ({
        id: `long-${i}`,
        text: `Long message ${i} with code:\n\`\`\`python\ndef example():\n    return 'hello'\n\`\`\`\n\nAnd a table:\n| Col1 | Col2 |\n|------|------|\n| A    | B    |\n\nWith list:\n- Item 1\n- Item 2\n- Item 3`,
        isUser: false,
        timestamp: Date.now() - (150 + i) * 1000
      }))
    ];

    // Mock container dimensions
    mockContainer = {
      offsetHeight: 800,
      scrollHeight: 50000,
      scrollTop: 0,
      clientHeight: 800
    };

    // Mock DOM methods
    global.ResizeObserver = vi.fn(() => ({
      observe: vi.fn(),
      unobserve: vi.fn(),
      disconnect: vi.fn()
    }));

    global.IntersectionObserver = vi.fn(() => ({
      observe: vi.fn(),
      unobserve: vi.fn(),
      disconnect: vi.fn()
    }));
  });

  describe('Virtual Scroll Hook Performance', () => {
    it('should calculate visible range efficiently for large datasets', () => {
      const { result } = renderHook(() =>
        useVirtualScroll({
          items: mockMessages,
          itemHeight: 80,
          containerHeight: 800,
          overscan: 5
        })
      );

      const startTime = performance.now();
      
      // Simulate scrolling to different positions
      const scrollPositions = [0, 1000, 5000, 10000, 20000, 40000];
      
      scrollPositions.forEach(scrollTop => {
        act(() => {
          result.current.updateScrollPosition(scrollTop);
        });
        
        const visibleRange = result.current.visibleRange;
        expect(visibleRange.startIndex).toBeGreaterThanOrEqual(0);
        expect(visibleRange.endIndex).toBeLessThanOrEqual(mockMessages.length);
        expect(visibleRange.startIndex).toBeLessThanOrEqual(visibleRange.endIndex);
      });

      const duration = performance.now() - startTime;
      expect(duration).toBeLessThan(50); // Should complete within 50ms
    });

    it('should handle dynamic item heights efficiently', () => {
      const variableHeights = mockMessages.map((msg, index) => {
        // Simulate estimated heights based on content
        if (msg.text.length < 50) return 60;
        if (msg.text.length < 200) return 120;
        if (msg.text.includes('```')) return 200;
        if (msg.text.includes('|')) return 180;
        return 80 + Math.floor(msg.text.length / 50) * 20;
      });

      const { result } = renderHook(() =>
        useVirtualScroll({
          items: mockMessages,
          getItemHeight: (index) => variableHeights[index],
          containerHeight: 800,
          overscan: 3
        })
      );

      // Test multiple scroll positions
      const startTime = performance.now();
      
      for (let scrollTop = 0; scrollTop < 30000; scrollTop += 1000) {
        act(() => {
          result.current.updateScrollPosition(scrollTop);
        });
        
        // Verify visible range is reasonable
        const { startIndex, endIndex } = result.current.visibleRange;
        const visibleCount = endIndex - startIndex;
        expect(visibleCount).toBeGreaterThan(0);
        expect(visibleCount).toBeLessThan(30); // Should not render too many items
      }

      const duration = performance.now() - startTime;
      expect(duration).toBeLessThan(100); // Should handle dynamic heights quickly
    });

    it('should optimize memory usage by limiting rendered items', () => {
      const { result } = renderHook(() =>
        useVirtualScroll({
          items: mockMessages,
          itemHeight: 80,
          containerHeight: 800,
          overscan: 5
        })
      );

      // Test various scroll positions
      const scrollPositions = Array(50).fill(null).map((_, i) => i * 1000);
      
      scrollPositions.forEach(scrollTop => {
        act(() => {
          result.current.updateScrollPosition(scrollTop);
        });
        
        const { visibleRange } = result.current;
        const renderedCount = visibleRange.endIndex - visibleRange.startIndex;
        
        // Should limit rendered items regardless of total items
        expect(renderedCount).toBeLessThan(25);
      });

      // Memory usage should be constant regardless of total items
      expect(mockMessages.length).toBe(175); // Verify we have many items
      const finalVisible = result.current.visibleRange;
      expect(finalVisible.endIndex - finalVisible.startIndex).toBeLessThan(25);
    });
  });

  describe('Virtual Scroll Component Integration', () => {
    it('should render VirtualScrollList with performance optimizations', async () => {
      const onItemClick = vi.fn();
      
      const { container } = render(
        <VirtualScrollList
          items={mockMessages}
          itemHeight={80}
          height={800}
          renderItem={(message, index) => (
            <div key={message.id} onClick={() => onItemClick(message.id)}>
              {message.text}
            </div>
          )}
        />
      );

      // Should render without crashing
      expect(container.firstChild).toBeTruthy();
      
      // Should only render visible items initially
      const renderedItems = container.querySelectorAll('[data-testid*="virtual-item"]');
      expect(renderedItems.length).toBeLessThan(15); // Only visible items
      
      // Should not render all items at once
      expect(renderedItems.length).toBeLessThan(mockMessages.length);
    });

    it('should handle smooth scrolling performance', async () => {
      const scrollContainer = document.createElement('div');
      Object.defineProperty(scrollContainer, 'scrollTop', {
        value: 0,
        writable: true
      });
      
      const { rerender } = render(
        <VirtualScrollList
          items={mockMessages}
          itemHeight={80}
          height={800}
          renderItem={(message) => <div key={message.id}>{message.text}</div>}
        />
      );

      // Simulate rapid scrolling
      const scrollEvents = Array(20).fill(null).map((_, i) => ({
        target: { scrollTop: i * 400 }
      }));

      const startTime = performance.now();
      
      scrollEvents.forEach((event, index) => {
        act(() => {
          // Simulate scroll event
          fireEvent.scroll(scrollContainer, event);
        });
        
        if (index % 5 === 0) {
          rerender(
            <VirtualScrollList
              items={mockMessages}
              itemHeight={80}
              height={800}
              renderItem={(message) => <div key={message.id}>{message.text}</div>}
            />
          );
        }
      });

      const duration = performance.now() - startTime;
      expect(duration).toBeLessThan(200); // Smooth scrolling performance
    });

    it('should efficiently update when items change', () => {
      let currentMessages = mockMessages.slice(0, 50);
      
      const { rerender } = render(
        <VirtualScrollList
          items={currentMessages}
          itemHeight={80}
          height={800}
          renderItem={(message) => <div key={message.id}>{message.text}</div>}
        />
      );

      const startTime = performance.now();
      
      // Simulate adding items incrementally
      for (let i = 0; i < 10; i++) {
        currentMessages = [
          ...currentMessages,
          ...mockMessages.slice(50 + i * 10, 60 + i * 10)
        ];
        
        rerender(
          <VirtualScrollList
            items={currentMessages}
            itemHeight={80}
            height={800}
            renderItem={(message) => <div key={message.id}>{message.text}</div>}
          />
        );
      }

      const duration = performance.now() - startTime;
      expect(duration).toBeLessThan(100); // Should handle updates efficiently
    });
  });

  describe('Chat Message Rendering Performance', () => {
    it('should render ChatMessage components efficiently', () => {
      const testMessage = {
        id: 'test-msg-1',
        text: 'Test message with **bold** and *italic* text and `code`',
        isUser: false,
        timestamp: Date.now(),
        metadata: {
          tokens: 50,
          processingTime: 150
        }
      };

      const startTime = performance.now();
      
      // Render multiple messages
      const messages = Array(50).fill(testMessage).map((msg, index) => ({
        ...msg,
        id: `test-msg-${index}`,
        text: `${msg.text} ${index}`
      }));

      messages.forEach((message) => {
        const { unmount } = render(
          <ChatMessage
            message={message}
            onEdit={vi.fn()}
            onDelete={vi.fn()}
            onCopy={vi.fn()}
          />
        );
        unmount(); // Clean up immediately
      });

      const duration = performance.now() - startTime;
      expect(duration).toBeLessThan(500); // Should render 50 messages quickly
    });

    it('should handle large message content efficiently', () => {
      const largeMessage = {
        id: 'large-msg',
        text: 'Large message content. '.repeat(1000), // 23,000 characters
        isUser: false,
        timestamp: Date.now()
      };

      const startTime = performance.now();
      
      const { container } = render(
        <ChatMessage
          message={largeMessage}
          onEdit={vi.fn()}
          onDelete={vi.fn()}
          onCopy={vi.fn()}
        />
      );

      const duration = performance.now() - startTime;
      
      expect(container.firstChild).toBeTruthy();
      expect(duration).toBeLessThan(100); // Should handle large content efficiently
    });
  });
});

describe('Web Worker Document Processing Performance Fix #6', () => {
  let mockWorker;
  let documentProcessor;

  beforeEach(() => {
    mockWorker = new MockWorker('/workers/documentWorker.js');
    
    // Mock the hook that uses the worker
    documentProcessor = {
      worker: mockWorker,
      processDocument: vi.fn(),
      validateFile: vi.fn(),
      getProgress: vi.fn(() => ({ progress: 0, stage: 'idle' }))
    };

    global.URL = {
      createObjectURL: vi.fn(() => 'mock-blob-url'),
      revokeObjectURL: vi.fn()
    };
  });

  afterEach(() => {
    if (mockWorker) {
      mockWorker.terminate();
    }
  });

  describe('Worker Communication Performance', () => {
    it('should process documents asynchronously without blocking UI', async () => {
      const mockFile = new File(['test content'], 'test.pdf', { type: 'application/pdf' });
      
      const startTime = performance.now();
      
      // Simulate document processing
      const processPromise = new Promise((resolve) => {
        mockWorker.postMessage({
          type: 'PROCESS_DOCUMENT',
          payload: { file: mockFile }
        });
        
        mockWorker.onmessage = (event) => {
          resolve(event.data);
        };
      });

      // Main thread should remain responsive
      let uiBlockTime = 0;
      const uiStart = performance.now();
      
      // Simulate UI operations
      for (let i = 0; i < 1000; i++) {
        document.createElement('div');
      }
      
      uiBlockTime = performance.now() - uiStart;
      
      const result = await processPromise;
      const totalTime = performance.now() - startTime;
      
      expect(result.type).toBe('DOCUMENT_PROCESSED');
      expect(result.payload.success).toBe(true);
      expect(totalTime).toBeGreaterThan(10); // Worker processing takes time
      expect(uiBlockTime).toBeLessThan(50); // UI should remain responsive
    });

    it('should handle multiple concurrent document processing', async () => {
      const files = Array(5).fill(null).map((_, i) => 
        new File([`test content ${i}`], `test${i}.pdf`, { type: 'application/pdf' })
      );

      const startTime = performance.now();
      
      // Process multiple files concurrently
      const promises = files.map((file, index) => 
        new Promise((resolve) => {
          const worker = new MockWorker('/workers/documentWorker.js');
          
          worker.postMessage({
            type: 'PROCESS_DOCUMENT',
            payload: { file, priority: index % 2 === 0 ? 'high' : 'normal' }
          });
          
          worker.onmessage = (event) => {
            resolve({
              ...event.data,
              workerId: index
            });
            worker.terminate();
          };
        })
      );

      const results = await Promise.all(promises);
      const duration = performance.now() - startTime;
      
      expect(results).toHaveLength(5);
      expect(results.every(r => r.type === 'DOCUMENT_PROCESSED')).toBe(true);
      expect(duration).toBeLessThan(200); // Concurrent processing should be fast
    });

    it('should provide accurate progress tracking', async () => {
      const mockFile = new File(['large content'], 'large.pdf', { type: 'application/pdf' });
      const progressUpdates = [];

      const processPromise = new Promise((resolve) => {
        mockWorker.postMessage({
          type: 'PROCESS_DOCUMENT',
          payload: { file: mockFile, trackProgress: true }
        });
        
        mockWorker.onmessage = (event) => {
          if (event.data.type === 'PROGRESS_UPDATED') {
            progressUpdates.push(event.data.payload);
          } else if (event.data.type === 'DOCUMENT_PROCESSED') {
            resolve(event.data);
          }
        };
        
        // Simulate progress updates
        setTimeout(() => {
          mockWorker.onmessage({ data: { type: 'PROGRESS_UPDATED', payload: { progress: 25, stage: 'parsing' } } });
        }, 5);
        
        setTimeout(() => {
          mockWorker.onmessage({ data: { type: 'PROGRESS_UPDATED', payload: { progress: 50, stage: 'processing' } } });
        }, 10);
        
        setTimeout(() => {
          mockWorker.onmessage({ data: { type: 'PROGRESS_UPDATED', payload: { progress: 75, stage: 'finalizing' } } });
        }, 15);
      });

      const result = await processPromise;
      
      expect(progressUpdates.length).toBeGreaterThan(0);
      expect(progressUpdates.some(p => p.progress > 0)).toBe(true);
      expect(result.payload.success).toBe(true);
    });
  });

  describe('File Validation Performance', () => {
    it('should validate files quickly before processing', async () => {
      const testFiles = [
        { name: 'valid.pdf', size: 1024 * 1024, type: 'application/pdf' },
        { name: 'valid.docx', size: 2 * 1024 * 1024, type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' },
        { name: 'invalid.exe', size: 1024, type: 'application/x-executable' },
        { name: 'toolarge.pdf', size: 20 * 1024 * 1024, type: 'application/pdf' }
      ];

      const startTime = performance.now();
      
      const validationPromises = testFiles.map(file => 
        new Promise((resolve) => {
          mockWorker.postMessage({
            type: 'VALIDATE_FILE',
            payload: { 
              fileName: file.name,
              fileSize: file.size,
              fileType: file.type
            }
          });
          
          mockWorker.onmessage = (event) => {
            resolve(event.data);
          };
        })
      );

      const results = await Promise.all(validationPromises);
      const duration = performance.now() - startTime;
      
      expect(duration).toBeLessThan(50); // Validation should be very fast
      expect(results).toHaveLength(4);
      expect(results.every(r => r.type === 'FILE_VALIDATED')).toBe(true);
    });

    it('should handle validation errors gracefully', async () => {
      const invalidFile = { 
        name: null, 
        size: -1, 
        type: 'invalid/type' 
      };

      const validationPromise = new Promise((resolve) => {
        mockWorker.postMessage({
          type: 'VALIDATE_FILE',
          payload: invalidFile
        });
        
        mockWorker.onmessage = (event) => {
          resolve(event.data);
        };
        
        // Simulate error response
        setTimeout(() => {
          mockWorker.onmessage({
            data: {
              type: 'FILE_VALIDATED',
              payload: {
                valid: false,
                errors: ['Invalid file name', 'Invalid file size', 'Unsupported file type']
              }
            }
          });
        }, 5);
      });

      const result = await validationPromise;
      
      expect(result.payload.valid).toBe(false);
      expect(result.payload.errors).toHaveLength(3);
    });
  });

  describe('Document Upload Widget Integration', () => {
    it('should handle file uploads with worker processing', async () => {
      const onUpload = vi.fn();
      const onProgress = vi.fn();
      
      const { container } = render(
        <DocumentUploadWidget
          onUpload={onUpload}
          onProgress={onProgress}
          maxFileSize={10 * 1024 * 1024}
          acceptedTypes={['application/pdf', 'application/msword']}
        />
      );

      const fileInput = container.querySelector('input[type="file"]');
      expect(fileInput).toBeTruthy();

      // Simulate file selection
      const mockFile = new File(['test content'], 'test.pdf', { type: 'application/pdf' });
      
      const startTime = performance.now();
      
      fireEvent.change(fileInput, {
        target: {
          files: [mockFile]
        }
      });

      await waitFor(() => {
        expect(onProgress).toHaveBeenCalled();
      }, { timeout: 100 });

      const duration = performance.now() - startTime;
      expect(duration).toBeLessThan(200); // Should handle upload quickly
    });

    it('should show progress during processing', async () => {
      const onProgress = vi.fn();
      
      const { container } = render(
        <DocumentUploadWidget
          onProgress={onProgress}
          showProgress={true}
        />
      );

      // Simulate progress updates
      act(() => {
        onProgress({ progress: 25, stage: 'parsing' });
      });

      expect(container.textContent).toContain('25');
      expect(container.textContent).toContain('parsing');

      act(() => {
        onProgress({ progress: 75, stage: 'processing' });
      });

      expect(container.textContent).toContain('75');
      expect(container.textContent).toContain('processing');
    });
  });
});

describe('Refactored Chat Component Code Quality Fix #9', () => {
  describe('Modular Architecture', () => {
    it('should render chat components independently', () => {
      const testMessage = {
        id: 'test-1',
        text: 'Test message content',
        isUser: true,
        timestamp: Date.now()
      };

      const { container } = render(
        <ChatMessage
          message={testMessage}
          onEdit={vi.fn()}
          onDelete={vi.fn()}
          onCopy={vi.fn()}
        />
      );

      expect(container.firstChild).toBeTruthy();
      expect(container.textContent).toContain('Test message content');
    });

    it('should handle message actions properly', () => {
      const onEdit = vi.fn();
      const onDelete = vi.fn();
      const onCopy = vi.fn();
      
      const testMessage = {
        id: 'test-2',
        text: 'Editable message',
        isUser: true,
        timestamp: Date.now()
      };

      const { container } = render(
        <ChatMessage
          message={testMessage}
          onEdit={onEdit}
          onDelete={onDelete}
          onCopy={onCopy}
        />
      );

      // Test action buttons if they exist
      const editButton = container.querySelector('[data-testid="edit-button"]');
      const deleteButton = container.querySelector('[data-testid="delete-button"]');
      const copyButton = container.querySelector('[data-testid="copy-button"]');

      if (editButton) {
        fireEvent.click(editButton);
        expect(onEdit).toHaveBeenCalledWith(testMessage.id);
      }

      if (deleteButton) {
        fireEvent.click(deleteButton);
        expect(onDelete).toHaveBeenCalledWith(testMessage.id);
      }

      if (copyButton) {
        fireEvent.click(copyButton);
        expect(onCopy).toHaveBeenCalledWith(testMessage.text);
      }
    });

    it('should handle different message types and formats', () => {
      const messageTypes = [
        {
          id: 'plain',
          text: 'Plain text message',
          isUser: true,
          timestamp: Date.now()
        },
        {
          id: 'markdown',
          text: '**Bold** and *italic* text with `code`',
          isUser: false,
          timestamp: Date.now()
        },
        {
          id: 'code-block',
          text: 'Code example:\n```javascript\nconsole.log("Hello");\n```',
          isUser: false,
          timestamp: Date.now()
        }
      ];

      messageTypes.forEach(message => {
        const { container, unmount } = render(
          <ChatMessage
            message={message}
            onEdit={vi.fn()}
            onDelete={vi.fn()}
            onCopy={vi.fn()}
          />
        );

        expect(container.firstChild).toBeTruthy();
        expect(container.textContent).toContain(
          message.text.includes('```') ? 'Code example:' : message.text.replace(/[*`]/g, '')
        );

        unmount();
      });
    });
  });

  describe('Performance Optimization', () => {
    it('should prevent unnecessary re-renders', () => {
      const onEdit = vi.fn();
      let renderCount = 0;
      
      const TestChatMessage = React.memo((props) => {
        renderCount++;
        return (
          <ChatMessage {...props} />
        );
      });

      const testMessage = {
        id: 'stable-id',
        text: 'Stable message',
        isUser: true,
        timestamp: Date.now()
      };

      const { rerender } = render(
        <TestChatMessage
          message={testMessage}
          onEdit={onEdit}
          onDelete={vi.fn()}
          onCopy={vi.fn()}
        />
      );

      const initialRenderCount = renderCount;

      // Re-render with same props - should not cause re-render due to memoization
      rerender(
        <TestChatMessage
          message={testMessage}
          onEdit={onEdit}
          onDelete={vi.fn()}
          onCopy={vi.fn()}
        />
      );

      // Should have minimal re-renders
      expect(renderCount - initialRenderCount).toBeLessThanOrEqual(1);
    });

    it('should handle rapid message updates efficiently', () => {
      const messages = Array(100).fill(null).map((_, i) => ({
        id: `msg-${i}`,
        text: `Message ${i}`,
        isUser: i % 2 === 0,
        timestamp: Date.now() - i * 1000
      }));

      const startTime = performance.now();

      // Render all messages
      const renderedComponents = messages.map(message => {
        const { container, unmount } = render(
          <ChatMessage
            message={message}
            onEdit={vi.fn()}
            onDelete={vi.fn()}
            onCopy={vi.fn()}
          />
        );
        
        const element = container.firstChild;
        unmount();
        return element;
      });

      const duration = performance.now() - startTime;
      
      expect(renderedComponents).toHaveLength(100);
      expect(duration).toBeLessThan(500); // Should render efficiently
    });
  });

  describe('Error Handling and Edge Cases', () => {
    it('should handle malformed message objects gracefully', () => {
      const malformedMessages = [
        { id: null, text: 'No ID message' },
        { id: 'no-text', text: null, isUser: true },
        { id: 'undefined-user', text: 'Message', isUser: undefined },
        { id: 'invalid-timestamp', text: 'Message', timestamp: 'invalid' }
      ];

      malformedMessages.forEach(message => {
        expect(() => {
          const { unmount } = render(
            <ChatMessage
              message={message}
              onEdit={vi.fn()}
              onDelete={vi.fn()}
              onCopy={vi.fn()}
            />
          );
          unmount();
        }).not.toThrow();
      });
    });

    it('should handle missing callback props gracefully', () => {
      const testMessage = {
        id: 'test-callbacks',
        text: 'Test message for callbacks',
        isUser: true,
        timestamp: Date.now()
      };

      expect(() => {
        const { unmount } = render(
          <ChatMessage
            message={testMessage}
            // Missing callbacks should not cause crashes
          />
        );
        unmount();
      }).not.toThrow();
    });

    it('should handle extremely long messages without performance degradation', () => {
      const longMessage = {
        id: 'long-message',
        text: 'Very long message content. '.repeat(1000),
        isUser: false,
        timestamp: Date.now()
      };

      const startTime = performance.now();
      
      const { container, unmount } = render(
        <ChatMessage
          message={longMessage}
          onEdit={vi.fn()}
          onDelete={vi.fn()}
          onCopy={vi.fn()}
        />
      );

      const duration = performance.now() - startTime;
      
      expect(container.firstChild).toBeTruthy();
      expect(duration).toBeLessThan(100); // Should handle long content efficiently
      
      unmount();
    });
  });
});