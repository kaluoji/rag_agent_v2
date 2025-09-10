/**
 * Unit tests for useChatHistory custom hook
 * REFACTORING: Tests for the extracted chat history state management
 */
import { renderHook, act } from '@testing-library/react';
import { useChatHistory } from '../useChatHistory';

describe('useChatHistory', () => {
  test('should initialize with empty chat history', () => {
    const { result } = renderHook(() => useChatHistory());
    
    expect(result.current.chatHistory).toEqual([]);
  });

  test('should add user message to chat history', () => {
    const { result } = renderHook(() => useChatHistory());
    
    act(() => {
      result.current.addUserMessage('Test user message', false);
    });
    
    expect(result.current.chatHistory).toEqual([
      { isUser: true, text: 'Test user message', hasDocuments: false }
    ]);
  });

  test('should add user message with documents flag', () => {
    const { result } = renderHook(() => useChatHistory());
    
    act(() => {
      result.current.addUserMessage('Test message with docs', true);
    });
    
    expect(result.current.chatHistory).toEqual([
      { isUser: true, text: 'Test message with docs', hasDocuments: true }
    ]);
  });

  test('should add response to chat history', () => {
    const { result } = renderHook(() => useChatHistory());
    
    act(() => {
      result.current.addResponseToChat('Agent response');
    });
    
    expect(result.current.chatHistory).toEqual([
      { isUser: false, text: 'Agent response' }
    ]);
  });

  test('should maintain message order', () => {
    const { result } = renderHook(() => useChatHistory());
    
    act(() => {
      result.current.addUserMessage('First message', false);
      result.current.addResponseToChat('First response');
      result.current.addUserMessage('Second message', true);
    });
    
    expect(result.current.chatHistory).toEqual([
      { isUser: true, text: 'First message', hasDocuments: false },
      { isUser: false, text: 'First response' },
      { isUser: true, text: 'Second message', hasDocuments: true }
    ]);
  });

  test('should clear chat history', () => {
    const { result } = renderHook(() => useChatHistory());
    
    act(() => {
      result.current.addUserMessage('Test message', false);
      result.current.addResponseToChat('Test response');
    });
    
    expect(result.current.chatHistory).toHaveLength(2);
    
    act(() => {
      result.current.clearChatHistory();
    });
    
    expect(result.current.chatHistory).toEqual([]);
  });
});