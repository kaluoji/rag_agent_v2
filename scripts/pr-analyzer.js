/**
 * PR Analysis Module for GitHub Actions
 * Provides comprehensive analysis capabilities for pull requests
 */

const fs = require('fs');
const path = require('path');

/**
 * Analyzes PR changes and returns analysis data
 * @param {Object} context - GitHub Actions context
 * @param {Object} outputs - Step outputs from previous analyze step
 * @returns {Object} Analysis results
 */
function analyze(context, outputs) {
  const analysisResult = {
    labels: [],
    recommendations: [],
    riskLevel: 'low',
    complexity: 'simple',
    hasBreakingChanges: false,
    requiresSecurityReview: false
  };

  // Validate inputs
  if (!outputs || !context) {
    throw new Error('Missing required inputs: context or outputs');
  }

  try {
    // Size-based analysis
    const prSize = outputs.pr_size || 'M';
    analysisResult.labels.push(`size:${prSize}`);

    // Component-based labeling
    const backendChanges = parseInt(outputs.backend_changes || 0);
    const frontendChanges = parseInt(outputs.frontend_changes || 0);
    const docsChanges = parseInt(outputs.docs_changes || 0);
    const testChanges = parseInt(outputs.test_changes || 0);
    const configChanges = parseInt(outputs.config_changes || 0);

    if (backendChanges > 0) {
      analysisResult.labels.push('backend');
      
      // Check for API changes
      if (outputs.changed_files && outputs.changed_files.includes('api/')) {
        analysisResult.labels.push('api-change');
        analysisResult.requiresSecurityReview = true;
      }
    }

    if (frontendChanges > 0) {
      analysisResult.labels.push('frontend');
      
      // Check for UI changes
      if (outputs.changed_files && outputs.changed_files.includes('components/')) {
        analysisResult.labels.push('ui-change');
      }
    }

    if (docsChanges > 0) {
      analysisResult.labels.push('documentation');
    }

    if (testChanges > 0) {
      analysisResult.labels.push('tests');
    }

    if (configChanges > 0) {
      analysisResult.labels.push('configuration');
      analysisResult.requiresSecurityReview = true;
    }

    // Risk assessment based on changes
    const totalChanges = parseInt(outputs.total_changes || 0);
    if (totalChanges > 1000) {
      analysisResult.riskLevel = 'high';
      analysisResult.complexity = 'complex';
    } else if (totalChanges > 400) {
      analysisResult.riskLevel = 'medium';
      analysisResult.complexity = 'moderate';
    }

    // Title and description analysis
    if (context.payload && context.payload.pull_request) {
      const title = context.payload.pull_request.title.toLowerCase();
      const body = context.payload.pull_request.body || '';

      // Type detection
      if (title.includes('feat') || title.includes('feature')) {
        analysisResult.labels.push('enhancement');
      }
      if (title.includes('fix') || title.includes('bug')) {
        analysisResult.labels.push('bug');
      }
      if (title.includes('refactor')) {
        analysisResult.labels.push('refactoring');
      }
      if (title.includes('docs')) {
        analysisResult.labels.push('documentation');
      }
      if (title.includes('test')) {
        analysisResult.labels.push('tests');
      }
      if (title.includes('breaking')) {
        analysisResult.labels.push('breaking-change');
        analysisResult.hasBreakingChanges = true;
        analysisResult.riskLevel = 'high';
      }
      if (title.includes('security')) {
        analysisResult.labels.push('security');
        analysisResult.requiresSecurityReview = true;
      }
      if (title.includes('deps') || title.includes('dependency')) {
        analysisResult.labels.push('dependencies');
      }

      // Priority detection
      if (title.includes('urgent') || title.includes('critical') || body.includes('URGENT')) {
        analysisResult.labels.push('priority:high');
      } else if (title.includes('minor') || body.includes('nice to have')) {
        analysisResult.labels.push('priority:low');
      } else {
        analysisResult.labels.push('priority:medium');
      }

      // Security patterns detection
      const securityPatterns = [
        /auth|login|password|token|secret|key/i,
        /encrypt|decrypt|hash|crypto/i,
        /permission|role|access|admin/i,
        /cors|csrf|xss|sql.*injection/i
      ];

      const hasSecurityChanges = securityPatterns.some(pattern => 
        pattern.test(title) || pattern.test(body) || 
        (outputs.changed_files && pattern.test(outputs.changed_files))
      );

      if (hasSecurityChanges) {
        analysisResult.labels.push('security-review-required');
        analysisResult.requiresSecurityReview = true;
      }
    }

    // Generate recommendations
    if (analysisResult.riskLevel === 'high') {
      analysisResult.recommendations.push('Consider breaking this PR into smaller chunks');
      analysisResult.recommendations.push('Ensure comprehensive testing');
      analysisResult.recommendations.push('Request additional reviewers');
    }

    if (analysisResult.hasBreakingChanges) {
      analysisResult.recommendations.push('Document breaking changes in CHANGELOG');
      analysisResult.recommendations.push('Update migration guide');
      analysisResult.recommendations.push('Consider feature flag for gradual rollout');
    }

    if (analysisResult.requiresSecurityReview) {
      analysisResult.recommendations.push('Security team review required');
      analysisResult.recommendations.push('Run additional security scans');
    }

    if (testChanges === 0 && (backendChanges > 0 || frontendChanges > 0)) {
      analysisResult.recommendations.push('Consider adding tests for new functionality');
      analysisResult.labels.push('needs-tests');
    }

    // Complexity analysis
    const fileTypes = outputs.changed_files ? outputs.changed_files.split('\n') : [];
    const uniqueDirectories = new Set(
      fileTypes
        .filter(file => file.trim())
        .map(file => path.dirname(file))
    ).size;

    if (uniqueDirectories > 5) {
      analysisResult.complexity = 'complex';
      analysisResult.recommendations.push('Changes span multiple modules - ensure integration testing');
    }

  } catch (error) {
    console.error('Error during PR analysis:', error);
    // Return minimal safe analysis
    return {
      labels: ['needs-review'],
      recommendations: ['Manual review required due to analysis error'],
      riskLevel: 'medium',
      complexity: 'unknown',
      hasBreakingChanges: false,
      requiresSecurityReview: false
    };
  }

  return analysisResult;
}

