import { create } from 'zustand'
import secureStorage from '../utils/secureStorage'

export const useQueryStore = create((set, get) => ({
  query: '',
  response: null,
  isLoading: false,
  error: null,
  // Add this new property for storing recent queries
  recentQueries: [],
  
  setQuery: (query) => set({ query }),
  
  // SECURITY FIX: Modify setResponse to also track the query in history with async storage
  setResponse: async (response) => {
    set({ response });
    // Add the query to history when we get a response
    const query = get().query;
    if (query && query.trim() !== '') {
      await get().addToHistory({
        text: query,
        response: response
      });
    }
  },
  
  startLoading: () => set({ isLoading: true, error: null }),
  stopLoading: () => set({ isLoading: false }),
  setError: (error) => set({ error, isLoading: false }),
  reset: () => set({ query: '', response: null, isLoading: false, error: null }),
  
  // SECURITY FIX: Enhanced functions for managing query history with encryption
  addToHistory: async (queryObj) => {
    const current = get().recentQueries;
    
    // Create a query history object with better structure
    const newQueryHistory = {
      id: queryObj.id || Date.now().toString() + Math.random().toString(36).substr(2, 9),
      text: queryObj.text || get().query,
      timestamp: new Date().toISOString(),
      response: queryObj.response || get().response,
      // Add metadata for better categorization
      type: queryObj.type || (queryObj.text && queryObj.text.toLowerCase().includes('gap') ? 'gap_analysis' : 'consultation'),
      hasDocuments: queryObj.hasDocuments || false
    };
    
    // Add to the beginning of the array and keep only the most recent 50
    const updated = [newQueryHistory, ...current.filter(q => q.id !== newQueryHistory.id)].slice(0, 50);
    
    set({ recentQueries: updated });
    
    // SECURITY FIX: Save to encrypted localStorage for persistence
    try {
      await secureStorage.setItem('recentQueries', updated);
    } catch (e) {
      console.error('Failed to save queries to secure storage', e);
      // Fallback to regular localStorage with warning
      console.warn('Falling back to regular localStorage - data will not be encrypted');
      try {
        localStorage.setItem('recentQueries_fallback', JSON.stringify(updated));
      } catch (fallbackError) {
        console.error('Fallback storage also failed', fallbackError);
      }
    }
  },
  
  // SECURITY FIX: Enhanced function to load stored queries with decryption
  loadStoredQueries: async () => {
    try {
      // Try to load from secure storage first
      const stored = await secureStorage.getItem('recentQueries');
      if (stored) {
        // Validate the structure of loaded queries
        const validQueries = stored.filter(q => 
          q && 
          q.id && 
          q.text && 
          q.timestamp
        );
        set({ recentQueries: validQueries });
        return;
      }
    } catch (e) {
      console.error('Failed to load queries from secure storage', e);
    }
    
    // Fallback to regular localStorage
    try {
      const fallbackStored = localStorage.getItem('recentQueries_fallback');
      if (fallbackStored) {
        const queries = JSON.parse(fallbackStored);
        const validQueries = queries.filter(q => 
          q && 
          q.id && 
          q.text && 
          q.timestamp
        );
        set({ recentQueries: validQueries });
        
        // Migrate to secure storage
        console.info('Migrating query history to secure storage');
        try {
          await secureStorage.setItem('recentQueries', validQueries);
          localStorage.removeItem('recentQueries_fallback');
        } catch (migrationError) {
          console.warn('Failed to migrate to secure storage', migrationError);
        }
        return;
      }
    } catch (e) {
      console.error('Failed to load queries from fallback storage', e);
      localStorage.removeItem('recentQueries_fallback');
    }
    
    // If both fail, start with empty array
    set({ recentQueries: [] });
  },
  
  // New function to get a specific query by ID
  getQueryById: (id) => {
    const queries = get().recentQueries;
    return queries.find(q => q.id === id) || null;
  },
  
  // SECURITY FIX: Remove a specific query with secure storage update
  removeQueryFromHistory: async (id) => {
    const current = get().recentQueries;
    const updated = current.filter(q => q.id !== id);
    
    set({ recentQueries: updated });
    
    // Update secure storage
    try {
      await secureStorage.setItem('recentQueries', updated);
    } catch (e) {
      console.error('Failed to update secure storage after removing query', e);
      // Fallback update
      try {
        localStorage.setItem('recentQueries_fallback', JSON.stringify(updated));
      } catch (fallbackError) {
        console.error('Fallback storage update also failed', fallbackError);
      }
    }
  },
  
  // SECURITY FIX: Clear all history with secure storage cleanup
  clearAllHistory: async () => {
    set({ recentQueries: [] });
    try {
      await secureStorage.removeItem('recentQueries');
      // Also clean up fallback storage
      localStorage.removeItem('recentQueries_fallback');
      localStorage.removeItem('recentQueries'); // Clean up legacy storage
    } catch (e) {
      console.error('Failed to clear secure storage', e);
    }
  },
  
  // Enhanced search function with better security considerations
  searchInHistory: (searchTerm) => {
    const queries = get().recentQueries;
    if (!searchTerm.trim()) return queries;
    
    // SECURITY FIX: Sanitize search term to prevent potential issues
    const term = searchTerm.toLowerCase().slice(0, 200); // Limit search term length
    return queries.filter(q => {
      try {
        return q.text.toLowerCase().includes(term) ||
               (q.response && q.response.toLowerCase().includes(term));
      } catch (e) {
        console.warn('Error searching query history item', e);
        return false;
      }
    });
  },
  
  // SECURITY FIX: New function to get storage statistics
  getStorageStats: () => {
    try {
      return secureStorage.getStats();
    } catch (e) {
      console.error('Failed to get storage stats', e);
      return { error: 'Unable to get storage statistics' };
    }
  },
  
  // SECURITY FIX: New function to clean up expired data
  cleanupExpiredData: async () => {
    try {
      await secureStorage.cleanup();
      return true;
    } catch (e) {
      console.error('Failed to cleanup expired data', e);
      return false;
    }
  },
}))

// Your existing report store remains unchanged
export const useReportStore = create((set) => ({
  reportData: null,
  reportHtml: null,
  reportPath: null,
  status: 'idle', // 'idle' | 'generating' | 'ready' | 'error'
  annotations: [],
  selectedText: '',
  
  setReportData: (reportData) => set({ reportData }),
  setReportHtml: (reportHtml) => set({ reportHtml }),
  setReportPath: (reportPath) => set({ reportPath }),
  setStatus: (status) => set({ status }),
  
  addAnnotation: (annotation) => set((state) => ({ 
    annotations: [...state.annotations, annotation] 
  })),
  
  updateAnnotation: (id, updatedAnnotation) => set((state) => ({
    annotations: state.annotations.map((ann) => 
      ann.id === id ? { ...ann, ...updatedAnnotation } : ann
    ),
  })),
  
  deleteAnnotation: (id) => set((state) => ({
    annotations: state.annotations.filter((ann) => ann.id !== id),
  })),
  
  setSelectedText: (selectedText) => set({ selectedText }),
  
  reset: () => set({ 
    reportData: null, 
    reportHtml: null, 
    reportPath: null,
    status: 'idle', 
    annotations: [], 
    selectedText: '' 
  }),
}))