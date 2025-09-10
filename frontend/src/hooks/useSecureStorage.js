/**
 * React Hook for Secure Storage Management
 * 
 * Provides a React hook interface for managing encrypted localStorage
 * with proper initialization and cleanup.
 */

import { useEffect, useCallback, useState } from 'react';
import secureStorage from '../utils/secureStorage';
import { useQueryStore } from '../contexts/store';

/**
 * Custom hook for secure storage operations
 */
export const useSecureStorage = () => {
  const [isInitialized, setIsInitialized] = useState(false);
  const [initError, setInitError] = useState(null);
  const loadStoredQueries = useQueryStore(state => state.loadStoredQueries);
  const cleanupExpiredData = useQueryStore(state => state.cleanupExpiredData);
  const getStorageStats = useQueryStore(state => state.getStorageStats);

  // Initialize secure storage and load existing data
  const initialize = useCallback(async () => {
    try {
      setInitError(null);
      
      // Test if secure storage is working
      await secureStorage.setItem('test_key', { test: 'data' });
      const testData = await secureStorage.getItem('test_key');
      
      if (!testData || testData.test !== 'data') {
        throw new Error('Secure storage test failed');
      }
      
      // Clean up test data
      await secureStorage.removeItem('test_key');
      
      // Load existing query history
      await loadStoredQueries();
      
      // Clean up expired data
      await cleanupExpiredData();
      
      setIsInitialized(true);
      console.log('Secure storage initialized successfully');
      
    } catch (error) {
      console.error('Failed to initialize secure storage:', error);
      setInitError(error.message);
      
      // Try to load from fallback storage
      try {
        await loadStoredQueries();
        setIsInitialized(true);
        console.warn('Initialized with fallback storage');
      } catch (fallbackError) {
        console.error('Fallback initialization also failed:', fallbackError);
        setIsInitialized(false);
      }
    }
  }, [loadStoredQueries, cleanupExpiredData]);

  // Cleanup on unmount
  const cleanup = useCallback(() => {
    // Optional: Clear sensitive data from memory
    // This could be used when user logs out or app closes
    console.log('Secure storage cleanup requested');
  }, []);

  // Get storage statistics
  const getStats = useCallback(() => {
    return getStorageStats();
  }, [getStorageStats]);

  // Clear all secure storage
  const clearAll = useCallback(async () => {
    try {
      await secureStorage.clear();
      console.log('All secure storage cleared');
      return true;
    } catch (error) {
      console.error('Failed to clear secure storage:', error);
      return false;
    }
  }, []);

  // Perform cleanup operation
  const performCleanup = useCallback(async () => {
    try {
      await cleanupExpiredData();
      console.log('Expired data cleanup completed');
      return true;
    } catch (error) {
      console.error('Cleanup operation failed:', error);
      return false;
    }
  }, [cleanupExpiredData]);

  // Initialize on mount
  useEffect(() => {
    initialize();
  }, [initialize]);

  // Periodic cleanup (every 30 minutes)
  useEffect(() => {
    if (!isInitialized) return;

    const cleanupInterval = setInterval(async () => {
      try {
        await performCleanup();
      } catch (error) {
        console.error('Periodic cleanup failed:', error);
      }
    }, 30 * 60 * 1000); // 30 minutes

    return () => {
      clearInterval(cleanupInterval);
    };
  }, [isInitialized, performCleanup]);

  // Handle visibility change for cleanup
  useEffect(() => {
    const handleVisibilityChange = async () => {
      if (document.visibilityState === 'hidden') {
        // Page is being hidden, perform cleanup
        try {
          await performCleanup();
        } catch (error) {
          console.error('Visibility change cleanup failed:', error);
        }
      }
    };

    document.addEventListener('visibilitychange', handleVisibilityChange);

    return () => {
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [performCleanup]);

  return {
    isInitialized,
    initError,
    initialize,
    cleanup,
    getStats,
    clearAll,
    performCleanup,
    secureStorage
  };
};

/**
 * Hook specifically for query history management
 */
export const useSecureQueryHistory = () => {
  const {
    recentQueries,
    addToHistory,
    removeQueryFromHistory,
    clearAllHistory,
    searchInHistory
  } = useQueryStore();

  const addQuerySecurely = useCallback(async (queryData) => {
    try {
      await addToHistory(queryData);
      return true;
    } catch (error) {
      console.error('Failed to add query to secure history:', error);
      return false;
    }
  }, [addToHistory]);

  const removeQuerySecurely = useCallback(async (queryId) => {
    try {
      await removeQueryFromHistory(queryId);
      return true;
    } catch (error) {
      console.error('Failed to remove query from secure history:', error);
      return false;
    }
  }, [removeQueryFromHistory]);

  const clearHistorySecurely = useCallback(async () => {
    try {
      await clearAllHistory();
      return true;
    } catch (error) {
      console.error('Failed to clear secure history:', error);
      return false;
    }
  }, [clearAllHistory]);

  const searchHistorySecurely = useCallback((searchTerm) => {
    try {
      return searchInHistory(searchTerm);
    } catch (error) {
      console.error('Failed to search secure history:', error);
      return [];
    }
  }, [searchInHistory]);

  return {
    recentQueries,
    addQuerySecurely,
    removeQuerySecurely,
    clearHistorySecurely,
    searchHistorySecurely
  };
};

export default useSecureStorage;