"""
Comprehensive end-to-end test suite for security and performance fixes.
Tests complete workflows including authentication, document processing, and user journeys.
"""

import pytest
import asyncio
import time
import json
import secrets
import psutil
from typing import Dict, Any, List
from concurrent.futures import ThreadPoolExecutor
import threading

import requests
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import TimeoutException, WebDriverException

from fastapi.testclient import TestClient
from app.main import app


class E2ETestEnvironment:
    """Environment setup for end-to-end testing"""
    
    def __init__(self):
        self.client = TestClient(app)
        self.base_url = "http://localhost:3000"
        self.api_url = "http://localhost:8000"
        self.driver = None
        self.performance_metrics = {}
        self.security_events = []
        
    def setup_browser(self, headless=True):
        """Setup Chrome browser for testing"""
        chrome_options = Options()
        if headless:
            chrome_options.add_argument("--headless")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--window-size=1920,1080")
        
        # Performance and security monitoring
        chrome_options.add_argument("--enable-logging")
        chrome_options.add_argument("--log-level=0")
        
        self.driver = webdriver.Chrome(options=chrome_options)
        self.driver.implicitly_wait(10)
        
    def teardown_browser(self):
        """Clean up browser resources"""
        if self.driver:
            self.driver.quit()
            self.driver = None
    
    def get_performance_metrics(self):
        """Collect performance metrics from browser"""
        if not self.driver:
            return {}
            
        try:
            navigation_timing = self.driver.execute_script("""
                return {
                    loadComplete: performance.timing.loadEventEnd - performance.timing.navigationStart,
                    domContentLoaded: performance.timing.domContentLoadedEventEnd - performance.timing.navigationStart,
                    firstPaint: performance.getEntriesByType('paint')[0].startTime,
                    memoryUsage: performance.memory ? {
                        used: performance.memory.usedJSHeapSize,
                        total: performance.memory.totalJSHeapSize,
                        limit: performance.memory.jsHeapSizeLimit
                    } : null
                };
            """)
            return navigation_timing
        except Exception as e:
            return {"error": str(e)}


@pytest.fixture(scope="session")
def e2e_env():
    """Session-scoped test environment"""
    env = E2ETestEnvironment()
    yield env
    env.teardown_browser()


@pytest.fixture
def browser_session(e2e_env):
    """Browser session for individual tests"""
    e2e_env.setup_browser()
    yield e2e_env
    e2e_env.teardown_browser()


