/**
 * Comprehensive test suite for Secure Storage System
 * Tests AES-GCM encryption, key management, and React hooks integration
 */

import { describe, it, expect, beforeEach, afterEach, vi, beforeAll, afterAll } from 'vitest';
import { SecureStorage } from '../utils/secureStorage';
import { useSecureStorage, useSecureQueryHistory } from '../hooks/useSecureStorage';
import { renderHook, act, waitFor } from '@testing-library/react';

// Mock crypto API for testing
const mockCrypto = {
  getRandomValues: vi.fn((arr) => {
    for (let i = 0; i < arr.length; i++) {
      arr[i] = Math.floor(Math.random() * 256);
    }
    return arr;
  }),
  subtle: {
    importKey: vi.fn(() => Promise.resolve('mock-key-material')),
    deriveKey: vi.fn(() => Promise.resolve('mock-derived-key')),
    encrypt: vi.fn(() => Promise.resolve(new ArrayBuffer(32))),
    decrypt: vi.fn(() => Promise.resolve(new ArrayBuffer(16)))
  }
};

// Mock TextEncoder/TextDecoder
const mockTextEncoder = vi.fn(() => ({
  encode: vi.fn((str) => new Uint8Array(Buffer.from(str, 'utf8')))
}));

const mockTextDecoder = vi.fn(() => ({
  decode: vi.fn((buffer) => Buffer.from(buffer).toString('utf8'))
}));

// Mock localStorage
const mockLocalStorage = (() => {
  let store = {};
  return {
    getItem: vi.fn((key) => store[key] || null),
    setItem: vi.fn((key, value) => {
      store[key] = value.toString();
    }),
    removeItem: vi.fn((key) => {
      delete store[key];
    }),
    clear: vi.fn(() => {
      store = {};
    }),
    get length() {
      return Object.keys(store).length;
    },
    key: vi.fn((i) => Object.keys(store)[i] || null),
    // Helper to access store for testing
    __getStore: () => ({ ...store }),
    __setStore: (newStore) => { store = newStore; }
  };
})();

// Mock sessionStorage
const mockSessionStorage = (() => {
  let store = {};
  return {
    getItem: vi.fn((key) => store[key] || null),
    setItem: vi.fn((key, value) => {
      store[key] = value.toString();
    }),
    removeItem: vi.fn((key) => {
      delete store[key];
    }),
    clear: vi.fn(() => {
      store = {};
    }),
    __getStore: () => ({ ...store }),
    __setStore: (newStore) => { store = newStore; }
  };
})();

