# Custom Hooks Documentation

## **Overview**

This directory contains custom React hooks extracted from the ChatInterface component refactoring. These hooks follow the React Hooks pattern and provide reusable stateful logic for the chat application.

## **Available Hooks**

### **1. `useChatHistory`**

Manages chat message history state and operations.

**Usage:**
```javascript
import { useChatHistory } from '../hooks/useChatHistory';

function MyChatComponent() {
  const { chatHistory, addUserMessage, addResponseToChat, clearChatHistory } = useChatHistory();
  
  // Add a user message
  addUserMessage("Hello!", false);
  
  // Add agent response
  addResponseToChat("Hi there!");
  
  // Clear all messages
  clearChatHistory();
}
```

**API:**
- `chatHistory: Array` - Array of message objects
- `addUserMessage(message: string, hasDocuments: boolean)` - Add user message
- `addResponseToChat(response: string)` - Add agent response
- `clearChatHistory()` - Clear all messages

**Message Object Structure:**
```javascript
{
  isUser: boolean,
  text: string,
  hasDocuments?: boolean // Only for user messages
}
```

### **2. `useDocumentUpload`**

Manages document upload state and file processing operations.

**Usage:**
```javascript
import { useDocumentUpload } from '../hooks/useDocumentUpload';

function DocumentHandlingComponent() {
  const {
    showDocumentUploader,
    uploadedDocuments,
    isGapAnalysisMode,
    handleDirectFileSelection,
    handleToggleDocumentUploader,
    clearDocuments,
    processDocumentsToBase64
  } = useDocumentUpload();
  
  // Handle file selection
  const handleFileUpload = async (file) => {
    const success = await handleDirectFileSelection(file);
    if (success) {
      console.log('File uploaded successfully');
    }
  };
}
```

**API:**
- `showDocumentUploader: boolean` - Whether uploader UI is visible
- `uploadedDocuments: Array` - Array of uploaded document objects
- `isGapAnalysisMode: boolean` - Whether GAP analysis mode is active
- `handleDirectFileSelection(file: File): Promise<boolean>` - Process file upload
- `handleToggleDocumentUploader()` - Toggle document uploader visibility
- `clearDocuments()` - Clear all uploaded documents
- `processDocumentsToBase64(documents: Array): Promise<Array|null>` - Convert documents to base64

**File Validation Rules:**
- Maximum size: 10MB
- Allowed extensions: .pdf, .docx, .txt
- Automatic type validation

### **3. `useChatScrolling`**

Manages chat scrolling behavior with performance optimization for large histories.

**Usage:**
```javascript
import { useChatScrolling } from '../hooks/useChatScrolling';

function ChatContainer({ chatHistory }) {
  const VIRTUALIZATION_THRESHOLD = 50;
  const useVirtualization = chatHistory.length >= VIRTUALIZATION_THRESHOLD;
  
  const { messagesEndRef, virtualizedChatRef } = useChatScrolling(
    chatHistory.length, 
    useVirtualization
  );
  
  return (
    <div>
      {useVirtualization ? (
        <VirtualizedChat ref={virtualizedChatRef} />
      ) : (
        <div>
          {/* Regular messages */}
          <div ref={messagesEndRef} />
        </div>
      )}
    </div>
  );
}
```

**API:**
- `messagesEndRef: RefObject` - Ref for scroll-to-bottom in regular mode
- `virtualizedChatRef: RefObject` - Ref for virtualized chat component
- Auto-scrolling behavior for new messages
- Performance monitoring in development mode

**Features:**
- Automatic scroll-to-bottom on new messages
- Performance optimization with 50ms delay
- Development mode logging for virtualization decisions
- Smooth scroll behavior

## **Design Principles**

### **1. Single Responsibility**
Each hook has a focused, single responsibility:
- `useChatHistory`: Chat state only
- `useDocumentUpload`: Document handling only
- `useChatScrolling`: Scroll behavior only

### **2. Reusability**
Hooks are designed to be reused across different components without modification.

### **3. Performance**
- Optimized with `useCallback` for stable function references
- Minimal re-renders through proper dependency arrays
- Memory-efficient state management

### **4. Type Safety**
All hooks include JSDoc comments for better IDE support and documentation.

## **Testing**

Each hook has comprehensive unit tests located in `__tests__/`:

- `useChatHistory.test.js` - Tests all chat history operations
- `useDocumentUpload.test.js` - Tests file upload and validation
- `useChatScrolling.test.js` - Tests scroll behavior (if needed)

## **Integration with Components**

These hooks are designed to work together in the ChatInterface component:

```javascript
import { useChatHistory } from '../hooks/useChatHistory';
import { useDocumentUpload } from '../hooks/useDocumentUpload';
import { useChatScrolling } from '../hooks/useChatScrolling';

function ChatInterface() {
  // State management hooks
  const { chatHistory, addUserMessage, addResponseToChat } = useChatHistory();
  const { uploadedDocuments, processDocumentsToBase64 } = useDocumentUpload();
  const { messagesEndRef } = useChatScrolling(chatHistory.length, false);
  
  // Business logic using multiple hooks
  const handleSubmit = async (message) => {
    const documents = await processDocumentsToBase64(uploadedDocuments);
    addUserMessage(message, documents !== null);
    // ... rest of submit logic
  };
}
```

## **Best Practices**

### **Using These Hooks:**

1. **Import only what you need:**
   ```javascript
   const { chatHistory, addUserMessage } = useChatHistory();
   ```

2. **Handle async operations properly:**
   ```javascript
   const handleFile = async (file) => {
     const success = await handleDirectFileSelection(file);
     if (!success) {
       // Handle validation error
     }
   };
   ```

3. **Use with proper error boundaries:**
   ```javascript
   try {
     const result = await processDocumentsToBase64(documents);
   } catch (error) {
     // Handle processing error
   }
   ```

### **Performance Considerations:**

1. **Avoid unnecessary re-renders:**
   - Hooks use `useCallback` internally
   - Destructure only needed values
   - Use stable references for event handlers

2. **Memory management:**
   - Clear documents when no longer needed
   - Use virtualization for large chat histories
   - Monitor component unmounting for cleanup

## **Future Enhancements**

Possible improvements for these hooks:

1. **Persistence:** Add localStorage integration for chat history
2. **Real-time:** Add WebSocket support for live updates
3. **Caching:** Add intelligent caching for processed documents
4. **Accessibility:** Add keyboard navigation support
5. **Internationalization:** Add i18n support for error messages