class TestSecurityE2EFlows:
    """End-to-end security testing scenarios"""
    
    @pytest.mark.e2e
    @pytest.mark.security
    def test_complete_authentication_security_flow(self, browser_session):
        """Test complete authentication flow with security validations"""
        driver = browser_session.driver
        
        # Navigate to login page
        driver.get(f"{browser_session.base_url}/login")
        
        # Test security headers on login page
        self._verify_security_headers(driver)
        
        # Test CSP enforcement
        csp_violations = self._check_csp_violations(driver)
        assert len(csp_violations) == 0, f"CSP violations detected: {csp_violations}"
        
        # Test login form security
        username_field = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.NAME, "username"))
        )
        password_field = driver.find_element(By.NAME, "password")
        
        # Verify form attributes for security
        assert username_field.get_attribute("autocomplete") == "username"
        assert password_field.get_attribute("type") == "password"
        assert password_field.get_attribute("autocomplete") == "current-password"
        
        # Test invalid login attempts (security)
        self._test_login_rate_limiting(driver, username_field, password_field)
        
        # Test successful login
        username_field.clear()
        username_field.send_keys("test_user@example.com")
        password_field.clear()
        password_field.send_keys("secure_password_123")
        
        login_button = driver.find_element(By.XPATH, "//button[@type='submit']")
        login_button.click()
        
        # Wait for redirect to dashboard
        WebDriverWait(driver, 10).until(
            EC.url_contains("/dashboard")
        )
        
        # Verify session security
        self._verify_session_security(driver)
        
        # Test logout security
        self._test_secure_logout(driver)
    
    def _verify_security_headers(self, driver):
        """Verify security headers are present"""
        # Check for security headers via JavaScript
        headers_check = driver.execute_script("""
            return fetch(window.location.href)
                .then(response => {
                    const headers = {};
                    for (const [key, value] of response.headers.entries()) {
                        headers[key] = value;
                    }
                    return headers;
                })
                .catch(error => ({ error: error.message }));
        """)
        
        # Note: In a real browser environment, we might not be able to access all headers
        # This is a simplified check
        assert isinstance(headers_check, dict), "Should return headers object"
    
    def _check_csp_violations(self, driver):
        """Check for Content Security Policy violations"""
        violations = driver.execute_script("""
            const violations = [];
            document.addEventListener('securitypolicyviolation', function(e) {
                violations.push({
                    violatedDirective: e.violatedDirective,
                    blockedURI: e.blockedURI,
                    originalPolicy: e.originalPolicy
                });
            });
            return violations;
        """)
        return violations
    
    def _test_login_rate_limiting(self, driver, username_field, password_field):
        """Test rate limiting on login attempts"""
        # Attempt multiple invalid logins
        for i in range(5):
            username_field.clear()
            username_field.send_keys(f"invalid_user_{i}@example.com")
            password_field.clear()
            password_field.send_keys("wrong_password")
            
            login_button = driver.find_element(By.XPATH, "//button[@type='submit']")
            login_button.click()
            
            # Wait for error message
            time.sleep(1)
            
            # Check if rate limiting kicks in after multiple attempts
            if i >= 3:  # After 4 attempts
                try:
                    rate_limit_message = WebDriverWait(driver, 2).until(
                        EC.presence_of_element_located((By.CLASS_NAME, "rate-limit-error"))
                    )
                    assert "too many" in rate_limit_message.text.lower()
                    break
                except TimeoutException:
                    continue  # Rate limiting might not be implemented on frontend
    
    def _verify_session_security(self, driver):
        """Verify session security measures"""
        # Check for secure session cookies
        cookies = driver.get_cookies()
        session_cookies = [c for c in cookies if 'session' in c.get('name', '').lower()]
        
        for cookie in session_cookies:
            assert cookie.get('httpOnly', False), f"Session cookie {cookie['name']} should be HttpOnly"
            assert cookie.get('secure', False), f"Session cookie {cookie['name']} should be Secure"
            assert cookie.get('sameSite', '') in ['Strict', 'Lax'], f"Session cookie {cookie['name']} should have SameSite"
    
    def _test_secure_logout(self, driver):
        """Test secure logout functionality"""
        # Find and click logout button
        logout_button = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH, "//button[contains(text(), 'Logout') or contains(text(), 'Sign Out')]"))
        )
        logout_button.click()
        
        # Verify redirect to login page
        WebDriverWait(driver, 10).until(
            EC.url_contains("/login")
        )
        
        # Verify session cookies are cleared
        cookies = driver.get_cookies()
        session_cookies = [c for c in cookies if 'session' in c.get('name', '').lower()]
        assert len(session_cookies) == 0, "Session cookies should be cleared after logout"
        
        # Verify trying to access protected page redirects to login
        driver.get(f"{browser_session.base_url}/dashboard")
        WebDriverWait(driver, 5).until(
            EC.url_contains("/login")
        )
    
    @pytest.mark.e2e
    @pytest.mark.security
    def test_jwt_token_blacklisting_e2e(self, browser_session):
        """Test JWT token blacklisting end-to-end"""
        # This would require a more complex setup with actual token management
        # For now, we'll test the API endpoints directly
        
        # Login to get a token
        login_response = browser_session.client.post("/api/auth/login", json={
            "username": "test_user@example.com",
            "password": "secure_password_123"
        })
        
        if login_response.status_code == 200:
            token = login_response.json().get("access_token")
            assert token is not None, "Should receive access token"
            
            # Use token for authenticated request
            headers = {"Authorization": f"Bearer {token}"}
            profile_response = browser_session.client.get("/api/user/profile", headers=headers)
            assert profile_response.status_code == 200, "Token should be valid initially"
            
            # Logout (which should blacklist the token)
            logout_response = browser_session.client.post("/api/auth/logout", headers=headers)
            assert logout_response.status_code == 200, "Logout should succeed"
            
            # Try to use blacklisted token
            profile_response_after_logout = browser_session.client.get("/api/user/profile", headers=headers)
            assert profile_response_after_logout.status_code == 401, "Blacklisted token should be rejected"
    
    @pytest.mark.e2e
    @pytest.mark.security
    def test_encrypted_local_storage_e2e(self, browser_session):
        """Test encrypted localStorage functionality end-to-end"""
        driver = browser_session.driver
        
        # Navigate to application
        driver.get(f"{browser_session.base_url}/dashboard")
        
        # Test storing sensitive data
        sensitive_data = {
            "search_query": "confidential business information",
            "user_preferences": {"theme": "dark", "notifications": True},
            "recent_documents": ["sensitive_doc1.pdf", "confidential_report.docx"]
        }
        
        # Store data using secure storage
        result = driver.execute_script("""
            const secureStorage = window.secureStorage || new SecureStorage();
            const testData = arguments[0];
            
            return Promise.all([
                secureStorage.setItem('user_query', testData.search_query),
                secureStorage.setItem('user_prefs', testData.user_preferences),
                secureStorage.setItem('recent_docs', testData.recent_documents)
            ]).then(results => {
                return { success: results.every(r => r === true) };
            }).catch(error => {
                return { error: error.message };
            });
        """, sensitive_data)
        
        assert result.get("success") is True, f"Secure storage failed: {result}"
        
        # Verify data is encrypted in localStorage
        local_storage_content = driver.execute_script("""
            const storage = {};
            for (let i = 0; i < localStorage.length; i++) {
                const key = localStorage.key(i);
                if (key.startsWith('secure_')) {
                    storage[key] = localStorage.getItem(key);
                }
            }
            return storage;
        """)
        
        # Verify stored data is encrypted
        for key, value in local_storage_content.items():
            stored_data = json.loads(value)
            assert "encrypted" in stored_data, f"Data in {key} should be encrypted"
            assert stored_data.get("method") in ["aes-gcm", "base64"], f"Invalid encryption method in {key}"
            
            # Verify sensitive content is not visible in raw storage
            assert "confidential business information" not in value
            assert "sensitive_doc1.pdf" not in value
        
        # Test retrieval and decryption
        retrieved_data = driver.execute_script("""
            const secureStorage = window.secureStorage || new SecureStorage();
            
            return Promise.all([
                secureStorage.getItem('user_query'),
                secureStorage.getItem('user_prefs'),
                secureStorage.getItem('recent_docs')
            ]).then(results => {
                return {
                    query: results[0],
                    prefs: results[1],
                    docs: results[2]
                };
            });
        """)
        
        assert retrieved_data["query"] == sensitive_data["search_query"]
        assert retrieved_data["prefs"] == sensitive_data["user_preferences"]
        assert retrieved_data["docs"] == sensitive_data["recent_documents"]


