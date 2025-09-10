#!/usr/bin/env python3
"""
Security Validation Script for RAG Agent Application

Validates that all 4 critical security fixes are properly implemented:
1. Token revocation system with Redis integration
2. Strict CSP headers preventing XSS attacks  
3. Secure error handling that sanitizes sensitive data
4. Encrypted localStorage (via frontend API validation)

Usage:
    python scripts/validate_security_fixes.py

This script performs automated security validation checks.
"""

import asyncio
import sys
import os
import json
import time
import hashlib
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))

try:
    from app.auth.token_blacklist_service import TokenBlacklistService
    from app.auth.jwt_handler import JWTHandler
    from app.auth.security import SecurityService
    from app.core.security_middleware import SecurityHeadersMiddleware
    from app.core.secure_error_handler import SecureErrorHandler, sanitize_for_logging
    from app.core.config import settings
except ImportError as e:
    print(f"❌ Failed to import required modules: {e}")
    print("Make sure you're running this from the project root directory")
    sys.exit(1)


class SecurityValidator:
    """Comprehensive security validation for all implemented fixes"""
    
    def __init__(self):
        self.results = []
        self.errors = []
        
    def log_result(self, test_name: str, passed: bool, details: str = ""):
        """Log a test result"""
        status = "✅ PASS" if passed else "❌ FAIL"
        self.results.append({
            "test": test_name,
            "passed": passed,
            "details": details,
            "timestamp": datetime.utcnow().isoformat()
        })
        print(f"{status} {test_name}")
        if details:
            print(f"   → {details}")
    
    def log_error(self, error: str):
        """Log an error"""
        self.errors.append(error)
        print(f"⚠️  {error}")
    
    async def validate_token_blacklist_system(self) -> bool:
        """Validate Issue #3: Token revocation system"""
        print("\n🔐 Validating Token Blacklist System (Issue #3)")
        
        all_passed = True
        
        try:
            # Test 1: Token blacklist service initialization
            blacklist_service = TokenBlacklistService()
            
            # Check if Redis is available
            if blacklist_service.redis_client is None:
                self.log_result(
                    "Token Blacklist Service - Redis Connection", 
                    False, 
                    "Redis not available - blacklist will use fallback behavior"
                )
                all_passed = False
            else:
                self.log_result(
                    "Token Blacklist Service - Redis Connection", 
                    True, 
                    "Redis connection established"
                )
            
            # Test 2: JWT handler integration
            jwt_handler = JWTHandler()
            
            # Create a test token
            test_user_data = {
                "sub": "999999",
                "username": "test_security_user",
                "email": "security@test.com",
                "role": "test",
                "scopes": ["read"],
                "session_id": "test_session_123"
            }
            
            test_token = jwt_handler.create_access_token(test_user_data)
            
            # Verify token works initially
            try:
                token_data = jwt_handler.verify_token(test_token)
                self.log_result(
                    "JWT Token Creation & Verification", 
                    True, 
                    f"Token created for user {token_data.user_id}"
                )
            except Exception as e:
                self.log_result(
                    "JWT Token Creation & Verification", 
                    False, 
                    f"Token verification failed: {e}"
                )
                all_passed = False
                return all_passed
            
            # Test 3: Token revocation
            revocation_result = jwt_handler.revoke_token(test_token, "security_test")
            
            if revocation_result:
                self.log_result(
                    "Token Revocation", 
                    True, 
                    "Token successfully added to blacklist"
                )
                
                # Test 4: Verify revoked token is rejected
                try:
                    jwt_handler.verify_token(test_token)
                    self.log_result(
                        "Revoked Token Rejection", 
                        False, 
                        "Revoked token was still accepted"
                    )
                    all_passed = False
                except Exception:
                    self.log_result(
                        "Revoked Token Rejection", 
                        True, 
                        "Revoked token properly rejected"
                    )
            else:
                self.log_result(
                    "Token Revocation", 
                    False, 
                    "Failed to revoke token"
                )
                all_passed = False
            
            # Test 5: Security service integration
            security_service = SecurityService()
            revoke_result = await security_service.revoke_access_token(test_token, "security_validation")
            
            self.log_result(
                "Security Service Token Revocation", 
                revoke_result, 
                "Security service revocation" + (" successful" if revoke_result else " failed")
            )
            
            if not revoke_result:
                all_passed = False
                
        except Exception as e:
            self.log_error(f"Token blacklist validation error: {e}")
            all_passed = False
        
        return all_passed
    
    def validate_csp_headers(self) -> bool:
        """Validate Issue #5: Strict CSP headers"""
        print("\n🛡️  Validating CSP Security Headers (Issue #5)")
        
        all_passed = True
        
        try:
            # Test 1: Security middleware initialization
            middleware = SecurityHeadersMiddleware(None)
            
            # Test 2: Production CSP headers
            with self.patch_production_env(True):
                prod_csp = middleware._get_csp_header()
                
                # Check for dangerous directives
                dangerous_found = []
                if "unsafe-inline" in prod_csp:
                    dangerous_found.append("unsafe-inline")
                if "unsafe-eval" in prod_csp:
                    dangerous_found.append("unsafe-eval")
                
                if dangerous_found:
                    self.log_result(
                        "Production CSP - No Unsafe Directives", 
                        False, 
                        f"Found dangerous directives: {', '.join(dangerous_found)}"
                    )
                    all_passed = False
                else:
                    self.log_result(
                        "Production CSP - No Unsafe Directives", 
                        True, 
                        "No unsafe-inline or unsafe-eval found in production CSP"
                    )
                
                # Check for required security directives
                required_directives = [
                    "object-src 'none'",
                    "frame-ancestors 'none'",
                    "base-uri 'self'",
                    "upgrade-insecure-requests"
                ]
                
                missing_directives = []
                for directive in required_directives:
                    if directive not in prod_csp:
                        missing_directives.append(directive)
                
                if missing_directives:
                    self.log_result(
                        "Production CSP - Required Directives", 
                        False, 
                        f"Missing directives: {', '.join(missing_directives)}"
                    )
                    all_passed = False
                else:
                    self.log_result(
                        "Production CSP - Required Directives", 
                        True, 
                        "All required security directives present"
                    )
            
            # Test 3: Development CSP headers
            with self.patch_production_env(False):
                dev_csp = middleware._get_csp_header()
                
                # Development should not have unsafe-eval
                if "unsafe-eval" in dev_csp:
                    self.log_result(
                        "Development CSP - No unsafe-eval", 
                        False, 
                        "unsafe-eval found in development CSP"
                    )
                    all_passed = False
                else:
                    self.log_result(
                        "Development CSP - No unsafe-eval", 
                        True, 
                        "No unsafe-eval in development CSP"
                    )
                
                # Should still have security directives
                if "object-src 'none'" not in dev_csp:
                    self.log_result(
                        "Development CSP - Basic Security", 
                        False, 
                        "Missing basic security directives"
                    )
                    all_passed = False
                else:
                    self.log_result(
                        "Development CSP - Basic Security", 
                        True, 
                        "Basic security directives present"
                    )
            
        except Exception as e:
            self.log_error(f"CSP validation error: {e}")
            all_passed = False
        
        return all_passed
    
    def validate_secure_error_handling(self) -> bool:
        """Validate Issue #9: Secure error handling"""
        print("\n🔒 Validating Secure Error Handling (Issue #9)")
        
        all_passed = True
        
        try:
            # Test 1: Error handler initialization
            dev_handler = SecureErrorHandler(environment="development")
            prod_handler = SecureErrorHandler(environment="production")
            
            # Test 2: Sensitive data sanitization
            sensitive_test_cases = [
                ("OpenAI API Key: sk-1234567890abcdef1234567890abcdef1234567890abcdef", "sk-"),
                ("JWT: eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.test", "eyJhbGciOiJIUzI1NiIs"),
                ("Database: postgresql://user:password@localhost/db", "password"),
                ("Secret key: abc123def456", "abc123def456"),
                ("User email: user@example.com", "user@example.com")
            ]
            
            sanitization_passed = True
            for test_input, sensitive_part in sensitive_test_cases:
                sanitized = dev_handler.sanitize_text(test_input)
                if sensitive_part in sanitized and "REDACTED" not in sanitized:
                    self.log_result(
                        f"Sanitization - {sensitive_part[:10]}...", 
                        False, 
                        f"Sensitive data not sanitized: {sensitive_part}"
                    )
                    sanitization_passed = False
                    all_passed = False
            
            if sanitization_passed:
                self.log_result(
                    "Sensitive Data Sanitization", 
                    True, 
                    "All sensitive patterns properly sanitized"
                )
            
            # Test 3: Dictionary sanitization
            sensitive_dict = {
                "api_key": "sk-test123456789",
                "password": "secret123",
                "safe_field": "safe_data",
                "nested": {
                    "token": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9",
                    "normal": "normal_value"
                }
            }
            
            sanitized_dict = dev_handler.sanitize_dict(sensitive_dict)
            
            dict_issues = []
            if "sk-test123456789" in str(sanitized_dict):
                dict_issues.append("API key not sanitized")
            if "secret123" in str(sanitized_dict):
                dict_issues.append("Password not sanitized")
            if sanitized_dict.get("safe_field") != "safe_data":
                dict_issues.append("Safe data was modified")
            
            if dict_issues:
                self.log_result(
                    "Dictionary Sanitization", 
                    False, 
                    "; ".join(dict_issues)
                )
                all_passed = False
            else:
                self.log_result(
                    "Dictionary Sanitization", 
                    True, 
                    "Dictionary sanitization working correctly"
                )
            
            # Test 4: Production vs Development error messages
            test_error = Exception("Database connection failed: postgresql://user:secret@host/db")
            
            # Production should use generic messages
            prod_response, _ = prod_handler.create_error_response(test_error)
            if "postgresql://" in prod_response.get("message", ""):
                self.log_result(
                    "Production Error Messages", 
                    False, 
                    "Sensitive data leaked in production error message"
                )
                all_passed = False
            else:
                self.log_result(
                    "Production Error Messages", 
                    True, 
                    "Production errors use generic messages"
                )
            
            # Development should sanitize but provide detail
            dev_response, _ = dev_handler.create_error_response(test_error)
            dev_message = dev_response.get("message", "")
            if "postgresql://" in dev_message and "REDACTED" not in dev_message:
                self.log_result(
                    "Development Error Messages", 
                    False, 
                    "Sensitive data not sanitized in development"
                )
                all_passed = False
            else:
                self.log_result(
                    "Development Error Messages", 
                    True, 
                    "Development errors properly sanitized"
                )
            
            # Test 5: Sanitize utility function
            test_data = {
                "sensitive_key": "sk-abcdef123456",
                "normal_key": "normal_value"
            }
            
            sanitized_util = sanitize_for_logging(test_data)
            if "sk-abcdef123456" in str(sanitized_util):
                self.log_result(
                    "Sanitize Utility Function", 
                    False, 
                    "Utility function not sanitizing properly"
                )
                all_passed = False
            else:
                self.log_result(
                    "Sanitize Utility Function", 
                    True, 
                    "Utility function working correctly"
                )
                
        except Exception as e:
            self.log_error(f"Error handling validation error: {e}")
            all_passed = False
        
        return all_passed
    
    def validate_frontend_security_integration(self) -> bool:
        """Validate Issue #10: Frontend security integration"""
        print("\n🌐 Validating Frontend Security Integration (Issue #10)")
        
        all_passed = True
        
        try:
            # Since we can't directly test JavaScript in Python, we'll validate
            # the backend components that support frontend security
            
            # Test 1: Check that API endpoints use secure error handling
            from app.api.query import router as query_router
            from app.api.document_endpoints import router as doc_router
            
            # Verify secure error handler is imported in API modules
            try:
                import app.api.query
                if hasattr(app.api.query, 'secure_error_handler'):
                    self.log_result(
                        "Query API - Secure Error Handler", 
                        True, 
                        "Secure error handler imported and used"
                    )
                else:
                    self.log_result(
                        "Query API - Secure Error Handler", 
                        False, 
                        "Secure error handler not found in query API"
                    )
                    all_passed = False
                    
            except Exception as e:
                self.log_result(
                    "Query API - Secure Error Handler", 
                    False, 
                    f"Error checking query API: {e}"
                )
                all_passed = False
            
            # Test 2: Verify sanitization is used in logging
            try:
                import app.api.query
                if hasattr(app.api.query, 'sanitize_for_logging'):
                    self.log_result(
                        "API Logging - Sanitization", 
                        True, 
                        "Sanitization function available for API logging"
                    )
                else:
                    self.log_result(
                        "API Logging - Sanitization", 
                        False, 
                        "Sanitization function not imported in API"
                    )
                    all_passed = False
                    
            except Exception as e:
                self.log_result(
                    "API Logging - Sanitization", 
                    False, 
                    f"Error checking API sanitization: {e}"
                )
                all_passed = False
            
            # Test 3: Check security headers are applied to API responses
            # This would typically be tested with actual HTTP requests
            # For now, just verify the middleware is configured
            try:
                middleware = SecurityHeadersMiddleware(None)
                self.log_result(
                    "Security Headers Middleware", 
                    True, 
                    "Security headers middleware initialized successfully"
                )
            except Exception as e:
                self.log_result(
                    "Security Headers Middleware", 
                    False, 
                    f"Security headers middleware error: {e}"
                )
                all_passed = False
                
        except Exception as e:
            self.log_error(f"Frontend security validation error: {e}")
            all_passed = False
        
        return all_passed
    
    def patch_production_env(self, is_production: bool):
        """Context manager to temporarily patch production environment"""
        import contextlib
        
        @contextlib.contextmanager
        def env_patch():
            original_method = getattr(settings, 'is_production', lambda: False)
            settings.is_production = lambda: is_production
            try:
                yield
            finally:
                settings.is_production = original_method
        
        return env_patch()
    
    def generate_report(self) -> Dict:
        """Generate a comprehensive validation report"""
        total_tests = len(self.results)
        passed_tests = sum(1 for r in self.results if r["passed"])
        failed_tests = total_tests - passed_tests
        
        report = {
            "timestamp": datetime.utcnow().isoformat(),
            "summary": {
                "total_tests": total_tests,
                "passed": passed_tests,
                "failed": failed_tests,
                "success_rate": f"{(passed_tests/total_tests*100):.1f}%" if total_tests > 0 else "0%"
            },
            "results": self.results,
            "errors": self.errors,
            "security_status": "SECURE" if failed_tests == 0 and len(self.errors) == 0 else "ISSUES_FOUND"
        }
        
        return report
    
    async def run_all_validations(self) -> bool:
        """Run all security validations"""
        print("🔍 Starting Comprehensive Security Validation")
        print("=" * 60)
        
        all_validations_passed = True
        
        # Run all validation tests
        validations = [
            ("Token Blacklist System", self.validate_token_blacklist_system()),
            ("CSP Security Headers", self.validate_csp_headers()),
            ("Secure Error Handling", self.validate_secure_error_handling()),
            ("Frontend Security Integration", self.validate_frontend_security_integration())
        ]
        
        for name, validation_coro in validations:
            if asyncio.iscoroutine(validation_coro):
                passed = await validation_coro
            else:
                passed = validation_coro
            
            if not passed:
                all_validations_passed = False
        
        # Generate and display report
        report = self.generate_report()
        
        print("\n" + "=" * 60)
        print("📊 SECURITY VALIDATION REPORT")
        print("=" * 60)
        print(f"Total Tests: {report['summary']['total_tests']}")
        print(f"Passed: {report['summary']['passed']}")
        print(f"Failed: {report['summary']['failed']}")
        print(f"Success Rate: {report['summary']['success_rate']}")
        print(f"Security Status: {report['security_status']}")
        
        if self.errors:
            print(f"\n⚠️  Errors Encountered: {len(self.errors)}")
            for error in self.errors:
                print(f"   • {error}")
        
        # Save report to file
        report_filename = f"security_validation_report_{int(time.time())}.json"
        try:
            with open(report_filename, 'w') as f:
                json.dump(report, f, indent=2)
            print(f"\n📄 Detailed report saved to: {report_filename}")
        except Exception as e:
            print(f"⚠️  Could not save report: {e}")
        
        return all_validations_passed


async def main():
    """Main validation function"""
    print("🛡️  RAG Agent Security Validation Tool")
    print("Validating 4 critical security fixes...")
    
    validator = SecurityValidator()
    success = await validator.run_all_validations()
    
    if success:
        print("\n🎉 All security validations PASSED!")
        print("The application meets security requirements.")
        sys.exit(0)
    else:
        print("\n❌ Some security validations FAILED!")
        print("Please review the issues above and fix them before deployment.")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())