describe('SecureStorage Core Functionality', () => {
  let secureStorage;

  beforeAll(() => {
    // Setup global mocks
    global.window = {
      crypto: mockCrypto,
      localStorage: mockLocalStorage,
      sessionStorage: mockSessionStorage
    };
    global.TextEncoder = mockTextEncoder;
    global.TextDecoder = mockTextDecoder;
    global.btoa = vi.fn((str) => Buffer.from(str).toString('base64'));
    global.atob = vi.fn((b64) => Buffer.from(b64, 'base64').toString());
  });

  beforeEach(() => {
    // Reset all mocks
    vi.clearAllMocks();
    mockLocalStorage.clear();
    mockSessionStorage.clear();
    
    // Create fresh instance
    secureStorage = new SecureStorage();
  });

  describe('Initialization and Crypto Support', () => {
    it('should detect crypto support correctly', () => {
      expect(secureStorage.isSupported).toBe(true);
      expect(secureStorage.algorithm).toBe('AES-GCM');
      expect(secureStorage.keyLength).toBe(256);
    });

    it('should handle missing crypto API gracefully', () => {
      const originalCrypto = global.window.crypto;
      global.window.crypto = undefined;
      
      const noкриптоStorage = new SecureStorage();
      expect(noкриптоStorage.isSupported).toBe(false);
      
      global.window.crypto = originalCrypto;
    });

    it('should initialize with proper algorithm parameters', () => {
      expect(secureStorage.ivLength).toBe(12); // GCM standard
      expect(secureStorage.saltLength).toBe(16);
      expect(secureStorage.tagLength).toBe(16);
    });
  });

  describe('Key Management', () => {
    it('should generate secure master key for session', () => {
      const masterKey1 = secureStorage.getMasterKey();
      const masterKey2 = secureStorage.getMasterKey();
      
      // Should return same key within session
      expect(masterKey1).toBe(masterKey2);
      expect(typeof masterKey1).toBe('string');
      expect(masterKey1.length).toBe(64); // 32 bytes hex encoded
    });

    it('should generate different keys for different sessions', () => {
      const key1 = secureStorage.getMasterKey();
      
      // Clear session storage to simulate new session
      mockSessionStorage.clear();
      
      const key2 = secureStorage.getMasterKey();
      
      expect(key1).not.toBe(key2);
    });

    it('should generate secure salt and IV', () => {
      const salt = secureStorage.generateSalt();
      const iv = secureStorage.generateIV();
      
      expect(salt).toBeInstanceOf(Uint8Array);
      expect(iv).toBeInstanceOf(Uint8Array);
      expect(salt.length).toBe(16);
      expect(iv.length).toBe(12);
      
      expect(mockCrypto.getRandomValues).toHaveBeenCalledTimes(2);
    });

    it('should derive keys with PBKDF2', async () => {
      const masterKey = 'test-master-key';
      const salt = new Uint8Array(16).fill(1);
      
      const derivedKey = await secureStorage.deriveKey(masterKey, salt);
      
      expect(mockCrypto.subtle.importKey).toHaveBeenCalledWith(
        'raw',
        expect.any(Uint8Array),
        { name: 'PBKDF2' },
        false,
        ['deriveBits', 'deriveKey']
      );
      
      expect(mockCrypto.subtle.deriveKey).toHaveBeenCalledWith(
        {
          name: 'PBKDF2',
          salt: salt,
          iterations: 100000,
          hash: 'SHA-256'
        },
        'mock-key-material',
        {
          name: 'AES-GCM',
          length: 256
        },
        false,
        ['encrypt', 'decrypt']
      );
    });

    it('should cache derived keys for performance', async () => {
      const masterKey = 'test-key';
      const salt = new Uint8Array(16).fill(1);
      
      const key1 = await secureStorage.deriveKey(masterKey, salt);
      const key2 = await secureStorage.deriveKey(masterKey, salt);
      
      expect(key1).toBe(key2);
      // Should only call crypto API once due to caching
      expect(mockCrypto.subtle.importKey).toHaveBeenCalledTimes(1);
    });
  });

  describe('Encryption and Decryption', () => {
    it('should encrypt data with AES-GCM', async () => {
      const testData = { message: 'secret data', timestamp: Date.now() };
      const masterKey = 'test-encryption-key';
      
      // Mock successful encryption
      mockCrypto.subtle.encrypt.mockResolvedValueOnce(new ArrayBuffer(48));
      
      const result = await secureStorage.encryptData(testData, masterKey);
      
      expect(result.method).toBe('aes-gcm');
      expect(typeof result.encrypted).toBe('string');
      expect(result.encrypted).toMatch(/^[0-9a-f]+$/); // Hex string
      
      expect(mockCrypto.subtle.encrypt).toHaveBeenCalledWith(
        {
          name: 'AES-GCM',
          iv: expect.any(Uint8Array)
        },
        'mock-derived-key',
        expect.any(Uint8Array)
      );
    });

    it('should decrypt AES-GCM encrypted data', async () => {
      const originalData = { secret: 'test data' };
      const encryptedData = {
        encrypted: '0102030405060708090a0b0c0d0e0f10' + // salt (16 bytes)
                   '111213141516171819202122232425262728' + // iv (12 bytes)  
                   '292a2b2c2d2e2f303132333435363738', // encrypted data
        method: 'aes-gcm'
      };
      
      // Mock successful decryption
      const mockDecryptedBuffer = new TextEncoder().encode(JSON.stringify(originalData));
      mockCrypto.subtle.decrypt.mockResolvedValueOnce(mockDecryptedBuffer);
      
      const result = await secureStorage.decryptData(encryptedData, 'test-key');
      
      expect(result).toEqual(originalData);
      expect(mockCrypto.subtle.decrypt).toHaveBeenCalledWith(
        {
          name: 'AES-GCM',
          iv: expect.any(Uint8Array)
        },
        'mock-derived-key',
        expect.any(Uint8Array)
      );
    });

    it('should handle encryption failures gracefully', async () => {
      mockCrypto.subtle.encrypt.mockRejectedValueOnce(new Error('Encryption failed'));
      
      await expect(
        secureStorage.encryptData({ test: 'data' }, 'key')
      ).rejects.toThrow('Failed to encrypt data');
    });

    it('should handle decryption failures gracefully', async () => {
      const corruptedData = {
        encrypted: 'invalid-hex-data',
        method: 'aes-gcm'
      };
      
      mockCrypto.subtle.decrypt.mockRejectedValueOnce(new Error('Decryption failed'));
      
      const result = await secureStorage.decryptData(corruptedData, 'key');
      expect(result).toBeNull();
    });

    it('should fallback to base64 when crypto is unavailable', async () => {
      secureStorage.isSupported = false;
      
      const testData = { message: 'fallback test' };
      const result = await secureStorage.encryptData(testData, 'key');
      
      expect(result.method).toBe('base64');
      expect(global.btoa).toHaveBeenCalledWith(JSON.stringify(testData));
    });

    it('should decrypt base64 fallback data', async () => {
      const testData = { message: 'fallback test' };
      const base64Data = {
        encrypted: Buffer.from(JSON.stringify(testData)).toString('base64'),
        method: 'base64'
      };
      
      const result = await secureStorage.decryptData(base64Data, 'key');
      
      expect(result).toEqual(testData);
      expect(global.atob).toHaveBeenCalledWith(base64Data.encrypted);
    });
  });

  describe('Storage Operations', () => {
    it('should store data with expiration wrapper', async () => {
      const testData = { message: 'test storage' };
      
      // Mock successful encryption
      mockCrypto.subtle.encrypt.mockResolvedValueOnce(new ArrayBuffer(48));
      
      const result = await secureStorage.setItem('test-key', testData);
      
      expect(result).toBe(true);
      expect(mockLocalStorage.setItem).toHaveBeenCalledWith(
        'secure_test-key',
        expect.stringMatching(/^\{.*\}$/) // JSON string
      );
      
      // Verify stored data structure
      const storedData = JSON.parse(mockLocalStorage.setItem.mock.calls[0][1]);
      expect(storedData).toHaveProperty('encrypted');
      expect(storedData).toHaveProperty('method');
      expect(storedData).toHaveProperty('timestamp');
    });

    it('should retrieve and decrypt stored data', async () => {
      const testData = { message: 'retrieved data' };
      const mockStoredData = {
        encrypted: 'mock-encrypted-data',
        method: 'aes-gcm',
        timestamp: Date.now()
      };
      
      // Mock stored data in localStorage
      mockLocalStorage.setItem('secure_test-key', JSON.stringify(mockStoredData));
      
      // Mock successful decryption
      const mockDecryptedBuffer = new TextEncoder().encode(JSON.stringify({
        data: testData,
        timestamp: Date.now(),
        expires: Date.now() + 86400000, // 1 day
        version: '1.0'
      }));
      mockCrypto.subtle.decrypt.mockResolvedValueOnce(mockDecryptedBuffer);
      
      const result = await secureStorage.getItem('test-key');
      
      expect(result).toEqual(testData);
      expect(mockLocalStorage.getItem).toHaveBeenCalledWith('secure_test-key');
    });

    it('should return null for non-existent items', async () => {
      mockLocalStorage.getItem.mockReturnValueOnce(null);
      
      const result = await secureStorage.getItem('non-existent');
      
      expect(result).toBeNull();
    });

    it('should handle expired data by removing it', async () => {
      const expiredWrapper = {
        data: { message: 'expired' },
        timestamp: Date.now() - 86400000, // 1 day ago
        expires: Date.now() - 1000, // Expired 1 second ago
        version: '1.0'
      };
      
      const mockStoredData = {
        encrypted: 'mock-encrypted-data',
        method: 'aes-gcm',
        timestamp: Date.now()
      };
      
      mockLocalStorage.setItem('secure_expired-key', JSON.stringify(mockStoredData));
      
      // Mock decryption returning expired data
      const mockDecryptedBuffer = new TextEncoder().encode(JSON.stringify(expiredWrapper));
      mockCrypto.subtle.decrypt.mockResolvedValueOnce(mockDecryptedBuffer);
      
      const result = await secureStorage.getItem('expired-key');
      
      expect(result).toBeNull();
      expect(mockLocalStorage.removeItem).toHaveBeenCalledWith('secure_expired-key');
    });

    it('should remove items correctly', () => {
      const result = secureStorage.removeItem('test-key');
      
      expect(result).toBe(true);
      expect(mockLocalStorage.removeItem).toHaveBeenCalledWith('secure_test-key');
    });

    it('should clear all secure storage items', () => {
      // Setup some mock data
      mockLocalStorage.__setStore({
        'secure_item1': 'data1',
        'secure_item2': 'data2',
        'normal_item': 'normal',
        'secure_item3': 'data3'
      });
      
      // Mock Object.keys to return our test keys
      const originalKeys = Object.keys;
      Object.keys = vi.fn(() => ['secure_item1', 'secure_item2', 'normal_item', 'secure_item3']);
      
      const result = secureStorage.clear();
      
      expect(result).toBe(true);
      
      // Should remove only secure_ prefixed items
      expect(mockLocalStorage.removeItem).toHaveBeenCalledWith('secure_item1');
      expect(mockLocalStorage.removeItem).toHaveBeenCalledWith('secure_item2');
      expect(mockLocalStorage.removeItem).toHaveBeenCalledWith('secure_item3');
      expect(mockLocalStorage.removeItem).not.toHaveBeenCalledWith('normal_item');
      
      // Should clear caches
      expect(mockSessionStorage.removeItem).toHaveBeenCalledWith('__secure_storage_key__');
      
      Object.keys = originalKeys;
    });
  });

  describe('Data Expiration and Cleanup', () => {
    it('should create storage wrapper with expiration', () => {
      const testData = { message: 'test' };
      const wrapper = secureStorage.createStorageWrapper(testData);
      
      expect(wrapper).toHaveProperty('data', testData);
      expect(wrapper).toHaveProperty('timestamp');
      expect(wrapper).toHaveProperty('expires');
      expect(wrapper).toHaveProperty('version', '1.0');
      
      // Should expire in 7 days
      const sevenDaysInMs = 7 * 24 * 60 * 60 * 1000;
      const expectedExpiry = wrapper.timestamp + sevenDaysInMs;
      expect(Math.abs(wrapper.expires - expectedExpiry)).toBeLessThan(1000); // Within 1 second
    });

    it('should correctly identify expired data', () => {
      const currentWrapper = {
        expires: Date.now() + 3600000 // 1 hour from now
      };
      
      const expiredWrapper = {
        expires: Date.now() - 3600000 // 1 hour ago
      };
      
      expect(secureStorage.isExpired(currentWrapper)).toBe(false);
      expect(secureStorage.isExpired(expiredWrapper)).toBe(true);
      expect(secureStorage.isExpired(null)).toBe(false); // Handle null gracefully
    });

    it('should perform cleanup of expired items', async () => {
      // Mock localStorage with secure items
      const mockKeys = ['secure_item1', 'secure_item2', 'normal_item', 'secure_item3'];
      Object.keys = vi.fn(() => mockKeys);
      
      // Mock getItem calls for cleanup process
      let getItemCallCount = 0;
      secureStorage.getItem = vi.fn(async (key) => {
        getItemCallCount++;
        // Return null for expired items (which triggers removal)
        return getItemCallCount % 2 === 0 ? null : { data: 'valid' };
      });
      
      const result = await secureStorage.cleanup();
      
      expect(result).toBe(true);
      expect(secureStorage.getItem).toHaveBeenCalledTimes(3); // 3 secure items
    });
  });

  describe('Storage Statistics', () => {
    it('should provide accurate storage statistics', () => {
      // Setup mock data
      mockLocalStorage.__setStore({
        'secure_item1': 'a'.repeat(100),
        'secure_item2': 'b'.repeat(200),
        'normal_item': 'normal',
        'secure_item3': 'c'.repeat(300)
      });
      
      Object.keys = vi.fn(() => ['secure_item1', 'secure_item2', 'normal_item', 'secure_item3']);
      
      const stats = secureStorage.getStats();
      
      expect(stats).toHaveProperty('itemCount', 3); // Only secure items
      expect(stats).toHaveProperty('totalSize', 600); // Sum of secure item sizes
      expect(stats).toHaveProperty('cryptoSupported', true);
      expect(stats).toHaveProperty('cacheSize');
    });
  });

  describe('Error Handling and Edge Cases', () => {
    it('should handle localStorage quota exceeded', async () => {
      mockLocalStorage.setItem.mockImplementationOnce(() => {
        throw new Error('QuotaExceededError');
      });
      
      const result = await secureStorage.setItem('test', { data: 'test' });
      
      expect(result).toBe(false);
    });

    it('should handle corrupted stored data gracefully', async () => {
      // Store corrupted JSON
      mockLocalStorage.setItem('secure_corrupted', 'invalid-json{');
      
      const result = await secureStorage.getItem('corrupted');
      
      expect(result).toBeNull();
      expect(mockLocalStorage.removeItem).toHaveBeenCalledWith('secure_corrupted');
    });

    it('should handle decryption failures by cleaning up', async () => {
      const mockStoredData = {
        encrypted: 'corrupted-data',
        method: 'aes-gcm'
      };
      
      mockLocalStorage.setItem('secure_corrupted', JSON.stringify(mockStoredData));
      mockCrypto.subtle.decrypt.mockRejectedValueOnce(new Error('Decryption failed'));
      
      const result = await secureStorage.getItem('corrupted');
      
      expect(result).toBeNull();
      expect(mockLocalStorage.removeItem).toHaveBeenCalledWith('secure_corrupted');
    });
  });
});