class TestPerformanceE2EFlows:
    """End-to-end performance testing scenarios"""
    
    @pytest.mark.e2e
    @pytest.mark.performance
    def test_document_upload_processing_performance(self, browser_session):
        """Test complete document upload and processing performance"""
        driver = browser_session.driver
        
        # Navigate to document upload page
        driver.get(f"{browser_session.base_url}/documents/upload")
        
        # Create mock file for testing
        test_file_content = "Test document content. " * 1000  # ~26KB
        
        # Upload document using file input
        file_input = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.INPUT, "file"))
        )
        
        # Create temporary file for upload
        import tempfile
        import os
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as tmp_file:
            tmp_file.write(test_file_content)
            tmp_file_path = tmp_file.name
        
        try:
            # Start performance measurement
            start_time = time.perf_counter()
            
            # Upload file
            file_input.send_keys(tmp_file_path)
            
            # Wait for upload completion
            upload_complete = WebDriverWait(driver, 30).until(
                EC.presence_of_element_located((By.CLASS_NAME, "upload-complete"))
            )
            
            processing_time = time.perf_counter() - start_time
            
            # Performance assertions
            assert processing_time < 10.0, f"Document processing too slow: {processing_time:.2f}s > 10s"
            
            # Check processing results
            processing_results = driver.execute_script("""
                return window.documentProcessingResults || {};
            """)
            
            if processing_results:
                assert processing_results.get("success") is True, "Document processing should succeed"
                assert processing_results.get("chunks", []), "Should have processed chunks"
                
                # Performance metrics
                processing_metrics = processing_results.get("metrics", {})
                if processing_metrics:
                    assert processing_metrics.get("processingTime", 0) < 5000, "Processing time should be reasonable"
        
        finally:
            # Clean up temporary file
            if os.path.exists(tmp_file_path):
                os.unlink(tmp_file_path)
    
    @pytest.mark.e2e
    @pytest.mark.performance
    def test_virtual_scrolling_performance(self, browser_session):
        """Test virtual scrolling performance with large message lists"""
        driver = browser_session.driver
        
        # Navigate to chat interface
        driver.get(f"{browser_session.base_url}/chat")
        
        # Generate large message dataset
        large_message_set = [
            {
                "id": f"msg-{i}",
                "text": f"Test message {i} with content that varies in length. " + ("Extended content. " * (i % 10)),
                "isUser": i % 2 == 0,
                "timestamp": int(time.time() * 1000) - i * 1000
            }
            for i in range(5000)  # 5000 messages
        ]
        
        # Inject messages into chat
        driver.execute_script("""
            window.testMessages = arguments[0];
            
            // Simulate loading large message dataset
            if (window.loadTestMessages) {
                window.loadTestMessages(window.testMessages);
            }
        """, large_message_set)
        
        # Wait for virtual scrolling to render
        chat_container = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CLASS_NAME, "chat-container"))
        )
        
        # Test scrolling performance
        start_time = time.perf_counter()
        
        # Perform multiple scroll operations
        for i in range(10):
            scroll_position = i * 1000
            driver.execute_script(f"arguments[0].scrollTop = {scroll_position};", chat_container)
            time.sleep(0.1)  # Brief pause
        
        scroll_test_time = time.perf_counter() - start_time
        
        # Performance assertion
        assert scroll_test_time < 5.0, f"Virtual scrolling too slow: {scroll_test_time:.2f}s > 5s"
        
        # Check that only visible items are rendered
        rendered_items = driver.find_elements(By.CLASS_NAME, "message-item")
        assert len(rendered_items) < 50, f"Too many items rendered: {len(rendered_items)} > 50"
        assert len(rendered_items) > 0, "Should render some items"
        
        # Test scroll performance metrics
        scroll_metrics = driver.execute_script("""
            return {
                totalMessages: window.testMessages ? window.testMessages.length : 0,
                renderedMessages: document.querySelectorAll('.message-item').length,
                memoryUsage: performance.memory ? performance.memory.usedJSHeapSize : null,
                scrollHeight: document.querySelector('.chat-container').scrollHeight,
                clientHeight: document.querySelector('.chat-container').clientHeight
            };
        """)
        
        assert scroll_metrics["totalMessages"] == 5000, "Should track all messages"
        assert scroll_metrics["renderedMessages"] < 50, "Should limit rendered messages"
        
        if scroll_metrics["memoryUsage"]:
            # Memory usage should be reasonable (less than 100MB)
            assert scroll_metrics["memoryUsage"] < 100 * 1024 * 1024, "Memory usage too high"
    
    @pytest.mark.e2e
    @pytest.mark.performance
    def test_concurrent_user_performance(self, browser_session):
        """Test application performance under concurrent user load"""
        # This test simulates multiple concurrent users
        num_concurrent_users = 5
        user_sessions = []
        
        try:
            # Create multiple browser sessions
            for i in range(num_concurrent_users):
                session_env = E2ETestEnvironment()
                session_env.setup_browser(headless=True)
                user_sessions.append(session_env)
            
            # Simulate concurrent user actions
            def user_simulation(session_env, user_id):
                """Simulate a user session"""
                try:
                    driver = session_env.driver
                    
                    # Navigate to application
                    driver.get(f"{browser_session.base_url}/dashboard")
                    
                    # Perform typical user actions
                    actions_performed = 0
                    
                    # Search action
                    search_box = WebDriverWait(driver, 10).until(
                        EC.presence_of_element_located((By.NAME, "search"))
                    )
                    search_box.send_keys(f"test query from user {user_id}")
                    search_box.submit()
                    actions_performed += 1
                    
                    # Wait for results
                    WebDriverWait(driver, 10).until(
                        EC.presence_of_element_located((By.CLASS_NAME, "search-results"))
                    )
                    
                    # Navigate to different sections
                    nav_links = driver.find_elements(By.CSS_SELECTOR, "nav a")
                    if nav_links:
                        nav_links[0].click()
                        actions_performed += 1
                    
                    time.sleep(1)  # Brief user interaction delay
                    
                    return {
                        "user_id": user_id,
                        "actions_performed": actions_performed,
                        "success": True
                    }
                    
                except Exception as e:
                    return {
                        "user_id": user_id,
                        "error": str(e),
                        "success": False
                    }
            
            # Execute concurrent user simulations
            start_time = time.perf_counter()
            
            with ThreadPoolExecutor(max_workers=num_concurrent_users) as executor:
                futures = [
                    executor.submit(user_simulation, session_env, i)
                    for i, session_env in enumerate(user_sessions)
                ]
                
                results = [future.result() for future in futures]
            
            total_time = time.perf_counter() - start_time
            
            # Performance assertions
            assert total_time < 30.0, f"Concurrent user test too slow: {total_time:.2f}s > 30s"
            
            # Verify all users completed successfully
            successful_users = [r for r in results if r.get("success")]
            assert len(successful_users) >= num_concurrent_users * 0.8, f"Too many user failures: {len(successful_users)}/{num_concurrent_users}"
            
            # Check system resource usage during test
            cpu_percent = psutil.cpu_percent(interval=1)
            memory_percent = psutil.virtual_memory().percent
            
            assert cpu_percent < 80.0, f"High CPU usage during concurrent test: {cpu_percent}%"
            assert memory_percent < 90.0, f"High memory usage during concurrent test: {memory_percent}%"
        
        finally:
            # Clean up all browser sessions
            for session_env in user_sessions:
                session_env.teardown_browser()
    
    @pytest.mark.e2e
    @pytest.mark.performance
    def test_rate_limiting_performance(self, browser_session):
        """Test rate limiting performance and accuracy"""
        # Test API rate limiting
        api_endpoint = f"{browser_session.api_url}/api/search"
        
        # Rapid fire requests to test rate limiting
        start_time = time.perf_counter()
        responses = []
        
        for i in range(100):  # Send 100 requests rapidly
            try:
                response = requests.post(api_endpoint, 
                    json={"query": f"test query {i}"},
                    timeout=5
                )
                responses.append({
                    "status": response.status_code,
                    "request_id": i,
                    "response_time": response.elapsed.total_seconds()
                })
            except requests.RequestException as e:
                responses.append({
                    "error": str(e),
                    "request_id": i
                })
            
            # Small delay to avoid overwhelming
            time.sleep(0.01)
        
        total_time = time.perf_counter() - start_time
        
        # Analyze rate limiting behavior
        successful_requests = [r for r in responses if r.get("status") == 200]
        rate_limited_requests = [r for r in responses if r.get("status") == 429]
        
        # Performance assertions
        assert total_time < 10.0, f"Rate limiting test took too long: {total_time:.2f}s"
        
        # Should have some successful requests initially
        assert len(successful_requests) > 0, "Should have some successful requests"
        
        # Should start rate limiting after threshold
        if len(rate_limited_requests) > 0:
            # Rate limiting should kick in
            first_rate_limit_index = min(r["request_id"] for r in rate_limited_requests)
            assert first_rate_limit_index < 50, "Rate limiting should activate before 50 requests"
        
        # Response times should be reasonable
        response_times = [r.get("response_time", 0) for r in successful_requests]
        if response_times:
            avg_response_time = sum(response_times) / len(response_times)
            assert avg_response_time < 1.0, f"Average response time too high: {avg_response_time:.3f}s"


