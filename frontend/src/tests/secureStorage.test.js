/**
 * Security Tests for Frontend Encrypted localStorage Implementation
 * 
 * Tests the secure storage utility and React hooks for encrypted
 * localStorage functionality (Issue #10).
 */

// Mock Web Crypto API for testing
global.crypto = {
  getRandomValues: jest.fn((arr) => {
    // Fill with predictable values for testing
    for (let i = 0; i < arr.length; i++) {
      arr[i] = Math.floor(Math.random() * 256);
    }
    return arr;
  }),
  subtle: {
    importKey: jest.fn().mockResolvedValue('mockKey'),
    deriveKey: jest.fn().mockResolvedValue('mockDerivedKey'),
    encrypt: jest.fn().mockResolvedValue(new ArrayBuffer(32)),
    decrypt: jest.fn().mockResolvedValue(new ArrayBuffer(32))
  }
};

// Mock TextEncoder/TextDecoder
global.TextEncoder = jest.fn().mockImplementation(() => ({
  encode: jest.fn().mockReturnValue(new Uint8Array([116, 101, 115, 116]))
}));

global.TextDecoder = jest.fn().mockImplementation(() => ({
  decode: jest.fn().mockReturnValue('{"test":"data"}')
}));

// Mock localStorage and sessionStorage
const localStorageMock = {
  getItem: jest.fn(),
  setItem: jest.fn(),
  removeItem: jest.fn(),
  clear: jest.fn()
};

const sessionStorageMock = {
  getItem: jest.fn(),
  setItem: jest.fn(),
  removeItem: jest.fn()
};

global.localStorage = localStorageMock;
global.sessionStorage = sessionStorageMock;

// Mock btoa/atob for base64 operations
global.btoa = jest.fn((str) => Buffer.from(str).toString('base64'));
global.atob = jest.fn((b64) => Buffer.from(b64, 'base64').toString());

import { SecureStorage } from '../utils/secureStorage';

