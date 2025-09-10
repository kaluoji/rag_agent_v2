/**
 * Welcome screen component for empty chat state
 * Extracted from ChatInterface to separate welcome screen logic
 */
import React, { useState, useEffect } from 'react';
import { 
  Box, 
  Typography, 
  Grid,
  Fade,
  Zoom
} from '@mui/material';

// Import logo
import logoImage from '../assets/ablack.png';

/**
 * Animated welcome screen displayed when chat is empty
 */
const WelcomeScreen = () => {
  const [showWelcome, setShowWelcome] = useState(false);
  
  // Animation effect
  useEffect(() => {
    const timer = setTimeout(() => {
      setShowWelcome(true);
    }, 300);
    
    return () => clearTimeout(timer);
  }, []);

  return (
    <Box 
      sx={{ 
        display: 'flex', 
        flexDirection: 'column', 
        alignItems: 'center', 
        justifyContent: 'center',
        height: '100%',
        p: 4,
        // Move content slightly up
        mt: { xs: 0, sm: -5, md: -8 }
      }}
    >
      {/* Logo and text container with animation */}
      <Fade in={showWelcome} timeout={1000}>
        <Box>
          <Grid 
            container 
            spacing={2} 
            alignItems="center" 
            justifyContent="center"
            sx={{ mb: 3 }}
          >
            <Grid item xs={12} sm="auto" sx={{ textAlign: 'center' }}>
              <Zoom in={showWelcome} timeout={800}>
                <Box 
                  component="img" 
                  src={logoImage} 
                  alt="AgentIA Logo"
                  sx={{ 
                    height: 60,
                    maxWidth: '100%',
                    filter: 'drop-shadow(0 2px 4px rgba(0,0,0,0.1))'
                  }}
                />
              </Zoom>
            </Grid>
            <Grid item xs={12} sm="auto">
              <Typography 
                variant="h4" 
                color="primary.dark" 
                align="center" 
                fontWeight="500" 
                sx={{ 
                  ml: { sm: 2 },
                  fontSize: {
                    xs: '1.8rem',
                    sm: '2.2rem',
                    md: '2.2rem'
                  },
                  textShadow: '0 1px 2px rgba(0,0,0,0.05)'
                }}
              >
                ¿Listo para hablar de compliance?
              </Typography>
            </Grid>
          </Grid>
          
          {/* Decorative line with animation */}
          <Fade in={showWelcome} timeout={1500} style={{ transitionDelay: '500ms' }}>
            <Box 
              sx={{ 
                width: '80px', 
                height: '3px', 
                background: 'linear-gradient(to right, transparent, rgba(79, 6, 42, 0.7), transparent)', 
                borderRadius: '2px',
                mx: 'auto',
                mb: 4
              }} 
            />
          </Fade>
          
          {/* Descriptive text */}
          <Fade in={showWelcome} timeout={1500} style={{ transitionDelay: '700ms' }}>
            <Typography 
              variant="body1" 
              color="text.secondary" 
              align="center" 
              sx={{ 
                mt: 2, 
                opacity: 0.8,
                maxWidth: '600px',
                mx: 'auto'
              }}
            >
              Consulte cualquier duda normativa o regulatoria
            </Typography>
          </Fade>
        </Box>
      </Fade>
    </Box>
  );
};

export default WelcomeScreen;