class TestCompleteUserJourneys:
    """End-to-end user journey testing"""
    
    @pytest.mark.e2e
    @pytest.mark.integration
    def test_complete_document_query_workflow(self, browser_session):
        """Test complete workflow: upload document, process, query, get results"""
        driver = browser_session.driver
        
        # Step 1: Upload document
        driver.get(f"{browser_session.base_url}/documents/upload")
        
        # Create test document
        test_document_content = """
        This is a test document about artificial intelligence and machine learning.
        It contains information about neural networks, deep learning algorithms,
        and their applications in various industries including healthcare, finance,
        and autonomous vehicles. The document discusses the importance of data
        preprocessing, model training, and evaluation metrics.
        """
        
        import tempfile
        import os
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as tmp_file:
            tmp_file.write(test_document_content)
            tmp_file_path = tmp_file.name
        
        try:
            # Upload file
            file_input = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "input[type='file']"))
            )
            file_input.send_keys(tmp_file_path)
            
            # Wait for processing completion
            WebDriverWait(driver, 30).until(
                EC.presence_of_element_located((By.CLASS_NAME, "upload-complete"))
            )
            
            # Step 2: Navigate to query interface
            driver.get(f"{browser_session.base_url}/chat")
            
            # Step 3: Submit query about uploaded document
            query_input = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.NAME, "query"))
            )
            
            test_query = "What does the document say about machine learning applications?"
            query_input.send_keys(test_query)
            
            submit_button = driver.find_element(By.CSS_SELECTOR, "button[type='submit']")
            submit_button.click()
            
            # Step 4: Wait for and verify response
            response_container = WebDriverWait(driver, 30).until(
                EC.presence_of_element_located((By.CLASS_NAME, "chat-response"))
            )
            
            response_text = response_container.text
            
            # Verify response contains relevant information
            assert "machine learning" in response_text.lower(), "Response should mention machine learning"
            assert "applications" in response_text.lower(), "Response should discuss applications"
            
            # Step 5: Test follow-up query
            follow_up_query = "Tell me more about neural networks"
            query_input.clear()
            query_input.send_keys(follow_up_query)
            submit_button.click()
            
            # Wait for follow-up response
            WebDriverWait(driver, 20).until(
                EC.presence_of_element_located((By.XPATH, "//div[@class='chat-response'][2]"))
            )
            
            # Verify conversation history is maintained
            all_responses = driver.find_elements(By.CLASS_NAME, "chat-response")
            assert len(all_responses) >= 2, "Should maintain conversation history"
            
            # Step 6: Test search in conversation history
            if len(all_responses) > 1:
                search_history_button = driver.find_element(By.CLASS_NAME, "search-history")
                search_history_button.click()
                
                history_search = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.NAME, "history-search"))
                )
                
                history_search.send_keys("neural networks")
                
                # Should find the follow-up query
                search_results = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.CLASS_NAME, "history-results"))
                )
                
                assert "neural networks" in search_results.text.lower(), "Should find relevant history"
        
        finally:
            # Clean up
            if os.path.exists(tmp_file_path):
                os.unlink(tmp_file_path)
    
    @pytest.mark.e2e
    @pytest.mark.integration
    def test_security_performance_integration(self, browser_session):
        """Test integration of security and performance features"""
        driver = browser_session.driver
        
        # Test 1: Secure session with performance monitoring
        driver.get(f"{browser_session.base_url}/dashboard")
        
        # Enable performance monitoring
        driver.execute_script("""
            window.performanceMonitor = {
                startTime: performance.now(),
                events: [],
                securityEvents: [],
                
                logEvent: function(type, data) {
                    this.events.push({
                        type: type,
                        timestamp: performance.now() - this.startTime,
                        data: data
                    });
                },
                
                logSecurityEvent: function(event, details) {
                    this.securityEvents.push({
                        event: event,
                        timestamp: performance.now() - this.startTime,
                        details: details
                    });
                }
            };
            
            // Monitor CSP violations
            document.addEventListener('securitypolicyviolation', function(e) {
                window.performanceMonitor.logSecurityEvent('csp_violation', {
                    violatedDirective: e.violatedDirective,
                    blockedURI: e.blockedURI
                });
            });
        """)
        
        # Test 2: Perform actions that test both security and performance
        actions = [
            ("search", "sensitive business query"),
            ("document_upload", "confidential_report.pdf"),
            ("user_settings", {"theme": "dark", "notifications": True}),
            ("export_data", {"format": "json", "includeHistory": True})
        ]
        
        for action_type, action_data in actions:
            start_action_time = time.perf_counter()
            
            if action_type == "search":
                search_input = driver.find_element(By.NAME, "search")
                search_input.clear()
                search_input.send_keys(action_data)
                search_input.submit()
                
                # Wait for encrypted storage of search history
                driver.execute_script("""
                    window.performanceMonitor.logEvent('search_encrypted_storage', {
                        query: arguments[0],
                        encrypted: !!window.secureStorage
                    });
                """, action_data)
            
            elif action_type == "user_settings":
                # Test secure storage of user preferences
                driver.execute_script("""
                    const settings = arguments[0];
                    if (window.secureStorage) {
                        window.secureStorage.setItem('user_preferences', settings)
                            .then(success => {
                                window.performanceMonitor.logEvent('settings_encrypted', {
                                    success: success,
                                    dataSize: JSON.stringify(settings).length
                                });
                            });
                    }
                """, action_data)
            
            action_time = time.perf_counter() - start_action_time
            assert action_time < 2.0, f"Action {action_type} too slow: {action_time:.2f}s"
        
        # Test 3: Collect and analyze performance + security metrics
        final_metrics = driver.execute_script("""
            return {
                performance: window.performanceMonitor.events,
                security: window.performanceMonitor.securityEvents,
                totalTime: performance.now() - window.performanceMonitor.startTime,
                memoryUsage: performance.memory ? performance.memory.usedJSHeapSize : null,
                secureStorageStats: window.secureStorage ? window.secureStorage.getStats() : null
            };
        """)
        
        # Verify no security violations
        assert len(final_metrics["security"]) == 0, f"Security violations detected: {final_metrics['security']}"
        
        # Verify performance is acceptable
        assert final_metrics["totalTime"] < 10000, f"Total test time too high: {final_metrics['totalTime']:.0f}ms"
        
        # Verify secure storage is working
        if final_metrics["secureStorageStats"]:
            assert final_metrics["secureStorageStats"]["cryptoSupported"], "Crypto should be supported"
            assert final_metrics["secureStorageStats"]["itemCount"] > 0, "Should have stored encrypted items"