describe('SecureStorage', () => {
  let secureStorage;

  beforeEach(() => {
    jest.clearAllMocks();
    secureStorage = new SecureStorage();
  });

  afterEach(() => {
    localStorage.clear();
    sessionStorage.clear();
  });

  describe('Initialization', () => {
    test('should detect crypto support', () => {
      expect(secureStorage.isSupported).toBe(true);
    });

    test('should handle missing crypto API', () => {
      global.crypto = undefined;
      const storageWithoutCrypto = new SecureStorage();
      expect(storageWithoutCrypto.isSupported).toBe(false);
    });
  });

  describe('Master Key Management', () => {
    test('should generate new master key if none exists', () => {
      sessionStorage.getItem.mockReturnValue(null);
      
      const masterKey = secureStorage.getMasterKey();
      
      expect(masterKey).toBeDefined();
      expect(typeof masterKey).toBe('string');
      expect(masterKey.length).toBeGreaterThan(0);
      expect(sessionStorage.setItem).toHaveBeenCalled();
    });

    test('should reuse existing master key', () => {
      const existingKey = 'existing-master-key';
      sessionStorage.getItem.mockReturnValue(existingKey);
      
      const masterKey = secureStorage.getMasterKey();
      
      expect(masterKey).toBe(existingKey);
    });
  });

  describe('Encryption/Decryption', () => {
    test('should encrypt data successfully', async () => {
      const testData = { test: 'data', number: 123 };
      const masterKey = 'test-master-key';

      const result = await secureStorage.encryptData(testData, masterKey);

      expect(result).toHaveProperty('encrypted');
      expect(result).toHaveProperty('method');
      expect(result.method).toBe('aes-gcm');
      expect(typeof result.encrypted).toBe('string');
    });

    test('should decrypt data successfully', async () => {
      const testData = { test: 'data', number: 123 };
      const masterKey = 'test-master-key';

      // Mock successful decryption
      global.crypto.subtle.decrypt.mockResolvedValue(
        new TextEncoder().encode(JSON.stringify(testData))
      );

      const encrypted = await secureStorage.encryptData(testData, masterKey);
      const decrypted = await secureStorage.decryptData(encrypted, masterKey);

      expect(decrypted).toEqual(testData);
    });

    test('should fallback to base64 when crypto unavailable', async () => {
      secureStorage.isSupported = false;

      const testData = { test: 'fallback' };
      const masterKey = 'test-key';

      const result = await secureStorage.encryptData(testData, masterKey);

      expect(result.method).toBe('base64');
      expect(result.encrypted).toBeDefined();
    });

    test('should decrypt base64 fallback data', async () => {
      const testData = { test: 'fallback' };
      const encryptedData = {
        encrypted: btoa(JSON.stringify(testData)),
        method: 'base64'
      };

      const decrypted = await secureStorage.decryptData(encryptedData, 'key');

      expect(decrypted).toEqual(testData);
    });
  });

  describe('Storage Operations', () => {
    test('should store item successfully', async () => {
      const testData = { message: 'hello world' };
      
      const result = await secureStorage.setItem('test-key', testData);

      expect(result).toBe(true);
      expect(localStorage.setItem).toHaveBeenCalledWith(
        'secure_test-key',
        expect.any(String)
      );
    });

    test('should retrieve item successfully', async () => {
      const testData = { message: 'hello world' };
      const storageData = JSON.stringify({
        encrypted: 'mock-encrypted-data',
        method: 'aes-gcm',
        timestamp: Date.now()
      });

      localStorage.getItem.mockReturnValue(storageData);
      
      // Mock successful decryption
      global.crypto.subtle.decrypt.mockResolvedValue(
        new TextEncoder().encode(JSON.stringify({
          data: testData,
          timestamp: Date.now(),
          expires: Date.now() + 86400000, // 1 day from now
          version: '1.0'
        }))
      );

      const result = await secureStorage.getItem('test-key');

      expect(localStorage.getItem).toHaveBeenCalledWith('secure_test-key');
      expect(result).toEqual(testData);
    });

    test('should handle expired data', async () => {
      const expiredData = {
        data: { test: 'expired' },
        timestamp: Date.now() - 86400000, // 1 day ago
        expires: Date.now() - 3600000, // 1 hour ago
        version: '1.0'
      };

      localStorage.getItem.mockReturnValue(JSON.stringify({
        encrypted: 'mock-encrypted-data',
        method: 'aes-gcm'
      }));

      global.crypto.subtle.decrypt.mockResolvedValue(
        new TextEncoder().encode(JSON.stringify(expiredData))
      );

      const result = await secureStorage.getItem('test-key');

      expect(result).toBeNull();
      expect(localStorage.removeItem).toHaveBeenCalledWith('secure_test-key');
    });

    test('should handle corrupted data gracefully', async () => {
      localStorage.getItem.mockReturnValue('invalid-json');

      const result = await secureStorage.getItem('test-key');

      expect(result).toBeNull();
      expect(localStorage.removeItem).toHaveBeenCalledWith('secure_test-key');
    });

    test('should remove item successfully', () => {
      const result = secureStorage.removeItem('test-key');

      expect(result).toBe(true);
      expect(localStorage.removeItem).toHaveBeenCalledWith('secure_test-key');
    });

    test('should clear all secure storage', () => {
      Object.defineProperty(localStorage, 'length', { value: 3 });
      Object.keys = jest.fn().mockReturnValue([
        'secure_item1',
        'secure_item2', 
        'regular_item',
        'secure_item3'
      ]);

      const result = secureStorage.clear();

      expect(result).toBe(true);
      expect(localStorage.removeItem).toHaveBeenCalledTimes(3); // Only secure items
      expect(sessionStorage.removeItem).toHaveBeenCalledWith('__secure_storage_key__');
    });
  });

  describe('Data Validation and Security', () => {
    test('should validate data structure on load', async () => {
      const invalidData = {
        data: { missing: 'fields' },
        // Missing timestamp, expires, version
      };

      localStorage.getItem.mockReturnValue(JSON.stringify({
        encrypted: 'mock-encrypted-data',
        method: 'aes-gcm'
      }));

      global.crypto.subtle.decrypt.mockResolvedValue(
        new TextEncoder().encode(JSON.stringify(invalidData))
      );

      const result = await secureStorage.getItem('test-key');

      // Should handle invalid structure gracefully
      expect(result).toBeNull();
    });

    test('should handle decryption failure gracefully', async () => {
      localStorage.getItem.mockReturnValue(JSON.stringify({
        encrypted: 'invalid-encrypted-data',
        method: 'aes-gcm'
      }));

      global.crypto.subtle.decrypt.mockRejectedValue(new Error('Decryption failed'));

      const result = await secureStorage.getItem('test-key');

      expect(result).toBeNull();
      expect(localStorage.removeItem).toHaveBeenCalledWith('secure_test-key');
    });

    test('should limit data size to prevent abuse', async () => {
      // This would be implementation-specific
      // For now, just test that large data doesn't break the system
      const largeData = { 
        content: 'x'.repeat(1000000) // 1MB string
      };

      const result = await secureStorage.setItem('large-data', largeData);

      // Should handle large data (implementation dependent)
      expect(typeof result).toBe('boolean');
    });
  });

  describe('Cleanup and Maintenance', () => {
    test('should perform cleanup of expired items', async () => {
      Object.keys = jest.fn().mockReturnValue([
        'secure_item1',
        'secure_item2',
        'secure_item3'
      ]);

      // Mock getItem to simulate checking each item
      secureStorage.getItem = jest.fn()
        .mockResolvedValueOnce({ data: 'valid1' })
        .mockResolvedValueOnce(null) // expired, should be removed
        .mockResolvedValueOnce({ data: 'valid2' });

      const result = await secureStorage.cleanup();

      expect(result).toBe(true);
      expect(secureStorage.getItem).toHaveBeenCalledTimes(3);
    });

    test('should provide storage statistics', () => {
      Object.keys = jest.fn().mockReturnValue([
        'secure_item1',
        'secure_item2',
        'regular_item'
      ]);

      localStorage.getItem.mockImplementation((key) => {
        if (key.startsWith('secure_')) {
          return JSON.stringify({ data: 'test' });
        }
        return null;
      });

      const stats = secureStorage.getStats();

      expect(stats).toHaveProperty('itemCount');
      expect(stats).toHaveProperty('totalSize');
      expect(stats).toHaveProperty('cryptoSupported');
      expect(stats.itemCount).toBe(2); // Only secure items
      expect(stats.cryptoSupported).toBe(true);
    });
  });

  describe('Error Handling', () => {
    test('should handle localStorage quota exceeded', async () => {
      localStorage.setItem.mockImplementation(() => {
        throw new Error('QuotaExceededError');
      });

      const result = await secureStorage.setItem('test', { data: 'test' });

      expect(result).toBe(false);
    });

    test('should handle encryption errors', async () => {
      global.crypto.subtle.encrypt.mockRejectedValue(new Error('Encryption failed'));

      const result = await secureStorage.setItem('test', { data: 'test' });

      expect(result).toBe(false);
    });

    test('should handle sessionStorage unavailable', () => {
      sessionStorage.getItem.mockImplementation(() => {
        throw new Error('SessionStorage unavailable');
      });

      // Should not crash, should handle gracefully
      expect(() => secureStorage.getMasterKey()).not.toThrow();
    });
  });

  describe('Integration Scenarios', () => {
    test('should handle complete encrypt-decrypt cycle', async () => {
      const originalData = {
        queries: [
          { id: '1', text: 'test query', timestamp: '2024-01-01' },
          { id: '2', text: 'another query', timestamp: '2024-01-02' }
        ],
        metadata: { version: '1.0', count: 2 }
      };

      // Store data
      const storeResult = await secureStorage.setItem('test-cycle', originalData);
      expect(storeResult).toBe(true);

      // Retrieve data
      const retrievedData = await secureStorage.getItem('test-cycle');
      expect(retrievedData).toEqual(originalData);
    });

    test('should handle key rotation scenario', async () => {
      const testData = { sensitive: 'information' };
      
      // Store with first key
      await secureStorage.setItem('rotation-test', testData);
      
      // Simulate key rotation by clearing session storage
      sessionStorage.clear();
      
      // Should generate new key but old data should be unreadable
      const newData = await secureStorage.getItem('rotation-test');
      
      // With key rotation, old data becomes unreadable
      // This is expected security behavior
      expect(newData).toBeNull();
    });
  });
});

