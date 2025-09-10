import { useRef, useCallback, useEffect, useState } from 'react';

/**
 * Custom hook for managing document processing with Web Workers
 * Provides non-blocking document processing with progress tracking
 */
export const useDocumentWorker = () => {
    const workerRef = useRef(null);
    const tasksRef = useRef(new Map());
    const taskIdRef = useRef(0);
    
    const [isWorkerReady, setIsWorkerReady] = useState(false);
    const [workerInfo, setWorkerInfo] = useState(null);
    const [activeTasks, setActiveTasks] = useState(new Set());

    // Initialize worker
    useEffect(() => {
        if (!workerRef.current) {
            try {
                workerRef.current = new Worker('/workers/documentWorker.js');
                
                workerRef.current.onmessage = (event) => {
                    const { type, data, taskId } = event.data;
                    
                    switch (type) {
                        case 'ready':
                            setIsWorkerReady(true);
                            setWorkerInfo(data);
                            console.log('Document worker ready:', data);
                            break;
                            
                        case 'progress':
                            if (tasksRef.current.has(taskId)) {
                                const task = tasksRef.current.get(taskId);
                                if (task.onProgress) {
                                    task.onProgress(data);
                                }
                            }
                            break;
                            
                        case 'result':
                            if (tasksRef.current.has(taskId)) {
                                const task = tasksRef.current.get(taskId);
                                setActiveTasks(prev => {
                                    const newSet = new Set(prev);
                                    newSet.delete(taskId);
                                    return newSet;
                                });
                                
                                if (task.onSuccess) {
                                    task.onSuccess(data.data, data);
                                }
                                tasksRef.current.delete(taskId);
                            }
                            break;
                            
                        case 'error':
                            if (tasksRef.current.has(taskId)) {
                                const task = tasksRef.current.get(taskId);
                                setActiveTasks(prev => {
                                    const newSet = new Set(prev);
                                    newSet.delete(taskId);
                                    return newSet;
                                });
                                
                                if (task.onError) {
                                    task.onError(new Error(data.error));
                                }
                                tasksRef.current.delete(taskId);
                            }
                            break;
                            
                        case 'cancelled':
                            if (tasksRef.current.has(taskId)) {
                                const task = tasksRef.current.get(taskId);
                                setActiveTasks(prev => {
                                    const newSet = new Set(prev);
                                    newSet.delete(taskId);
                                    return newSet;
                                });
                                
                                if (task.onCancel) {
                                    task.onCancel();
                                }
                                tasksRef.current.delete(taskId);
                            }
                            break;
                    }
                };
                
                workerRef.current.onerror = (error) => {
                    console.error('Document worker error:', error);
                    setIsWorkerReady(false);
                };
                
            } catch (error) {
                console.error('Failed to create document worker:', error);
                setIsWorkerReady(false);
            }
        }

        return () => {
            if (workerRef.current) {
                workerRef.current.terminate();
                workerRef.current = null;
            }
        };
    }, []);

    /**
     * Process a document file using the web worker
     */
    const processDocument = useCallback((file, options = {}) => {
        return new Promise((resolve, reject) => {
            if (!isWorkerReady || !workerRef.current) {
                reject(new Error('Document worker not ready'));
                return;
            }

            const taskId = ++taskIdRef.current;
            
            const task = {
                onSuccess: (result, metadata) => {
                    resolve({ result, metadata });
                },
                onError: (error) => {
                    reject(error);
                },
                onProgress: options.onProgress || null,
                onCancel: options.onCancel || null
            };
            
            tasksRef.current.set(taskId, task);
            setActiveTasks(prev => new Set(prev).add(taskId));
            
            workerRef.current.postMessage({
                type: 'process',
                taskId: taskId,
                data: {
                    file: file,
                    options: {
                        chunkSize: options.chunkSize || 1000,
                        extractMetadata: options.extractMetadata !== false,
                        ...options
                    }
                }
            });
            
            // Return task ID for potential cancellation
            return taskId;
        });
    }, [isWorkerReady]);

    /**
     * Cancel a running document processing task
     */
    const cancelTask = useCallback((taskId) => {
        if (workerRef.current && tasksRef.current.has(taskId)) {
            workerRef.current.postMessage({
                type: 'cancel',
                taskId: taskId
            });
        }
    }, []);

    /**
     * Process multiple documents concurrently
     */
    const processDocuments = useCallback(async (files, options = {}) => {
        const maxConcurrent = options.maxConcurrent || 3;
        const results = [];
        const errors = [];
        
        // Process files in batches to avoid overwhelming the worker
        for (let i = 0; i < files.length; i += maxConcurrent) {
            const batch = files.slice(i, i + maxConcurrent);
            const batchPromises = batch.map(async (file, index) => {
                try {
                    const globalIndex = i + index;
                    const fileOptions = {
                        ...options,
                        onProgress: options.onProgress ? 
                            (progress) => options.onProgress(progress, globalIndex, file) : 
                            null
                    };
                    
                    const result = await processDocument(file, fileOptions);
                    return { index: globalIndex, file, result: result.result, success: true };
                } catch (error) {
                    return { index: globalIndex, file, error, success: false };
                }
            });
            
            const batchResults = await Promise.allSettled(batchPromises);
            
            batchResults.forEach(({ value }) => {
                if (value.success) {
                    results.push(value);
                } else {
                    errors.push(value);
                }
            });
        }
        
        return { results, errors };
    }, [processDocument]);

    /**
     * Get worker performance metrics
     */
    const getMetrics = useCallback(() => {
        return {
            isReady: isWorkerReady,
            activeTasks: activeTasks.size,
            supportedTypes: workerInfo?.supportedTypes || [],
            maxFileSize: workerInfo?.maxFileSize || 0,
            totalTasksProcessed: taskIdRef.current
        };
    }, [isWorkerReady, activeTasks.size, workerInfo]);

    /**
     * Check if a file is supported
     */
    const isFileSupported = useCallback((file) => {
        if (!workerInfo?.supportedTypes) return false;
        
        const extension = '.' + file.name.split('.').pop().toLowerCase();
        return workerInfo.supportedTypes.includes(extension);
    }, [workerInfo]);

    /**
     * Validate file before processing
     */
    const validateFile = useCallback((file) => {
        if (!file) {
            return { valid: false, error: 'No file provided' };
        }

        if (!isFileSupported(file)) {
            const extension = '.' + file.name.split('.').pop().toLowerCase();
            return { 
                valid: false, 
                error: `Unsupported file type: ${extension}. Supported types: ${workerInfo?.supportedTypes?.join(', ') || 'none'}` 
            };
        }

        if (workerInfo?.maxFileSize && file.size > workerInfo.maxFileSize) {
            return { 
                valid: false, 
                error: `File too large. Maximum size is ${Math.round(workerInfo.maxFileSize / 1024 / 1024)}MB` 
            };
        }

        return { valid: true };
    }, [isFileSupported, workerInfo]);

    return {
        // Core functionality
        processDocument,
        processDocuments,
        cancelTask,
        
        // Validation and utilities
        validateFile,
        isFileSupported,
        getMetrics,
        
        // State
        isWorkerReady,
        activeTasks: Array.from(activeTasks),
        workerInfo,
        
        // Computed properties
        hasActiveTasks: activeTasks.size > 0,
        canProcessFiles: isWorkerReady && activeTasks.size < 10 // Limit concurrent tasks
    };
};

export default useDocumentWorker;