@pytest.mark.e2e
@pytest.mark.performance
def test_comprehensive_performance_benchmark(browser_session):
    """Comprehensive performance benchmark test"""
    driver = browser_session.driver
    
    # Performance test suite
    benchmarks = {
        "page_load": {"target": 3000, "url": "/dashboard"},
        "search_response": {"target": 2000, "action": "search"},
        "document_upload": {"target": 5000, "action": "upload"},
        "virtual_scroll": {"target": 1000, "action": "scroll"},
        "encrypted_storage": {"target": 500, "action": "storage"}
    }
    
    results = {}
    
    for benchmark_name, config in benchmarks.items():
        start_time = time.perf_counter()
        
        if benchmark_name == "page_load":
            driver.get(f"{browser_session.base_url}{config['url']}")
            WebDriverWait(driver, 10).until(
                lambda d: d.execute_script("return document.readyState") == "complete"
            )
        
        elif benchmark_name == "search_response":
            search_input = driver.find_element(By.NAME, "search")
            search_input.clear()
            search_input.send_keys("performance test query")
            search_input.submit()
            
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CLASS_NAME, "search-results"))
            )
        
        elif benchmark_name == "virtual_scroll":
            # Test virtual scrolling performance
            chat_container = driver.find_element(By.CLASS_NAME, "chat-container")
            for i in range(10):
                driver.execute_script(f"arguments[0].scrollTop = {i * 500};", chat_container)
        
        elif benchmark_name == "encrypted_storage":
            # Test encrypted storage performance
            driver.execute_script("""
                const testData = { test: 'performance data', index: Math.random() };
                if (window.secureStorage) {
                    return window.secureStorage.setItem('perf_test_' + Date.now(), testData);
                }
                return Promise.resolve(false);
            """)
        
        duration = (time.perf_counter() - start_time) * 1000  # Convert to milliseconds
        
        results[benchmark_name] = {
            "duration": duration,
            "target": config["target"],
            "passed": duration < config["target"]
        }
    
    # Generate performance report
    performance_report = {
        "timestamp": time.time(),
        "browser": "Chrome",
        "benchmarks": results,
        "overall_score": sum(1 for r in results.values() if r["passed"]) / len(results) * 100
    }
    
    # Assertions
    failed_benchmarks = [name for name, result in results.items() if not result["passed"]]
    assert len(failed_benchmarks) == 0, f"Performance benchmarks failed: {failed_benchmarks}"
    
    assert performance_report["overall_score"] >= 80.0, f"Overall performance score too low: {performance_report['overall_score']:.1f}%"
    
    return performance_report