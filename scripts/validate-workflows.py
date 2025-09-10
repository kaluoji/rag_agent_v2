#!/usr/bin/env python3
"""
GitHub Actions Workflow Validation Script
Validates YAML syntax and checks for common issues in workflow files.
"""

import yaml
import os
import sys
import re
from pathlib import Path

def validate_yaml_syntax(filepath):
    """Validate YAML syntax of a file."""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Parse YAML
        yaml.safe_load(content)
        return True, None
    except yaml.YAMLError as e:
        return False, f"YAML syntax error: {str(e)}"
    except Exception as e:
        return False, f"Error reading file: {str(e)}"

def validate_workflow_structure(filepath):
    """Validate GitHub Actions workflow structure."""
    issues = []
    
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        
        workflow = yaml.safe_load(content)
        
        # Check required top-level keys (handle both 'on' and True as keys)
        required_keys = ['name', 'jobs']
        for key in required_keys:
            if key not in workflow:
                issues.append(f"Missing required key: {key}")
        
        # Check for trigger events (can be 'on' or boolean True)
        has_trigger = 'on' in workflow or True in workflow
        if not has_trigger:
            issues.append("Missing trigger events ('on' key)")
        
        # Check jobs structure
        if 'jobs' in workflow:
            for job_name, job_config in workflow['jobs'].items():
                if not isinstance(job_config, dict):
                    issues.append(f"Job '{job_name}' must be a dictionary")
                    continue
                
                # Check required job keys
                if 'runs-on' not in job_config:
                    issues.append(f"Job '{job_name}' missing 'runs-on'")
                
                # Check steps structure
                if 'steps' in job_config:
                    if not isinstance(job_config['steps'], list):
                        issues.append(f"Job '{job_name}' steps must be a list")
                    else:
                        for i, step in enumerate(job_config['steps']):
                            if not isinstance(step, dict):
                                issues.append(f"Job '{job_name}' step {i} must be a dictionary")
                                continue
                            
                            # Check step has either 'uses' or 'run'
                            if 'uses' not in step and 'run' not in step:
                                issues.append(f"Job '{job_name}' step {i} must have either 'uses' or 'run'")
        
        # Check for common security issues
        secrets_pattern = r'\$\{\{\s*secrets\.\w+\s*\}\}'
        if re.search(secrets_pattern, content):
            # This is actually good practice, just noting
            pass
        
        # Check for hardcoded credentials
        credential_patterns = [
            r'password\s*[:=]\s*[\'"][^\'"]+[\'"]',
            r'token\s*[:=]\s*[\'"][^\'"]+[\'"]',
            r'api[_-]?key\s*[:=]\s*[\'"][^\'"]+[\'"]'
        ]
        
        for pattern in credential_patterns:
            matches = re.finditer(pattern, content, re.IGNORECASE)
            for match in matches:
                if not re.search(r'\$\{\{.*\}\}', match.group()):
                    line_num = content[:match.start()].count('\n') + 1
                    issues.append(f"Potential hardcoded credential at line {line_num}: {match.group()}")
        
    except Exception as e:
        issues.append(f"Error validating workflow structure: {str(e)}")
    
    return issues

def validate_workflow_performance(filepath):
    """Check for performance optimization opportunities."""
    suggestions = []
    
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Check for caching
        if 'actions/cache@' not in content and ('npm' in content or 'pip' in content):
            suggestions.append("Consider adding caching for dependencies (actions/cache)")
        
        # Check for timeout settings
        if 'timeout-minutes' not in content:
            suggestions.append("Consider adding timeout-minutes to prevent runaway jobs")
        
        # Check for parallel jobs
        workflow = yaml.safe_load(content)
        if 'jobs' in workflow and len(workflow['jobs']) > 1:
            has_needs = False
            for job_config in workflow['jobs'].values():
                if isinstance(job_config, dict) and 'needs' in job_config:
                    has_needs = True
                    break
            
            if not has_needs:
                suggestions.append("Jobs can run in parallel - consider if any should have 'needs' dependencies")
        
    except Exception as e:
        suggestions.append(f"Error checking performance: {str(e)}")
    
    return suggestions

def main():
    """Main validation function."""
    workflow_dir = Path('.github/workflows')
    
    if not workflow_dir.exists():
        print("ERROR: .github/workflows directory not found")
        return 1
    
    print("GitHub Actions Workflow Validation")
    print("=" * 40)
    
    total_files = 0
    valid_files = 0
    total_issues = 0
    total_suggestions = 0
    
    for filepath in workflow_dir.glob('*.yml'):
        total_files += 1
        print(f"\nValidating {filepath.name}...")
        
        # Validate YAML syntax
        is_valid, yaml_error = validate_yaml_syntax(filepath)
        
        if not is_valid:
            print(f"  ERROR: {yaml_error}")
            total_issues += 1
            continue
        
        print(f"  OK: Valid YAML syntax")
        valid_files += 1
        
        # Validate workflow structure
        structure_issues = validate_workflow_structure(filepath)
        if structure_issues:
            print(f"  ISSUES ({len(structure_issues)}):")
            for issue in structure_issues:
                print(f"    - {issue}")
            total_issues += len(structure_issues)
        else:
            print(f"  OK: Valid workflow structure")
        
        # Check performance optimizations
        performance_suggestions = validate_workflow_performance(filepath)
        if performance_suggestions:
            print(f"  SUGGESTIONS ({len(performance_suggestions)}):")
            for suggestion in performance_suggestions:
                print(f"    - {suggestion}")
            total_suggestions += len(performance_suggestions)
    
    # Summary
    print(f"\n" + "=" * 40)
    print(f"VALIDATION SUMMARY")
    print(f"Total files: {total_files}")
    print(f"Valid files: {valid_files}")
    print(f"Total issues: {total_issues}")
    print(f"Total suggestions: {total_suggestions}")
    
    if total_issues > 0:
        print(f"\nSome issues found - please review and fix before deployment")
        return 1
    else:
        print(f"\nAll workflows passed validation!")
        return 0

if __name__ == "__main__":
    sys.exit(main())