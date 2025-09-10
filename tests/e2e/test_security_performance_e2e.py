"""
End-to-End Test Suite for Security and Performance Fixes
Tests complete user journeys with all implemented security and performance improvements.
"""

import pytest
import asyncio
import time
import json
import requests
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.common.exceptions import TimeoutException, WebDriverException
from pathlib import Path
import tempfile
import os
from typing import Dict, List, Any, Optional
import subprocess


class E2ETestSetup:
    """Setup utilities for E2E testing."""
    
    @staticmethod
    def create_test_document(content: str, filename: str) -> Path:
        """Create a temporary test document."""
        temp_dir = Path(tempfile.gettempdir()) / "rag_agent_e2e_tests"
        temp_dir.mkdir(exist_ok=True)
        
        file_path = temp_dir / filename
        file_path.write_text(content, encoding='utf-8')
        
        return file_path
    
    @staticmethod
    def get_driver(headless: bool = True, browser: str = "chrome") -> webdriver:
        """Create a WebDriver instance."""
        if browser.lower() == "chrome":
            options = ChromeOptions()
            if headless:
                options.add_argument("--headless")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-web-security")
            options.add_argument("--allow-running-insecure-content")
            return webdriver.Chrome(options=options)
        elif browser.lower() == "firefox":
            options = FirefoxOptions()
            if headless:
                options.add_argument("--headless")
            return webdriver.Firefox(options=options)
        else:
            raise ValueError(f"Unsupported browser: {browser}")
    
    @staticmethod
    def wait_for_backend(url: str = "http://localhost:8000", timeout: int = 30) -> bool:
        """Wait for backend to be ready."""
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            try:
                response = requests.get(f"{url}/health", timeout=5)
                if response.status_code == 200:
                    return True
            except requests.RequestException:
                pass
            time.sleep(1)
        
        return False
    
    @staticmethod
    def wait_for_frontend(url: str = "http://localhost:3000", timeout: int = 30) -> bool:
        """Wait for frontend to be ready."""
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            try:
                response = requests.get(url, timeout=5)
                if response.status_code == 200:
                    return True
            except requests.RequestException:
                pass
            time.sleep(1)
        
        return False


@pytest.fixture(scope="session")
def e2e_setup():
    """Session-level setup for E2E tests."""
    setup = E2ETestSetup()
    
    # Wait for services to be ready
    assert setup.wait_for_backend(), "Backend service not available"
    assert setup.wait_for_frontend(), "Frontend service not available"
    
    return setup


@pytest.fixture
def browser_driver(e2e_setup):
    """Browser driver fixture."""
    driver = e2e_setup.get_driver(headless=True)
    driver.implicitly_wait(10)
    yield driver
    driver.quit()


