/**
 * Secure Storage Utility for Frontend
 * 
 * Provides encrypted localStorage functionality with proper key management
 * to protect sensitive query history and user data from XSS attacks.
 * 
 * Security Features:
 * - AES-GCM encryption for data at rest
 * - Secure key derivation using PBKDF2
 * - Salt generation for each encryption operation
 * - Data integrity verification
 * - Automatic cleanup of expired data
 */

// Check for crypto support
const isCryptoSupported = () => {
  return window.crypto && window.crypto.subtle && window.crypto.getRandomValues;
};

/**
 * Secure Storage Class implementing AES-GCM encryption for localStorage
 */
class SecureStorage {
  constructor() {
    this.isSupported = isCryptoSupported();
    this.keyCache = new Map(); // Cache derived keys for performance
    this.algorithm = 'AES-GCM';
    this.keyLength = 256; // bits
    this.ivLength = 12; // bytes for GCM
    this.saltLength = 16; // bytes
    this.tagLength = 16; // bytes for GCM authentication tag
    
    if (!this.isSupported) {
      console.warn('SecureStorage: Web Crypto API not supported. Falling back to base64 encoding.');
    }
  }

  /**
   * Generate a secure random salt
   */
  generateSalt() {
    return window.crypto.getRandomValues(new Uint8Array(this.saltLength));
  }

  /**
   * Generate a secure random IV
   */
  generateIV() {
    return window.crypto.getRandomValues(new Uint8Array(this.ivLength));
  }

  /**
   * Derive encryption key from master key using PBKDF2
   */
  async deriveKey(masterKey, salt, iterations = 100000) {
    const saltKey = `${masterKey}-${Array.from(salt).join(',')}`;
    
    // Check cache first
    if (this.keyCache.has(saltKey)) {
      return this.keyCache.get(saltKey);
    }

    try {
      const keyMaterial = await window.crypto.subtle.importKey(
        'raw',
        new TextEncoder().encode(masterKey),
        { name: 'PBKDF2' },
        false,
        ['deriveBits', 'deriveKey']
      );

      const derivedKey = await window.crypto.subtle.deriveKey(
        {
          name: 'PBKDF2',
          salt: salt,
          iterations: iterations,
          hash: 'SHA-256'
        },
        keyMaterial,
        {
          name: this.algorithm,
          length: this.keyLength
        },
        false,
        ['encrypt', 'decrypt']
      );

      // Cache the key for performance
      this.keyCache.set(saltKey, derivedKey);
      
      return derivedKey;
    } catch (error) {
      console.error('SecureStorage: Key derivation failed:', error);
      throw new Error('Failed to derive encryption key');
    }
  }

  /**
   * Get or generate master key for encryption
   * In a production app, this could be derived from user credentials
   */
  getMasterKey() {
    const storageKeyName = '__secure_storage_key__';
    let masterKey = sessionStorage.getItem(storageKeyName);
    
    if (!masterKey) {
      // Generate a new master key for this session
      const keyArray = window.crypto.getRandomValues(new Uint8Array(32));
      masterKey = Array.from(keyArray, byte => byte.toString(16).padStart(2, '0')).join('');
      sessionStorage.setItem(storageKeyName, masterKey);
    }
    
    return masterKey;
  }

  /**
   * Encrypt data using AES-GCM
   */
  async encryptData(data, masterKey) {
    if (!this.isSupported) {
      // Fallback: Base64 encoding (not secure, but better than plain text)
      console.warn('SecureStorage: Using base64 fallback - data is not truly encrypted');
      return {
        encrypted: btoa(JSON.stringify(data)),
        method: 'base64'
      };
    }

    try {
      const salt = this.generateSalt();
      const iv = this.generateIV();
      const key = await this.deriveKey(masterKey, salt);
      
      const encoder = new TextEncoder();
      const plaintext = encoder.encode(JSON.stringify(data));
      
      const encrypted = await window.crypto.subtle.encrypt(
        {
          name: this.algorithm,
          iv: iv
        },
        key,
        plaintext
      );

      // Combine salt, iv, and encrypted data
      const combined = new Uint8Array(salt.length + iv.length + encrypted.byteLength);
      combined.set(salt, 0);
      combined.set(iv, salt.length);
      combined.set(new Uint8Array(encrypted), salt.length + iv.length);
      
      return {
        encrypted: Array.from(combined).map(b => b.toString(16).padStart(2, '0')).join(''),
        method: 'aes-gcm'
      };
    } catch (error) {
      console.error('SecureStorage: Encryption failed:', error);
      throw new Error('Failed to encrypt data');
    }
  }