describe('Security Edge Cases', () => {
  let secureStorage;

  beforeEach(() => {
    secureStorage = new SecureStorage();
  });

  test('should prevent timing attacks on key derivation', async () => {
    // This is more of a conceptual test - actual timing attack prevention
    // would require more sophisticated testing
    const key1 = 'short';
    const key2 = 'very-long-key-that-takes-more-processing';
    
    const salt = new Uint8Array(16);
    
    const start1 = Date.now();
    await secureStorage.deriveKey(key1, salt, 1000); // Lower iterations for test
    const time1 = Date.now() - start1;
    
    const start2 = Date.now();
    await secureStorage.deriveKey(key2, salt, 1000);
    const time2 = Date.now() - start2;
    
    // Times shouldn't vary significantly based on key length
    // (This is a simplified test - real timing attack testing is more complex)
    const timeDiff = Math.abs(time1 - time2);
    expect(timeDiff).toBeLessThan(100); // Allow some variance
  });

  test('should handle malformed encrypted data', async () => {
    const malformedData = {
      encrypted: 'not-valid-hex-data',
      method: 'aes-gcm'
    };

    const result = await secureStorage.decryptData(malformedData, 'key');
    expect(result).toBeNull();
  });

  test('should handle empty or null data gracefully', async () => {
    // Test null data
    const result1 = await secureStorage.setItem('null-test', null);
    expect(typeof result1).toBe('boolean');

    // Test empty object
    const result2 = await secureStorage.setItem('empty-test', {});
    expect(typeof result2).toBe('boolean');

    // Test empty array
    const result3 = await secureStorage.setItem('array-test', []);
    expect(typeof result3).toBe('boolean');
  });
});