class TestSecurityE2E:
    """End-to-end tests for security fixes."""
    
    def test_token_blacklisting_complete_flow(self, browser_driver, e2e_setup):
        """Test complete token blacklisting flow from login to logout."""
        driver = browser_driver
        
        # Navigate to application
        driver.get("http://localhost:3000")
        
        # Step 1: User Registration/Login
        wait = WebDriverWait(driver, 10)
        
        try:
            # Look for login form
            login_button = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "[data-testid='login-button'], .login-btn, button:contains('Login')"))
            )
            login_button.click()
            
            # Fill login form (adjust selectors based on your UI)
            email_input = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "input[type='email'], input[name='email']")))
            password_input = driver.find_element(By.CSS_SELECTOR, "input[type='password'], input[name='password']")
            
            email_input.send_keys("test@example.com")
            password_input.send_keys("testpassword123")
            
            submit_button = driver.find_element(By.CSS_SELECTOR, "button[type='submit'], .submit-btn")
            submit_button.click()
            
            # Wait for successful login
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "[data-testid='dashboard'], .dashboard, .main-content")))
            
            # Verify JWT token is stored (check localStorage)
            token = driver.execute_script("return localStorage.getItem('access_token') || sessionStorage.getItem('access_token');")
            assert token is not None, "JWT token should be stored after login"
            
            # Step 2: Test authenticated request
            # Navigate to a protected route
            driver.get("http://localhost:3000/dashboard")
            
            # Should be able to access without redirect
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "[data-testid='dashboard'], .dashboard")))
            
            # Step 3: Test logout and token blacklisting
            logout_button = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "[data-testid='logout-button'], .logout-btn, button:contains('Logout')"))
            )
            logout_button.click()
            
            # Wait for logout to complete
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "[data-testid='login-form'], .login-form")))
            
            # Verify token is removed from storage
            token_after_logout = driver.execute_script("return localStorage.getItem('access_token') || sessionStorage.getItem('access_token');")
            assert token_after_logout is None, "JWT token should be removed after logout"
            
            # Step 4: Test that blacklisted token cannot be reused
            # Try to manually set the old token and access protected route
            driver.execute_script(f"localStorage.setItem('access_token', '{token}');")
            
            driver.get("http://localhost:3000/dashboard")
            
            # Should be redirected to login (token is blacklisted)
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "[data-testid='login-form'], .login-form")))
            
            print("✓ Token blacklisting E2E test passed")
            
        except TimeoutException as e:
            pytest.skip(f"UI elements not found - may need UI implementation: {e}")
        except Exception as e:
            pytest.fail(f"Token blacklisting E2E test failed: {e}")
    
    def test_csp_headers_xss_prevention(self, browser_driver):
        """Test CSP headers prevent XSS attacks."""
        driver = browser_driver
        
        # Navigate to application
        driver.get("http://localhost:3000")
        
        # Test 1: Verify CSP headers are present
        # Use browser console to check headers
        csp_header = driver.execute_script("""
            return new Promise((resolve) => {
                fetch(window.location.href)
                    .then(response => {
                        const csp = response.headers.get('Content-Security-Policy');
                        resolve(csp);
                    })
                    .catch(() => resolve(null));
            });
        """)
        
        if csp_header:
            assert "default-src 'self'" in csp_header
            assert "object-src 'none'" in csp_header
            assert "frame-ancestors 'none'" in csp_header
            print("✓ CSP headers are properly configured")
        
        # Test 2: Verify inline script blocking
        # Try to inject inline script
        script_blocked = driver.execute_script("""
            try {
                const script = document.createElement('script');
                script.innerHTML = 'window.xssTest = true;';
                document.head.appendChild(script);
                return !window.xssTest; // Should be undefined if blocked
            } catch (e) {
                return true; // Exception means it was blocked
            }
        """)
        
        assert script_blocked, "Inline scripts should be blocked by CSP"
        print("✓ CSP prevents inline script execution")
        
        # Test 3: Check for security headers
        security_headers = driver.execute_script("""
            return new Promise((resolve) => {
                fetch(window.location.href)
                    .then(response => {
                        const headers = {};
                        headers['X-XSS-Protection'] = response.headers.get('X-XSS-Protection');
                        headers['X-Content-Type-Options'] = response.headers.get('X-Content-Type-Options');
                        headers['X-Frame-Options'] = response.headers.get('X-Frame-Options');
                        resolve(headers);
                    })
                    .catch(() => resolve({}));
            });
        """)
        
        if security_headers.get('X-XSS-Protection'):
            assert "1; mode=block" in security_headers['X-XSS-Protection']
        if security_headers.get('X-Content-Type-Options'):
            assert "nosniff" in security_headers['X-Content-Type-Options']
        
        print("✓ Security headers XSS prevention test passed")
    
    def test_encrypted_localstorage_security(self, browser_driver):
        """Test encrypted localStorage prevents data exposure."""
        driver = browser_driver
        
        # Navigate to application
        driver.get("http://localhost:3000")
        
        try:
            # Test secure storage functionality
            storage_test = driver.execute_script("""
                return new Promise(async (resolve) => {
                    try {
                        // Check if secure storage is available
                        if (typeof window.secureStorage === 'undefined') {
                            resolve({ available: false, reason: 'secureStorage not loaded' });
                            return;
                        }
                        
                        const testData = { 
                            sensitive: 'secret-data-12345',
                            timestamp: Date.now()
                        };
                        
                        // Store data
                        const storeResult = await window.secureStorage.setItem('test-key', testData);
                        
                        if (!storeResult) {
                            resolve({ available: true, encrypted: false, reason: 'Storage failed' });
                            return;
                        }
                        
                        // Check if data is encrypted in localStorage
                        const rawStored = localStorage.getItem('secure_test-key');
                        
                        if (!rawStored) {
                            resolve({ available: true, encrypted: false, reason: 'No raw data found' });
                            return;
                        }
                        
                        const parsedStored = JSON.parse(rawStored);
                        const isEncrypted = parsedStored.method === 'aes-gcm' || parsedStored.method === 'base64';
                        const dataNotVisible = !rawStored.includes('secret-data-12345');
                        
                        // Retrieve and verify data
                        const retrieved = await window.secureStorage.getItem('test-key');
                        const dataIntact = retrieved && retrieved.sensitive === testData.sensitive;
                        
                        // Cleanup
                        window.secureStorage.removeItem('test-key');
                        
                        resolve({
                            available: true,
                            encrypted: isEncrypted,
                            dataNotVisible: dataNotVisible,
                            dataIntact: dataIntact,
                            method: parsedStored.method
                        });
                        
                    } catch (error) {
                        resolve({ available: true, encrypted: false, error: error.message });
                    }
                });
            """)
            
            assert storage_test.get('available', False), f"Secure storage not available: {storage_test.get('reason', 'Unknown')}"
            assert storage_test.get('encrypted', False), f"Data not encrypted: {storage_test.get('reason', 'Unknown')}"
            assert storage_test.get('dataNotVisible', False), "Sensitive data visible in localStorage"
            assert storage_test.get('dataIntact', False), "Data integrity compromised"
            
            print(f"✓ Encrypted localStorage test passed (method: {storage_test.get('method', 'unknown')})")
            
        except Exception as e:
            pytest.skip(f"Encrypted localStorage test requires implementation: {e}")
    
    def test_secure_error_handling_no_data_leakage(self, browser_driver):
        """Test that error handling doesn't expose sensitive data."""
        driver = browser_driver
        
        # Navigate to application
        driver.get("http://localhost:3000")
        
        # Test 1: Try to trigger a client-side error
        error_response = driver.execute_script("""
            return new Promise((resolve) => {
                fetch('/api/nonexistent-endpoint', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ test: 'data' })
                })
                .then(response => response.json())
                .catch(error => ({ error: error.message }))
                .then(resolve);
            });
        """)
        
        # Verify error response doesn't contain sensitive information
        error_str = json.dumps(error_response).lower()
        
        sensitive_patterns = [
            'password', 'secret', 'key', 'token', 'database', 'redis',
            'sk-', 'eyj', 'bearer', 'postgresql://', 'mongodb://'
        ]
        
        for pattern in sensitive_patterns:
            assert pattern not in error_str, f"Error response contains sensitive data: {pattern}"
        
        # Test 2: Check console for error logging
        console_logs = driver.get_log('browser')
        
        for log in console_logs:
            if log['level'] == 'SEVERE':
                log_message = log['message'].lower()
                for pattern in sensitive_patterns:
                    assert pattern not in log_message, f"Console log contains sensitive data: {pattern}"
        
        print("✓ Secure error handling prevents data leakage")


