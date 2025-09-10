/**
 * Unit tests for ChatMessage component
 * REFACTORING: Tests for the extracted message display component
 */
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { ThemeProvider, createTheme } from '@mui/material/styles';
import ChatMessage from '../ChatMessage';

// Mock the assets
jest.mock('../../assets/a.png', () => 'agent-avatar-mock');

const theme = createTheme();

// Test wrapper with theme
const renderWithTheme = (component) => {
  return render(
    <ThemeProvider theme={theme}>
      {component}
    </ThemeProvider>
  );
};

describe('ChatMessage', () => {
  const mockOnViewReport = jest.fn();

  beforeEach(() => {
    mockOnViewReport.mockClear();
  });

  test('should render user message correctly', () => {
    renderWithTheme(
      <ChatMessage 
        message="Hello, this is a user message" 
        isUser={true} 
        onViewReport={mockOnViewReport}
      />
    );
    
    expect(screen.getByText('Hello, this is a user message')).toBeInTheDocument();
    expect(screen.getByText('U')).toBeInTheDocument(); // User avatar
  });

  test('should render agent message correctly', () => {
    renderWithTheme(
      <ChatMessage 
        message="Hello, this is an agent response" 
        isUser={false} 
        onViewReport={mockOnViewReport}
      />
    );
    
    expect(screen.getByText('Hello, this is an agent response')).toBeInTheDocument();
  });

  test('should highlight compliance phrase in user message', () => {
    renderWithTheme(
      <ChatMessage 
        message="¿Listo para hablar compliance? Let's start" 
        isUser={true} 
        onViewReport={mockOnViewReport}
      />
    );
    
    const highlightedElement = screen.getByText('¿Listo para hablar compliance?');
    expect(highlightedElement).toHaveClass('highlighted-text');
  });

  test('should render markdown content for agent messages', () => {
    const markdownMessage = `
# Heading
This is **bold** text and this is *italic* text.
- Item 1
- Item 2
    `;
    
    renderWithTheme(
      <ChatMessage 
        message={markdownMessage} 
        isUser={false} 
        onViewReport={mockOnViewReport}
      />
    );
    
    // Check if markdown is rendered as HTML
    expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument();
    expect(screen.getByText('Item 1')).toBeInTheDocument();
    expect(screen.getByText('Item 2')).toBeInTheDocument();
  });

  test('should detect and display report preview button', () => {
    const messageWithReport = `
Análisis completado.

Título: Reporte de Análisis GAP
Ubicación: /reports/Reporte_Normativo_20240101_120000.docx
    `;
    
    renderWithTheme(
      <ChatMessage 
        message={messageWithReport} 
        isUser={false} 
        onViewReport={mockOnViewReport}
      />
    );
    
    expect(screen.getByText(/Documento generado:/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /ver documento/i })).toBeInTheDocument();
  });

  test('should call onViewReport when preview button is clicked', () => {
    const messageWithReport = `
Título: Reporte de Análisis GAP
Ubicación: /reports/Reporte_Normativo_20240101_120000.docx
    `;
    
    renderWithTheme(
      <ChatMessage 
        message={messageWithReport} 
        isUser={false} 
        onViewReport={mockOnViewReport}
      />
    );
    
    const previewButton = screen.getByRole('button', { name: /ver documento/i });
    fireEvent.click(previewButton);
    
    expect(mockOnViewReport).toHaveBeenCalledWith({
      title: 'Reporte de Análisis GAP',
      path: '/reports/Reporte_Normativo_20240101_120000.docx'
    });
  });

  test('should not show report button for messages without report info', () => {
    renderWithTheme(
      <ChatMessage 
        message="Regular agent response without report" 
        isUser={false} 
        onViewReport={mockOnViewReport}
      />
    );
    
    expect(screen.queryByText(/Documento generado:/)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /ver documento/i })).not.toBeInTheDocument();
  });

  test('should apply correct styling for user vs agent messages', () => {
    const { rerender } = renderWithTheme(
      <ChatMessage 
        message="User message" 
        isUser={true} 
        onViewReport={mockOnViewReport}
      />
    );
    
    // Check user message styling
    const userMessage = screen.getByText('User message').closest('.MuiPaper-root');
    expect(userMessage).toHaveStyle({ backgroundColor: 'rgb(79, 6, 42)' });
    
    // Re-render with agent message
    rerender(
      <ThemeProvider theme={theme}>
        <ChatMessage 
          message="Agent message" 
          isUser={false} 
          onViewReport={mockOnViewReport}
        />
      </ThemeProvider>
    );
    
    // Check agent message styling
    const agentMessage = screen.getByText('Agent message').closest('.MuiPaper-root');
    expect(agentMessage).not.toHaveStyle({ backgroundColor: 'rgb(79, 6, 42)' });
  });

  test('should handle malformed report information gracefully', () => {
    const messageWithPartialReport = `
Título: Incomplete Report
Some other content without location
    `;
    
    renderWithTheme(
      <ChatMessage 
        message={messageWithPartialReport} 
        isUser={false} 
        onViewReport={mockOnViewReport}
      />
    );
    
    // Should not show report button for incomplete report info
    expect(screen.queryByText(/Documento generado:/)).not.toBeInTheDocument();
  });
});