describe('React Hooks Integration', () => {
  // Mock the Zustand store
  const mockUseQueryStore = vi.fn();
  
  beforeEach(() => {
    // Reset mocks
    vi.clearAllMocks();
    mockLocalStorage.clear();
    mockSessionStorage.clear();
    
    // Setup default mock implementations
    mockUseQueryStore.mockImplementation((selector) => {
      const mockStore = {
        loadStoredQueries: vi.fn().mockResolvedValue(true),
        cleanupExpiredData: vi.fn().mockResolvedValue(true),
        getStorageStats: vi.fn().mockReturnValue({ items: 0, size: 0 }),
        recentQueries: [],
        addToHistory: vi.fn().mockResolvedValue(true),
        removeQueryFromHistory: vi.fn().mockResolvedValue(true),
        clearAllHistory: vi.fn().mockResolvedValue(true),
        searchInHistory: vi.fn().mockReturnValue([])
      };
      
      return selector(mockStore);
    });
    
    // Mock the store import
    vi.doMock('../contexts/store', () => ({
      useQueryStore: mockUseQueryStore
    }));
  });

  describe('useSecureStorage Hook', () => {
    it('should initialize secure storage successfully', async () => {
      const { result } = renderHook(() => useSecureStorage());
      
      await waitFor(() => {
        expect(result.current.isInitialized).toBe(true);
      });
      
      expect(result.current.initError).toBeNull();
      expect(typeof result.current.initialize).toBe('function');
      expect(typeof result.current.cleanup).toBe('function');
    });

    it('should handle initialization errors with fallback', async () => {
      // Mock store functions to throw errors
      mockUseQueryStore.mockImplementation((selector) => {
        const mockStore = {
          loadStoredQueries: vi.fn().mockRejectedValue(new Error('Load failed')),
          cleanupExpiredData: vi.fn().mockRejectedValue(new Error('Cleanup failed')),
          getStorageStats: vi.fn().mockReturnValue({ items: 0 })
        };
        return selector(mockStore);
      });
      
      const { result } = renderHook(() => useSecureStorage());
      
      await waitFor(() => {
        expect(result.current.isInitialized).toBe(true);
      });
      
      // Should still initialize with fallback
      expect(result.current.initError).not.toBeNull();
    });

    it('should provide storage statistics', async () => {
      const mockStats = { items: 5, size: 1024, cryptoSupported: true };
      mockUseQueryStore.mockImplementation((selector) => {
        const mockStore = {
          loadStoredQueries: vi.fn().mockResolvedValue(true),
          cleanupExpiredData: vi.fn().mockResolvedValue(true),
          getStorageStats: vi.fn().mockReturnValue(mockStats)
        };
        return selector(mockStore);
      });
      
      const { result } = renderHook(() => useSecureStorage());
      
      await waitFor(() => {
        expect(result.current.isInitialized).toBe(true);
      });
      
      const stats = result.current.getStats();
      expect(stats).toEqual(mockStats);
    });

    it('should clear all secure storage', async () => {
      const { result } = renderHook(() => useSecureStorage());
      
      await waitFor(() => {
        expect(result.current.isInitialized).toBe(true);
      });
      
      const clearResult = await result.current.clearAll();
      expect(clearResult).toBe(true);
    });

    it('should perform periodic cleanup', async () => {
      vi.useFakeTimers();
      
      const mockCleanup = vi.fn().mockResolvedValue(true);
      mockUseQueryStore.mockImplementation((selector) => {
        const mockStore = {
          loadStoredQueries: vi.fn().mockResolvedValue(true),
          cleanupExpiredData: mockCleanup,
          getStorageStats: vi.fn().mockReturnValue({ items: 0 })
        };
        return selector(mockStore);
      });
      
      renderHook(() => useSecureStorage());
      
      await waitFor(() => {
        expect(mockCleanup).toHaveBeenCalledTimes(1); // Initial cleanup
      });
      
      // Fast forward 30 minutes
      vi.advanceTimersByTime(30 * 60 * 1000);
      
      await waitFor(() => {
        expect(mockCleanup).toHaveBeenCalledTimes(2); // Periodic cleanup
      });
      
      vi.useRealTimers();
    });
  });

  describe('useSecureQueryHistory Hook', () => {
    it('should add queries securely', async () => {
      const mockAddToHistory = vi.fn().mockResolvedValue(true);
      mockUseQueryStore.mockImplementation((selector) => {
        const mockStore = {
          recentQueries: [],
          addToHistory: mockAddToHistory,
          removeQueryFromHistory: vi.fn(),
          clearAllHistory: vi.fn(),
          searchInHistory: vi.fn()
        };
        return selector(mockStore);
      });
      
      const { result } = renderHook(() => useSecureQueryHistory());
      
      const queryData = { query: 'test query', timestamp: Date.now() };
      const addResult = await result.current.addQuerySecurely(queryData);
      
      expect(addResult).toBe(true);
      expect(mockAddToHistory).toHaveBeenCalledWith(queryData);
    });

    it('should remove queries securely', async () => {
      const mockRemove = vi.fn().mockResolvedValue(true);
      mockUseQueryStore.mockImplementation((selector) => {
        const mockStore = {
          recentQueries: [],
          addToHistory: vi.fn(),
          removeQueryFromHistory: mockRemove,
          clearAllHistory: vi.fn(),
          searchInHistory: vi.fn()
        };
        return selector(mockStore);
      });
      
      const { result } = renderHook(() => useSecureQueryHistory());
      
      const removeResult = await result.current.removeQuerySecurely('query-id-123');
      
      expect(removeResult).toBe(true);
      expect(mockRemove).toHaveBeenCalledWith('query-id-123');
    });

    it('should clear history securely', async () => {
      const mockClearAll = vi.fn().mockResolvedValue(true);
      mockUseQueryStore.mockImplementation((selector) => {
        const mockStore = {
          recentQueries: [],
          addToHistory: vi.fn(),
          removeQueryFromHistory: vi.fn(),
          clearAllHistory: mockClearAll,
          searchInHistory: vi.fn()
        };
        return selector(mockStore);
      });
      
      const { result } = renderHook(() => useSecureQueryHistory());
      
      const clearResult = await result.current.clearHistorySecurely();
      
      expect(clearResult).toBe(true);
      expect(mockClearAll).toHaveBeenCalled();
    });

    it('should search history securely', async () => {
      const mockSearch = vi.fn().mockReturnValue([
        { id: 1, query: 'test search' },
        { id: 2, query: 'another test' }
      ]);
      
      mockUseQueryStore.mockImplementation((selector) => {
        const mockStore = {
          recentQueries: [],
          addToHistory: vi.fn(),
          removeQueryFromHistory: vi.fn(),
          clearAllHistory: vi.fn(),
          searchInHistory: mockSearch
        };
        return selector(mockStore);
      });
      
      const { result } = renderHook(() => useSecureQueryHistory());
      
      const searchResults = result.current.searchHistorySecurely('test');
      
      expect(searchResults).toHaveLength(2);
      expect(mockSearch).toHaveBeenCalledWith('test');
    });

    it('should handle query operation errors gracefully', async () => {
      const mockAddToHistory = vi.fn().mockRejectedValue(new Error('Storage error'));
      mockUseQueryStore.mockImplementation((selector) => {
        const mockStore = {
          recentQueries: [],
          addToHistory: mockAddToHistory,
          removeQueryFromHistory: vi.fn(),
          clearAllHistory: vi.fn(),
          searchInHistory: vi.fn()
        };
        return selector(mockStore);
      });
      
      const { result } = renderHook(() => useSecureQueryHistory());
      
      const queryData = { query: 'test query' };
      const addResult = await result.current.addQuerySecurely(queryData);
      
      expect(addResult).toBe(false); // Should return false on error
    });
  });
});