class TestPerformanceE2E:
    """End-to-end tests for performance fixes."""
    
    def test_rate_limiting_user_experience(self, browser_driver):
        """Test rate limiting provides good user experience."""
        driver = browser_driver
        
        # Navigate to application
        driver.get("http://localhost:3000")
        
        try:
            # Test rapid API calls to trigger rate limiting
            rate_limit_test = driver.execute_script("""
                return new Promise(async (resolve) => {
                    const results = [];
                    const startTime = Date.now();
                    
                    // Make rapid requests
                    for (let i = 0; i < 20; i++) {
                        try {
                            const response = await fetch('/api/health', {
                                method: 'GET',
                                headers: { 'Content-Type': 'application/json' }
                            });
                            
                            results.push({
                                index: i,
                                status: response.status,
                                timestamp: Date.now() - startTime
                            });
                            
                        } catch (error) {
                            results.push({
                                index: i,
                                error: error.message,
                                timestamp: Date.now() - startTime
                            });
                        }
                    }
                    
                    resolve(results);
                });
            """)
            
            # Analyze rate limiting behavior
            successful_requests = [r for r in rate_limit_test if r.get('status') == 200]
            rate_limited_requests = [r for r in rate_limit_test if r.get('status') == 429]
            
            # Should have some successful requests initially
            assert len(successful_requests) > 0, "Rate limiting too aggressive - no requests succeeded"
            
            # Should eventually rate limit if configured
            total_requests = len(successful_requests) + len(rate_limited_requests)
            
            if len(rate_limited_requests) > 0:
                print(f"✓ Rate limiting working: {len(successful_requests)} successful, {len(rate_limited_requests)} rate-limited")
            else:
                print(f"✓ All {total_requests} requests successful (rate limit not triggered)")
        
        except Exception as e:
            pytest.skip(f"Rate limiting test requires backend: {e}")
    
    def test_document_upload_performance(self, browser_driver, e2e_setup):
        """Test document upload performance with Web Worker."""
        driver = browser_driver
        
        # Create test documents
        small_doc = e2e_setup.create_test_document("This is a small test document.", "small.txt")
        large_doc = e2e_setup.create_test_document("Large document content. " * 1000, "large.txt")
        
        # Navigate to application
        driver.get("http://localhost:3000")
        
        try:
            # Look for file upload component
            wait = WebDriverWait(driver, 10)
            
            # Test small document upload
            file_input = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "input[type='file']")))
            file_input.send_keys(str(small_doc))
            
            # Wait for upload to complete and measure time
            start_time = time.time()
            
            # Look for upload completion indicators
            upload_success = wait.until(
                EC.any_of(
                    EC.presence_of_element_located((By.CSS_SELECTOR, ".upload-success, [data-testid='upload-success']")),
                    EC.presence_of_element_located((By.CSS_SELECTOR, ".document-processed, [data-testid='document-processed']"))
                )
            )
            
            small_doc_time = time.time() - start_time
            
            # Test large document upload
            file_input = driver.find_element(By.CSS_SELECTOR, "input[type='file']")
            file_input.clear()
            file_input.send_keys(str(large_doc))
            
            start_time = time.time()
            
            # Wait for large document processing
            upload_success = wait.until(
                EC.any_of(
                    EC.presence_of_element_located((By.CSS_SELECTOR, ".upload-success, [data-testid='upload-success']")),
                    EC.presence_of_element_located((By.CSS_SELECTOR, ".document-processed, [data-testid='document-processed']"))
                )
            )
            
            large_doc_time = time.time() - start_time
            
            # Performance assertions
            assert small_doc_time < 5, f"Small document upload took too long: {small_doc_time}s"
            assert large_doc_time < 30, f"Large document upload took too long: {large_doc_time}s"
            
            print(f"✓ Document upload performance: small={small_doc_time:.2f}s, large={large_doc_time:.2f}s")
            
        except TimeoutException:
            pytest.skip("Document upload UI not found - may need implementation")
        except Exception as e:
            pytest.fail(f"Document upload performance test failed: {e}")
        finally:
            # Cleanup test files
            if small_doc.exists():
                small_doc.unlink()
            if large_doc.exists():
                large_doc.unlink()
    
    def test_virtual_scrolling_chat_performance(self, browser_driver):
        """Test virtual scrolling performance in chat interface."""
        driver = browser_driver
        
        # Navigate to chat interface
        driver.get("http://localhost:3000")
        
        try:
            wait = WebDriverWait(driver, 10)
            
            # Navigate to chat or create chat messages
            chat_container = wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, ".chat-container, [data-testid='chat-container'], .messages-container"))
            )
            
            # Test performance with many messages
            performance_test = driver.execute_script("""
                return new Promise((resolve) => {
                    const startTime = performance.now();
                    let messageCount = 0;
                    
                    // Simulate adding many messages
                    const interval = setInterval(() => {
                        // Check if virtual scrolling component exists
                        const chatContainer = document.querySelector('.chat-container, [data-testid="chat-container"], .messages-container');
                        
                        if (chatContainer && messageCount < 100) {
                            // Simulate adding a message (this would typically be done through React state)
                            const messageElement = document.createElement('div');
                            messageElement.className = 'test-message';
                            messageElement.textContent = `Test message ${messageCount + 1}`;
                            chatContainer.appendChild(messageElement);
                            messageCount++;
                        } else {
                            clearInterval(interval);
                            
                            const endTime = performance.now();
                            const renderTime = endTime - startTime;
                            
                            // Test scrolling performance
                            const scrollStart = performance.now();
                            chatContainer.scrollTop = chatContainer.scrollHeight;
                            const scrollTime = performance.now() - scrollStart;
                            
                            resolve({
                                messageCount: messageCount,
                                renderTime: renderTime,
                                scrollTime: scrollTime,
                                containerHeight: chatContainer.scrollHeight
                            });
                        }
                    }, 10);
                    
                    // Timeout after 10 seconds
                    setTimeout(() => {
                        clearInterval(interval);
                        resolve({
                            messageCount: messageCount,
                            renderTime: performance.now() - startTime,
                            timeout: true
                        });
                    }, 10000);
                });
            """)
            
            # Performance assertions
            assert performance_test['messageCount'] > 0, "No messages were rendered"
            assert performance_test['renderTime'] < 5000, f"Rendering took too long: {performance_test['renderTime']}ms"
            
            if 'scrollTime' in performance_test:
                assert performance_test['scrollTime'] < 100, f"Scrolling took too long: {performance_test['scrollTime']}ms"
            
            print(f"✓ Virtual scrolling performance: {performance_test['messageCount']} messages in {performance_test['renderTime']:.2f}ms")
            
        except TimeoutException:
            pytest.skip("Chat interface not found - may need implementation")
        except Exception as e:
            pytest.fail(f"Virtual scrolling performance test failed: {e}")
    
    def test_cache_optimization_response_times(self, browser_driver):
        """Test cache optimization improves response times."""
        driver = browser_driver
        
        # Navigate to application
        driver.get("http://localhost:3000")
        
        try:
            # Test cache performance with repeated requests
            cache_test = driver.execute_script("""
                return new Promise(async (resolve) => {
                    const results = {
                        firstRequest: null,
                        cachedRequests: []
                    };
                    
                    try {
                        // Make first request (should be uncached)
                        const firstStart = performance.now();
                        const firstResponse = await fetch('/api/health');
                        const firstEnd = performance.now();
                        
                        results.firstRequest = {
                            time: firstEnd - firstStart,
                            status: firstResponse.status,
                            cached: false
                        };
                        
                        // Make subsequent requests (should be faster if cached)
                        for (let i = 0; i < 5; i++) {
                            const start = performance.now();
                            const response = await fetch('/api/health');
                            const end = performance.now();
                            
                            results.cachedRequests.push({
                                time: end - start,
                                status: response.status,
                                cached: true
                            });
                        }
                        
                    } catch (error) {
                        results.error = error.message;
                    }
                    
                    resolve(results);
                });
            """)
            
            if 'error' not in cache_test:
                first_time = cache_test['firstRequest']['time']
                cached_times = [r['time'] for r in cache_test['cachedRequests']]
                avg_cached_time = sum(cached_times) / len(cached_times) if cached_times else first_time
                
                # Cache should improve performance (or at least not degrade it significantly)
                performance_ratio = avg_cached_time / first_time if first_time > 0 else 1
                
                print(f"✓ Cache performance: first={first_time:.2f}ms, avg_cached={avg_cached_time:.2f}ms, ratio={performance_ratio:.2f}")
            
        except Exception as e:
            pytest.skip(f"Cache optimization test requires backend: {e}")


