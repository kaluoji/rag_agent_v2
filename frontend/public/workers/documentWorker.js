// Document Processing Web Worker
// Handles document parsing without blocking the main UI thread

class DocumentProcessor {
    constructor() {
        this.supportedTypes = ['.pdf', '.docx', '.txt', '.doc'];
        this.maxFileSize = 10 * 1024 * 1024; // 10MB
    }

    async processDocument(file, options = {}) {
        const startTime = performance.now();
        
        try {
            // Validate file
            const validation = this.validateFile(file);
            if (!validation.valid) {
                throw new Error(validation.error);
            }

            // Update progress
            this.reportProgress(10, 'Validating file...');

            let result;
            const fileType = this.getFileType(file.name);
            
            switch (fileType) {
                case '.txt':
                    result = await this.processTextFile(file, options);
                    break;
                case '.pdf':
                    result = await this.processPDFFile(file, options);
                    break;
                case '.docx':
                case '.doc':
                    result = await this.processWordFile(file, options);
                    break;
                default:
                    throw new Error(`Unsupported file type: ${fileType}`);
            }

            const processingTime = performance.now() - startTime;
            
            return {
                success: true,
                data: result,
                metadata: {
                    fileName: file.name,
                    fileSize: file.size,
                    fileType: fileType,
                    processingTime: processingTime,
                    timestamp: Date.now()
                }
            };

        } catch (error) {
            return {
                success: false,
                error: error.message,
                metadata: {
                    fileName: file.name,
                    fileSize: file.size,
                    processingTime: performance.now() - startTime
                }
            };
        }
    }

    validateFile(file) {
        if (!file) {
            return { valid: false, error: 'No file provided' };
        }

        if (file.size > this.maxFileSize) {
            return { 
                valid: false, 
                error: `File too large. Maximum size is ${this.maxFileSize / 1024 / 1024}MB` 
            };
        }

        const fileType = this.getFileType(file.name);
        if (!this.supportedTypes.includes(fileType)) {
            return { 
                valid: false, 
                error: `Unsupported file type: ${fileType}. Supported types: ${this.supportedTypes.join(', ')}` 
            };
        }

        return { valid: true };
    }

    getFileType(filename) {
        return '.' + filename.split('.').pop().toLowerCase();
    }

    async processTextFile(file, options) {
        this.reportProgress(30, 'Reading text file...');
        
        const text = await this.readFileAsText(file);
        
        this.reportProgress(60, 'Processing text content...');
        
        // Simple text processing - split into chunks for better handling
        const chunks = this.splitTextIntoChunks(text, options.chunkSize || 1000);
        
        this.reportProgress(90, 'Finalizing text processing...');
        
        return {
            content: text,
            chunks: chunks,
            wordCount: text.split(/\s+/).length,
            characterCount: text.length,
            type: 'text'
        };
    }

    async processPDFFile(file, options) {
        this.reportProgress(30, 'Processing PDF file...');
        
        // For PDF processing, we'll convert to base64 and let the backend handle it
        // This is because PDF parsing requires specialized libraries
        const base64 = await this.readFileAsBase64(file);
        
        this.reportProgress(70, 'Extracting PDF metadata...');
        
        // Extract basic metadata
        const metadata = {
            pages: 'Unknown', // Would need PDF.js or similar to extract
            size: file.size,
            lastModified: new Date(file.lastModified)
        };
        
        this.reportProgress(90, 'Finalizing PDF processing...');
        
        return {
            content: base64,
            metadata: metadata,
            type: 'pdf',
            requiresServerProcessing: true
        };
    }

    async processWordFile(file, options) {
        this.reportProgress(30, 'Processing Word document...');
        
        // For Word documents, convert to base64 and let backend handle
        // Client-side Word parsing would require mammoth.js or similar
        const base64 = await this.readFileAsBase64(file);
        
        this.reportProgress(70, 'Extracting document metadata...');
        
        const metadata = {
            size: file.size,
            lastModified: new Date(file.lastModified),
            type: file.type
        };
        
        this.reportProgress(90, 'Finalizing Word document processing...');
        
        return {
            content: base64,
            metadata: metadata,
            type: 'word',
            requiresServerProcessing: true
        };
    }

    splitTextIntoChunks(text, chunkSize) {
        const chunks = [];
        const sentences = text.split(/[.!?]+/).filter(s => s.trim().length > 0);
        
        let currentChunk = '';
        
        for (const sentence of sentences) {
            if (currentChunk.length + sentence.length <= chunkSize) {
                currentChunk += sentence + '. ';
            } else {
                if (currentChunk.trim()) {
                    chunks.push(currentChunk.trim());
                }
                currentChunk = sentence + '. ';
            }
        }
        
        if (currentChunk.trim()) {
            chunks.push(currentChunk.trim());
        }
        
        return chunks;
    }

    async readFileAsText(file) {
        return new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = (e) => resolve(e.target.result);
            reader.onerror = (e) => reject(new Error('Failed to read file as text'));
            reader.readAsText(file, 'UTF-8');
        });
    }

    async readFileAsBase64(file) {
        return new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = (e) => {
                // Remove the data URL prefix (e.g., "data:application/pdf;base64,")
                const base64 = e.target.result.split(',')[1];
                resolve(base64);
            };
            reader.onerror = (e) => reject(new Error('Failed to read file as base64'));
            reader.readAsDataURL(file);
        });
    }

    reportProgress(percentage, message) {
        self.postMessage({
            type: 'progress',
            data: {
                percentage: Math.min(100, Math.max(0, percentage)),
                message: message
            }
        });
    }
}

// Web Worker message handler
const processor = new DocumentProcessor();

self.addEventListener('message', async (event) => {
    const { type, data, taskId } = event.data;
    
    switch (type) {
        case 'process':
            try {
                const result = await processor.processDocument(data.file, data.options);
                self.postMessage({
                    type: 'result',
                    taskId: taskId,
                    data: result
                });
            } catch (error) {
                self.postMessage({
                    type: 'error',
                    taskId: taskId,
                    data: { error: error.message }
                });
            }
            break;
            
        case 'cancel':
            // Handle cancellation if needed
            self.postMessage({
                type: 'cancelled',
                taskId: taskId
            });
            break;
            
        default:
            self.postMessage({
                type: 'error',
                taskId: taskId,
                data: { error: `Unknown message type: ${type}` }
            });
    }
});

// Worker ready signal
self.postMessage({
    type: 'ready',
    data: {
        supportedTypes: processor.supportedTypes,
        maxFileSize: processor.maxFileSize
    }
});