describe('Security and Performance Tests', () => {
  let secureStorage;

  beforeEach(() => {
    secureStorage = new SecureStorage();
  });

  describe('Security Tests', () => {
    it('should use cryptographically secure random values', () => {
      const salt1 = secureStorage.generateSalt();
      const salt2 = secureStorage.generateSalt();
      const iv1 = secureStorage.generateIV();
      const iv2 = secureStorage.generateIV();
      
      // Should be different each time
      expect(salt1).not.toEqual(salt2);
      expect(iv1).not.toEqual(iv2);
      
      expect(mockCrypto.getRandomValues).toHaveBeenCalled();
    });

    it('should use proper PBKDF2 parameters for key derivation', async () => {
      await secureStorage.deriveKey('test-key', new Uint8Array(16));
      
      expect(mockCrypto.subtle.deriveKey).toHaveBeenCalledWith(
        expect.objectContaining({
          name: 'PBKDF2',
          iterations: 100000, // Strong iteration count
          hash: 'SHA-256'
        }),
        'mock-key-material',
        expect.objectContaining({
          name: 'AES-GCM',
          length: 256 // 256-bit key
        }),
        false,
        ['encrypt', 'decrypt']
      );
    });

    it('should not expose sensitive data in error messages', async () => {
      const consoleSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
      
      mockCrypto.subtle.encrypt.mockRejectedValueOnce(new Error('Mock encryption error'));
      
      try {
        await secureStorage.encryptData({ secret: 'sensitive-data' }, 'key');
      } catch (error) {
        // Error message should not contain sensitive data
        expect(error.message).not.toContain('sensitive-data');
      }
      
      consoleSpy.mockRestore();
    });

    it('should properly isolate session keys', () => {
      const key1 = secureStorage.getMasterKey();
      
      // Simulate different browser tab/session
      const anotherStorage = new SecureStorage();
      mockSessionStorage.clear();
      
      const key2 = anotherStorage.getMasterKey();
      
      expect(key1).not.toBe(key2);
    });
  });

  describe('Performance Tests', () => {
    it('should cache derived keys for performance', async () => {
      const masterKey = 'performance-test-key';
      const salt = new Uint8Array(16).fill(1);
      
      // First derivation
      await secureStorage.deriveKey(masterKey, salt);
      
      // Second derivation with same parameters
      await secureStorage.deriveKey(masterKey, salt);
      
      // Crypto API should only be called once due to caching
      expect(mockCrypto.subtle.importKey).toHaveBeenCalledTimes(1);
      expect(mockCrypto.subtle.deriveKey).toHaveBeenCalledTimes(1);
    });

    it('should handle large data sets efficiently', async () => {
      const largeData = {
        items: Array(1000).fill(null).map((_, i) => ({
          id: i,
          data: 'x'.repeat(100) // 100 chars per item
        }))
      };
      
      const startTime = performance.now();
      
      mockCrypto.subtle.encrypt.mockResolvedValueOnce(new ArrayBuffer(48));
      await secureStorage.encryptData(largeData, 'test-key');
      
      const endTime = performance.now();
      const duration = endTime - startTime;
      
      // Should complete within reasonable time (less than 100ms for mocked crypto)
      expect(duration).toBeLessThan(100);
    });

    it('should limit memory usage with key cache management', async () => {
      // Fill cache with many keys
      for (let i = 0; i < 1000; i++) {
        const salt = new Uint8Array(16).fill(i);
        await secureStorage.deriveKey(`key-${i}`, salt);
      }
      
      // Cache should not grow indefinitely
      expect(secureStorage.keyCache.size).toBeLessThan(1000);
    });
  });

  describe('Browser Compatibility Tests', () => {
    it('should detect missing TextEncoder gracefully', async () => {
      const originalTextEncoder = global.TextEncoder;
      global.TextEncoder = undefined;
      
      try {
        await secureStorage.encryptData({ test: 'data' }, 'key');
      } catch (error) {
        expect(error.message).toContain('Failed to encrypt data');
      }
      
      global.TextEncoder = originalTextEncoder;
    });

    it('should handle missing crypto.subtle gracefully', () => {
      global.window.crypto = { getRandomValues: mockCrypto.getRandomValues };
      
      const noSubtleStorage = new SecureStorage();
      expect(noSubtleStorage.isSupported).toBe(false);
    });

    it('should work in environments without sessionStorage', () => {
      global.window.sessionStorage = undefined;
      
      const noSessionStorage = new SecureStorage();
      // Should still work but generate new keys each time
      const key = noSessionStorage.getMasterKey();
      expect(typeof key).toBe('string');
    });
  });
});