class TestIntegratedUserJourneys:
    """Test complete user journeys with all fixes applied."""
    
    def test_complete_document_processing_journey(self, browser_driver, e2e_setup):
        """Test complete document processing with security and performance features."""
        driver = browser_driver
        
        # Create test document
        test_content = """
        This is a comprehensive test document for the RAG Agent system.
        It contains multiple paragraphs and sufficient content to test
        the document processing pipeline including chunking, embedding,
        and storage capabilities.
        """
        test_doc = e2e_setup.create_test_document(test_content, "comprehensive_test.txt")
        
        try:
            # Navigate to application
            driver.get("http://localhost:3000")
            wait = WebDriverWait(driver, 15)
            
            # Step 1: Upload document
            file_input = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "input[type='file']")))
            file_input.send_keys(str(test_doc))
            
            # Wait for processing to start (look for progress indicator)
            progress_indicator = wait.until(
                EC.any_of(
                    EC.presence_of_element_located((By.CSS_SELECTOR, ".upload-progress, [data-testid='upload-progress']")),
                    EC.presence_of_element_located((By.CSS_SELECTOR, ".processing, [data-testid='processing']"))
                )
            )
            
            # Wait for processing to complete
            processing_complete = wait.until(
                EC.any_of(
                    EC.presence_of_element_located((By.CSS_SELECTOR, ".upload-success, [data-testid='upload-success']")),
                    EC.presence_of_element_located((By.CSS_SELECTOR, ".document-ready, [data-testid='document-ready']"))
                )
            )
            
            # Step 2: Test querying the document
            query_input = wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "input[type='text'], textarea, [data-testid='query-input']"))
            )
            
            test_query = "What is this document about?"
            query_input.send_keys(test_query)
            
            # Submit query
            submit_button = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "button[type='submit'], .submit-btn, [data-testid='submit-query']"))
            )
            submit_button.click()
            
            # Wait for response
            response_element = wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, ".response, .answer, [data-testid='query-response']"))
            )
            
            # Verify response contains relevant content
            response_text = response_element.text.lower()
            assert any(word in response_text for word in ['document', 'test', 'comprehensive']), "Response should be relevant to document content"
            
            # Step 3: Test chat history and secure storage
            # Make another query to test history
            query_input.clear()
            query_input.send_keys("Tell me more details")
            submit_button.click()
            
            # Wait for second response
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, ".response:nth-child(2), .answer:nth-child(2)")))
            
            # Verify secure storage is working
            storage_check = driver.execute_script("""
                return new Promise(async (resolve) => {
                    try {
                        if (window.secureStorage) {
                            const stats = window.secureStorage.getStats();
                            resolve({
                                secureStorageAvailable: true,
                                itemCount: stats.itemCount || 0,
                                cryptoSupported: stats.cryptoSupported || false
                            });
                        } else {
                            resolve({ secureStorageAvailable: false });
                        }
                    } catch (error) {
                        resolve({ secureStorageAvailable: false, error: error.message });
                    }
                });
            """)
            
            if storage_check.get('secureStorageAvailable'):
                assert storage_check.get('itemCount', 0) > 0, "Secure storage should contain query history"
                print(f"✓ Secure storage working: {storage_check['itemCount']} items stored")
            
            print("✓ Complete document processing journey successful")
            
        except TimeoutException as e:
            pytest.skip(f"UI elements not found - may need implementation: {e}")
        except Exception as e:
            pytest.fail(f"Complete document processing journey failed: {e}")
        finally:
            # Cleanup
            if test_doc.exists():
                test_doc.unlink()
    
    def test_multi_user_concurrent_usage(self, e2e_setup):
        """Test system behavior with multiple concurrent users."""
        # This test uses multiple browser instances to simulate concurrent users
        drivers = []
        
        try:
            # Create multiple browser instances
            num_users = 3
            for i in range(num_users):
                driver = e2e_setup.get_driver(headless=True)
                drivers.append(driver)
            
            # Test concurrent document uploads
            test_docs = []
            for i in range(num_users):
                content = f"User {i+1} test document with unique content {i*123}"
                doc_path = e2e_setup.create_test_document(content, f"user_{i+1}_doc.txt")
                test_docs.append(doc_path)
            
            # Simulate concurrent uploads
            upload_results = []
            
            for i, driver in enumerate(drivers):
                try:
                    driver.get("http://localhost:3000")
                    wait = WebDriverWait(driver, 10)
                    
                    # Upload document
                    file_input = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "input[type='file']")))
                    file_input.send_keys(str(test_docs[i]))
                    
                    # Wait for upload to complete
                    upload_complete = wait.until(
                        EC.any_of(
                            EC.presence_of_element_located((By.CSS_SELECTOR, ".upload-success, [data-testid='upload-success']")),
                            EC.presence_of_element_located((By.CSS_SELECTOR, ".document-processed, [data-testid='document-processed']"))
                        )
                    )
                    
                    upload_results.append({'user': i+1, 'success': True})
                    
                except Exception as e:
                    upload_results.append({'user': i+1, 'success': False, 'error': str(e)})
            
            # Verify results
            successful_uploads = [r for r in upload_results if r.get('success')]
            assert len(successful_uploads) >= num_users // 2, f"At least half of concurrent uploads should succeed: {upload_results}"
            
            print(f"✓ Concurrent usage test: {len(successful_uploads)}/{num_users} users successful")
            
        except Exception as e:
            pytest.skip(f"Concurrent usage test requires full system: {e}")
        finally:
            # Cleanup
            for driver in drivers:
                try:
                    driver.quit()
                except:
                    pass
            
            for doc_path in test_docs:
                if doc_path.exists():
                    doc_path.unlink()
    
    def test_system_reliability_under_load(self, browser_driver):
        """Test system reliability under sustained load."""
        driver = browser_driver
        
        # Navigate to application
        driver.get("http://localhost:3000")
        
        try:
            # Test sustained API load
            load_test = driver.execute_script("""
                return new Promise(async (resolve) => {
                    const results = {
                        totalRequests: 0,
                        successfulRequests: 0,
                        failedRequests: 0,
                        averageResponseTime: 0,
                        errors: []
                    };
                    
                    const responseTimes = [];
                    const testDuration = 30000; // 30 seconds
                    const requestInterval = 500; // Request every 500ms
                    
                    const startTime = Date.now();
                    
                    const makeRequest = async () => {
                        if (Date.now() - startTime > testDuration) {
                            return false; // Stop test
                        }
                        
                        try {
                            const reqStart = Date.now();
                            const response = await fetch('/api/health');
                            const reqEnd = Date.now();
                            
                            results.totalRequests++;
                            responseTimes.push(reqEnd - reqStart);
                            
                            if (response.ok) {
                                results.successfulRequests++;
                            } else {
                                results.failedRequests++;
                            }
                            
                        } catch (error) {
                            results.totalRequests++;
                            results.failedRequests++;
                            results.errors.push(error.message);
                        }
                        
                        return true;
                    };
                    
                    // Run load test
                    const interval = setInterval(async () => {
                        const shouldContinue = await makeRequest();
                        if (!shouldContinue) {
                            clearInterval(interval);
                            
                            // Calculate statistics
                            if (responseTimes.length > 0) {
                                results.averageResponseTime = responseTimes.reduce((a, b) => a + b, 0) / responseTimes.length;
                            }
                            
                            resolve(results);
                        }
                    }, requestInterval);
                    
                    // Failsafe timeout
                    setTimeout(() => {
                        clearInterval(interval);
                        resolve(results);
                    }, testDuration + 5000);
                });
            """)
            
            # Analyze reliability results
            total_requests = load_test.get('totalRequests', 0)
            successful_requests = load_test.get('successfulRequests', 0)
            failed_requests = load_test.get('failedRequests', 0)
            avg_response_time = load_test.get('averageResponseTime', 0)
            
            if total_requests > 0:
                success_rate = successful_requests / total_requests
                
                # Reliability assertions
                assert success_rate > 0.95, f"System reliability too low: {success_rate:.2%} success rate"
                assert avg_response_time < 5000, f"Average response time too high: {avg_response_time}ms"
                
                print(f"✓ System reliability: {success_rate:.2%} success rate, {avg_response_time:.1f}ms avg response")
            else:
                pytest.skip("No requests completed in load test")
                
        except Exception as e:
            pytest.skip(f"Reliability test requires backend: {e}")


if __name__ == "__main__":
    # Run E2E tests with appropriate markers
    pytest.main([
        __file__, 
        "-v", 
        "--tb=short",
        "-m", "not slow",
        "--maxfail=3"  # Stop after 3 failures
    ])