/**
 * Formats analysis results for GitHub Actions output
 * @param {Object} analysis - Analysis results
 * @returns {string} Formatted output
 */
function formatAnalysisOutput(analysis) {
  const output = {
    labels: analysis.labels.join(','),
    risk_level: analysis.riskLevel,
    complexity: analysis.complexity,
    has_breaking_changes: analysis.hasBreakingChanges,
    requires_security_review: analysis.requiresSecurityReview,
    recommendations: analysis.recommendations.join('\\n')
  };

  return Object.entries(output)
    .map(([key, value]) => `${key}=${value}`)
    .join('\n');
}

/**
 * Main analysis function that can be called from GitHub Actions
 * @param {Object} context - GitHub context
 * @param {Object} outputs - Previous step outputs
 * @returns {Object} Analysis results
 */
function analyzeWithContext(context, outputs) {
  try {
    const analysis = analyze(context, outputs);
    
    // Log analysis results
    console.log('PR Analysis Results:');
    console.log(`- Risk Level: ${analysis.riskLevel}`);
    console.log(`- Complexity: ${analysis.complexity}`);
    console.log(`- Labels: ${analysis.labels.join(', ')}`);
    console.log(`- Breaking Changes: ${analysis.hasBreakingChanges}`);
    console.log(`- Security Review Required: ${analysis.requiresSecurityReview}`);
    
    if (analysis.recommendations.length > 0) {
      console.log('- Recommendations:');
      analysis.recommendations.forEach(rec => console.log(`  * ${rec}`));
    }

    return analysis;
  } catch (error) {
    console.error('Analysis failed:', error);
    throw error;
  }
}

// Export functions for use in GitHub Actions
module.exports = {
  analyze: analyzeWithContext,
  formatAnalysisOutput
};

// Support for direct execution (for testing)
if (require.main === module) {
  // Test data for development
  const testContext = {
    payload: {
      pull_request: {
        title: 'feat: add new authentication system',
        body: 'This PR introduces a new JWT-based authentication system with enhanced security features.'
      }
    }
  };

  const testOutputs = {
    pr_size: 'L',
    backend_changes: 15,
    frontend_changes: 8,
    docs_changes: 2,
    test_changes: 5,
    config_changes: 1,
    total_changes: 450,
    changed_files: 'backend/app/auth/jwt.py\nbackend/app/api/auth.py\nfrontend/src/components/Login.tsx'
  };

  try {
    const analysis = analyzeWithContext(testContext, testOutputs);
    console.log('\nFormatted Output:');
    console.log(formatAnalysisOutput(analysis));
  } catch (error) {
    console.error('Test failed:', error);
    process.exit(1);
  }
}