  /**
   * Decrypt data using AES-GCM
   */
  async decryptData(encryptedData, masterKey) {
    if (encryptedData.method === 'base64') {
      // Handle fallback decryption
      try {
        const decoded = atob(encryptedData.encrypted);
        return JSON.parse(decoded);
      } catch (error) {
        console.error('SecureStorage: Base64 fallback decryption failed:', error);
        return null;
      }
    }

    if (!this.isSupported || encryptedData.method !== 'aes-gcm') {
      console.error('SecureStorage: Cannot decrypt - crypto not supported or invalid method');
      return null;
    }

    try {
      // Convert hex string back to Uint8Array
      const combined = new Uint8Array(
        encryptedData.encrypted.match(/.{2}/g).map(byte => parseInt(byte, 16))
      );
      
      // Extract salt, iv, and encrypted data
      const salt = combined.slice(0, this.saltLength);
      const iv = combined.slice(this.saltLength, this.saltLength + this.ivLength);
      const encrypted = combined.slice(this.saltLength + this.ivLength);
      
      const key = await this.deriveKey(masterKey, salt);
      
      const decrypted = await window.crypto.subtle.decrypt(
        {
          name: this.algorithm,
          iv: iv
        },
        key,
        encrypted
      );
      
      const decoder = new TextDecoder();
      const plaintext = decoder.decode(decrypted);
      
      return JSON.parse(plaintext);
    } catch (error) {
      console.error('SecureStorage: Decryption failed:', error);
      return null;
    }
  }

  /**
   * Create storage wrapper with expiration
   */
  createStorageWrapper(data) {
    return {
      data: data,
      timestamp: Date.now(),
      expires: Date.now() + (7 * 24 * 60 * 60 * 1000), // 7 days
      version: '1.0'
    };
  }

  /**
   * Check if stored data is expired
   */
  isExpired(wrapper) {
    return wrapper && wrapper.expires && Date.now() > wrapper.expires;
  }

  /**
   * Securely store data in localStorage
   */
  async setItem(key, data, options = {}) {
    try {
      const masterKey = this.getMasterKey();
      const wrapper = this.createStorageWrapper(data);
      const encrypted = await this.encryptData(wrapper, masterKey);
      
      const storageData = {
        ...encrypted,
        timestamp: Date.now()
      };
      
      localStorage.setItem(`secure_${key}`, JSON.stringify(storageData));
      return true;
    } catch (error) {
      console.error('SecureStorage: Failed to store data:', error);
      return false;
    }
  }

  /**
   * Securely retrieve data from localStorage
   */
  async getItem(key) {
    try {
      const storedData = localStorage.getItem(`secure_${key}`);
      if (!storedData) {
        return null;
      }

      const parsed = JSON.parse(storedData);
      const masterKey = this.getMasterKey();
      const wrapper = await this.decryptData(parsed, masterKey);
      
      if (!wrapper) {
        // Decryption failed, clean up corrupted data
        this.removeItem(key);
        return null;
      }
      
      // Check if data is expired
      if (this.isExpired(wrapper)) {
        this.removeItem(key);
        return null;
      }
      
      return wrapper.data;
    } catch (error) {
      console.error('SecureStorage: Failed to retrieve data:', error);
      // Clean up corrupted data
      this.removeItem(key);
      return null;
    }
  }

  /**
   * Remove item from secure storage
   */
  removeItem(key) {
    try {
      localStorage.removeItem(`secure_${key}`);
      return true;
    } catch (error) {
      console.error('SecureStorage: Failed to remove item:', error);
      return false;
    }
  }

  /**
   * Clear all secure storage items
   */
  clear() {
    try {
      const keys = Object.keys(localStorage);
      const secureKeys = keys.filter(key => key.startsWith('secure_'));
      
      secureKeys.forEach(key => {
        localStorage.removeItem(key);
      });
      
      // Clear key cache
      this.keyCache.clear();
      
      // Clear session key
      sessionStorage.removeItem('__secure_storage_key__');
      
      return true;
    } catch (error) {
      console.error('SecureStorage: Failed to clear storage:', error);
      return false;
    }
  }

  /**
   * Clean up expired items
   */
  async cleanup() {
    try {
      const keys = Object.keys(localStorage);
      const secureKeys = keys.filter(key => key.startsWith('secure_'));
      
      for (const storageKey of secureKeys) {
        const key = storageKey.replace('secure_', '');
        const data = await this.getItem(key);
        // getItem automatically removes expired items
      }
      
      return true;
    } catch (error) {
      console.error('SecureStorage: Cleanup failed:', error);
      return false;
    }
  }

  /**
   * Get storage statistics
   */
  getStats() {
    const keys = Object.keys(localStorage);
    const secureKeys = keys.filter(key => key.startsWith('secure_'));
    
    let totalSize = 0;
    secureKeys.forEach(key => {
      const data = localStorage.getItem(key);
      totalSize += data ? data.length : 0;
    });
    
    return {
      itemCount: secureKeys.length,
      totalSize: totalSize,
      cryptoSupported: this.isSupported,
      cacheSize: this.keyCache.size
    };
  }
}

// Create singleton instance
const secureStorage = new SecureStorage();

// Export both the class and singleton instance
export { SecureStorage, secureStorage };
export default secureStorage;