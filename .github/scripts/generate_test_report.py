#!/usr/bin/env python3
"""
Comprehensive Test Report Generator
Aggregates all test results and generates detailed HTML report with coverage analysis.
"""

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional
import os
import glob


class TestReportGenerator:
    """Generate comprehensive test reports from multiple test suite results."""
    
    def __init__(self):
        self.test_results = {
            'backend_unit': {'status': 'NOT_RUN', 'total': 0, 'passed': 0, 'failed': 0, 'skipped': 0, 'errors': []},
            'backend_security': {'status': 'NOT_RUN', 'total': 0, 'passed': 0, 'failed': 0, 'skipped': 0, 'errors': []},
            'backend_performance': {'status': 'NOT_RUN', 'total': 0, 'passed': 0, 'failed': 0, 'skipped': 0, 'errors': []},
            'frontend_unit': {'status': 'NOT_RUN', 'total': 0, 'passed': 0, 'failed': 0, 'skipped': 0, 'errors': []},
            'frontend_security': {'status': 'NOT_RUN', 'total': 0, 'passed': 0, 'failed': 0, 'skipped': 0, 'errors': []},
            'integration': {'status': 'NOT_RUN', 'total': 0, 'passed': 0, 'failed': 0, 'skipped': 0, 'errors': []},
            'e2e': {'status': 'NOT_RUN', 'total': 0, 'passed': 0, 'failed': 0, 'skipped': 0, 'errors': []}
        }
        
        self.coverage_data = {
            'backend_coverage': 0.0,
            'frontend_coverage': 0.0,
            'overall_coverage': 0.0
        }
        
        self.performance_data = {
            'benchmarks': [],
            'regressions': [],
            'improvements': []
        }
        
        self.security_data = {
            'vulnerabilities': [],
            'security_tests_passed': 0,
            'security_tests_failed': 0
        }
    
    def parse_junit_xml(self, xml_path: Path) -> Dict[str, Any]:
        """Parse JUnit XML test results."""
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
            
            # Handle different JUnit XML formats
            if root.tag == 'testsuites':
                testsuite = root.find('testsuite')
                if testsuite is None:
                    testsuite = root
            else:
                testsuite = root
            
            total = int(testsuite.get('tests', 0))
            failures = int(testsuite.get('failures', 0))
            errors = int(testsuite.get('errors', 0))
            skipped = int(testsuite.get('skipped', 0))
            passed = total - failures - errors - skipped
            
            # Extract error details
            error_details = []
            for testcase in testsuite.findall('testcase'):
                failure = testcase.find('failure')
                error = testcase.find('error')
                
                if failure is not None:
                    error_details.append({
                        'test': testcase.get('name'),
                        'class': testcase.get('classname', ''),
                        'type': 'failure',
                        'message': failure.get('message', ''),
                        'details': failure.text or ''
                    })
                
                if error is not None:
                    error_details.append({
                        'test': testcase.get('name'),
                        'class': testcase.get('classname', ''),
                        'type': 'error',
                        'message': error.get('message', ''),
                        'details': error.text or ''
                    })
            
            status = 'PASSED' if failures + errors == 0 else 'FAILED'
            
            return {
                'status': status,
                'total': total,
                'passed': passed,
                'failed': failures + errors,
                'skipped': skipped,
                'errors': error_details
            }
            
        except Exception as e:
            print(f"Error parsing {xml_path}: {e}")
            return {
                'status': 'ERROR',
                'total': 0,
                'passed': 0,
                'failed': 0,
                'skipped': 0,
                'errors': [{'test': 'XML_PARSE_ERROR', 'message': str(e)}]
            }
    
    def parse_coverage_xml(self, xml_path: Path) -> float:
        """Parse coverage XML report."""
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
            
            # Look for coverage percentage in different formats
            coverage_elem = root.find(".//coverage")
            if coverage_elem is not None:
                line_rate = coverage_elem.get('line-rate')
                if line_rate:
                    return float(line_rate) * 100
            
            # Alternative format
            for elem in root.iter():
                if elem.get('line-rate'):
                    return float(elem.get('line-rate')) * 100
            
            return 0.0
            
        except Exception as e:
            print(f"Error parsing coverage {xml_path}: {e}")
            return 0.0
    
    def parse_performance_json(self, json_path: Path) -> Dict[str, Any]:
        """Parse performance benchmark JSON."""
        try:
            with open(json_path, 'r') as f:
                data = json.load(f)
            
            benchmarks = []
            if 'benchmarks' in data:
                for benchmark in data['benchmarks']:
                    benchmarks.append({
                        'name': benchmark.get('name', ''),
                        'mean': benchmark.get('stats', {}).get('mean', 0),
                        'stddev': benchmark.get('stats', {}).get('stddev', 0),
                        'min': benchmark.get('stats', {}).get('min', 0),
                        'max': benchmark.get('stats', {}).get('max', 0),
                        'iterations': benchmark.get('stats', {}).get('iterations', 0)
                    })
            
            return {'benchmarks': benchmarks}
            
        except Exception as e:
            print(f"Error parsing performance {json_path}: {e}")
            return {'benchmarks': []}
    
    def parse_security_reports(self) -> Dict[str, Any]:
        """Parse security scan reports."""
        security_data = {
            'npm_audit': {'vulnerabilities': [], 'summary': {}},
            'safety_check': {'vulnerabilities': [], 'summary': {}},
            'trivy_scan': {'vulnerabilities': [], 'summary': {}}
        }
        
        # Parse npm audit
        npm_audit_files = glob.glob("**/npm-audit.json", recursive=True)
        for audit_file in npm_audit_files:
            try:
                with open(audit_file, 'r') as f:
                    npm_data = json.load(f)
                    
                if 'vulnerabilities' in npm_data:
                    for vuln_name, vuln_data in npm_data['vulnerabilities'].items():
                        security_data['npm_audit']['vulnerabilities'].append({
                            'name': vuln_name,
                            'severity': vuln_data.get('severity', 'unknown'),
                            'description': vuln_data.get('title', ''),
                            'fixed_version': vuln_data.get('fixAvailable', 'N/A')
                        })
                
                security_data['npm_audit']['summary'] = npm_data.get('metadata', {})
                
            except Exception as e:
                print(f"Error parsing npm audit {audit_file}: {e}")
        
        # Parse safety check
        safety_files = glob.glob("**/safety-report.json", recursive=True)
        for safety_file in safety_files:
            try:
                with open(safety_file, 'r') as f:
                    safety_data = json.load(f)
                    
                for vuln in safety_data:
                    security_data['safety_check']['vulnerabilities'].append({
                        'package': vuln.get('package_name', ''),
                        'version': vuln.get('analyzed_version', ''),
                        'vulnerability': vuln.get('vulnerability_id', ''),
                        'description': vuln.get('advisory', ''),
                        'severity': vuln.get('severity', 'unknown')
                    })
                    
            except Exception as e:
                print(f"Error parsing safety report {safety_file}: {e}")
        
        return security_data
    
    def collect_test_results(self):
        """Collect all test results from artifact files."""
        
        # Backend unit tests
        backend_unit_files = glob.glob("**/test-results.xml", recursive=True)
        for xml_file in backend_unit_files:
            if 'backend-unit-test-results' in xml_file or 'junit' in xml_file:
                result = self.parse_junit_xml(Path(xml_file))
                self.test_results['backend_unit'] = result
                break
        
        # Backend security tests
        security_files = glob.glob("**/security-*.xml", recursive=True)
        if security_files:
            combined_result = {'status': 'PASSED', 'total': 0, 'passed': 0, 'failed': 0, 'skipped': 0, 'errors': []}
            
            for xml_file in security_files:
                result = self.parse_junit_xml(Path(xml_file))
                combined_result['total'] += result['total']
                combined_result['passed'] += result['passed']
                combined_result['failed'] += result['failed']
                combined_result['skipped'] += result['skipped']
                combined_result['errors'].extend(result['errors'])
                
                if result['status'] == 'FAILED':
                    combined_result['status'] = 'FAILED'
            
            self.test_results['backend_security'] = combined_result
        
        # Backend performance tests
        performance_files = glob.glob("**/performance-results.xml", recursive=True)
        for xml_file in performance_files:
            result = self.parse_junit_xml(Path(xml_file))
            self.test_results['backend_performance'] = result
            break
        
        # Frontend unit tests
        frontend_unit_files = glob.glob("**/junit.xml", recursive=True)
        for xml_file in frontend_unit_files:
            if 'frontend-unit-test-results' in xml_file:
                result = self.parse_junit_xml(Path(xml_file))
                self.test_results['frontend_unit'] = result
                break
        
        # Frontend security tests  
        frontend_security_files = glob.glob("**/junit-security.xml", recursive=True) + \
                                 glob.glob("**/junit-worker.xml", recursive=True)
        if frontend_security_files:
            combined_result = {'status': 'PASSED', 'total': 0, 'passed': 0, 'failed': 0, 'skipped': 0, 'errors': []}
            
            for xml_file in frontend_security_files:
                result = self.parse_junit_xml(Path(xml_file))
                combined_result['total'] += result['total']
                combined_result['passed'] += result['passed']
                combined_result['failed'] += result['failed']
                combined_result['skipped'] += result['skipped']
                combined_result['errors'].extend(result['errors'])
                
                if result['status'] == 'FAILED':
                    combined_result['status'] = 'FAILED'
            
            self.test_results['frontend_security'] = combined_result
        
        # Integration tests
        integration_files = glob.glob("**/integration-results.xml", recursive=True)
        for xml_file in integration_files:
            result = self.parse_junit_xml(Path(xml_file))
            self.test_results['integration'] = result
            break
        
        # E2E tests
        e2e_files = glob.glob("**/e2e-results.xml", recursive=True)
        for xml_file in e2e_files:
            result = self.parse_junit_xml(Path(xml_file))
            self.test_results['e2e'] = result
            break
    
    def collect_coverage_data(self):
        """Collect coverage data from reports."""
        
        # Backend coverage
        backend_coverage_files = glob.glob("**/coverage.xml", recursive=True)
        for xml_file in backend_coverage_files:
            if 'backend' in xml_file or 'htmlcov' in str(Path(xml_file).parent):
                coverage = self.parse_coverage_xml(Path(xml_file))
                self.coverage_data['backend_coverage'] = coverage
                break
        
        # Frontend coverage
        frontend_coverage_files = glob.glob("**/lcov-report/index.html", recursive=True) + \
                                 glob.glob("**/coverage-summary.json", recursive=True)
        
        for coverage_file in frontend_coverage_files:
            if 'frontend' in coverage_file:
                # Try to parse frontend coverage
                try:
                    if coverage_file.endswith('.json'):
                        with open(coverage_file, 'r') as f:
                            data = json.load(f)
                            total = data.get('total', {})
                            lines = total.get('lines', {})
                            if 'pct' in lines:
                                self.coverage_data['frontend_coverage'] = lines['pct']
                except Exception as e:
                    print(f"Error parsing frontend coverage: {e}")
                break
        
        # Calculate overall coverage
        backend_cov = self.coverage_data['backend_coverage']
        frontend_cov = self.coverage_data['frontend_coverage']
        
        if backend_cov > 0 and frontend_cov > 0:
            self.coverage_data['overall_coverage'] = (backend_cov + frontend_cov) / 2
        elif backend_cov > 0:
            self.coverage_data['overall_coverage'] = backend_cov
        elif frontend_cov > 0:
            self.coverage_data['overall_coverage'] = frontend_cov
    
    def collect_performance_data(self):
        """Collect performance benchmark data."""
        
        benchmark_files = glob.glob("**/benchmark-results.json", recursive=True)
        for json_file in benchmark_files:
            perf_data = self.parse_performance_json(Path(json_file))
            self.performance_data['benchmarks'].extend(perf_data['benchmarks'])
    
    def collect_security_data(self):
        """Collect security scan data."""
        self.security_data = self.parse_security_reports()
    
    def calculate_overall_status(self) -> str:
        """Calculate overall test status."""
        failed_suites = []
        
        for suite_name, results in self.test_results.items():
            if results['status'] == 'FAILED':
                failed_suites.append(suite_name)
        
        if failed_suites:
            return 'FAILED'
        
        # Check if any tests actually ran
        total_tests = sum(results['total'] for results in self.test_results.values())
        if total_tests == 0:
            return 'NO_TESTS'
        
        return 'PASSED'
    
    def generate_html_report(self) -> str:
        """Generate comprehensive HTML report."""
        
        overall_status = self.calculate_overall_status()
        total_tests = sum(results['total'] for results in self.test_results.values())
        total_passed = sum(results['passed'] for results in self.test_results.values())
        total_failed = sum(results['failed'] for results in self.test_results.values())
        total_skipped = sum(results['skipped'] for results in self.test_results.values())
        
        html_template = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>RAG Agent - Comprehensive Test Report</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; padding: 20px; background: #f5f5f5; }}
        .container {{ max-width: 1200px; margin: 0 auto; background: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
        .header {{ text-align: center; margin-bottom: 30px; }}
        .status-badge {{ padding: 8px 16px; border-radius: 20px; color: white; font-weight: bold; display: inline-block; }}
        .status-passed {{ background: #28a745; }}
        .status-failed {{ background: #dc3545; }}
        .status-warning {{ background: #ffc107; color: #212529; }}
        .stats-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 20px; margin: 30px 0; }}
        .stat-card {{ background: #f8f9fa; padding: 20px; border-radius: 8px; text-align: center; }}
        .stat-number {{ font-size: 2em; font-weight: bold; color: #007bff; }}
        .stat-label {{ color: #6c757d; margin-top: 5px; }}
        .test-suite {{ margin: 20px 0; padding: 20px; border: 1px solid #dee2e6; border-radius: 8px; }}
        .test-suite-header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px; }}
        .test-suite-title {{ font-size: 1.2em; font-weight: bold; }}
        .test-results {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(100px, 1fr)); gap: 10px; }}
        .test-result {{ text-align: center; padding: 10px; border-radius: 4px; }}
        .test-result.passed {{ background: #d4edda; color: #155724; }}
        .test-result.failed {{ background: #f8d7da; color: #721c24; }}
        .test-result.skipped {{ background: #fff3cd; color: #856404; }}
        .coverage-bar {{ background: #e9ecef; height: 20px; border-radius: 10px; overflow: hidden; }}
        .coverage-fill {{ height: 100%; background: linear-gradient(90deg, #28a745, #20c997); transition: width 0.3s; }}
        .error-details {{ margin-top: 15px; padding: 15px; background: #f8f9fa; border-left: 4px solid #dc3545; }}
        .error-item {{ margin: 10px 0; padding: 10px; background: white; border-radius: 4px; }}
        .performance-chart {{ margin: 20px 0; }}
        .benchmark-item {{ display: flex; justify-content: between; padding: 10px; border-bottom: 1px solid #eee; }}
        .security-section {{ margin: 30px 0; }}
        .vulnerability-item {{ padding: 10px; margin: 5px 0; border-left: 4px solid #ffc107; background: #fffbf0; }}
        .timestamp {{ text-align: center; margin-top: 30px; color: #6c757d; font-size: 0.9em; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>RAG Agent - Comprehensive Test Report</h1>
            <div class="status-badge status-{'passed' if overall_status == 'PASSED' else 'failed'}">
                {overall_status}
            </div>
        </div>

        <div class="stats-grid">
            <div class="stat-card">
                <div class="stat-number">{total_tests}</div>
                <div class="stat-label">Total Tests</div>
            </div>
            <div class="stat-card">
                <div class="stat-number">{total_passed}</div>
                <div class="stat-label">Passed</div>
            </div>
            <div class="stat-card">
                <div class="stat-number">{total_failed}</div>
                <div class="stat-label">Failed</div>
            </div>
            <div class="stat-card">
                <div class="stat-number">{total_skipped}</div>
                <div class="stat-label">Skipped</div>
            </div>
        </div>

        <h2>Coverage Report</h2>
        <div class="stats-grid">
            <div class="stat-card">
                <div class="stat-number">{self.coverage_data['backend_coverage']:.1f}%</div>
                <div class="stat-label">Backend Coverage</div>
                <div class="coverage-bar">
                    <div class="coverage-fill" style="width: {self.coverage_data['backend_coverage']}%"></div>
                </div>
            </div>
            <div class="stat-card">
                <div class="stat-number">{self.coverage_data['frontend_coverage']:.1f}%</div>
                <div class="stat-label">Frontend Coverage</div>
                <div class="coverage-bar">
                    <div class="coverage-fill" style="width: {self.coverage_data['frontend_coverage']}%"></div>
                </div>
            </div>
            <div class="stat-card">
                <div class="stat-number">{self.coverage_data['overall_coverage']:.1f}%</div>
                <div class="stat-label">Overall Coverage</div>
                <div class="coverage-bar">
                    <div class="coverage-fill" style="width: {self.coverage_data['overall_coverage']}%"></div>
                </div>
            </div>
        </div>

        <h2>Test Suites</h2>
        """
        
        # Add test suite details
        suite_labels = {
            'backend_unit': 'Backend Unit Tests',
            'backend_security': 'Backend Security Tests',
            'backend_performance': 'Backend Performance Tests',
            'frontend_unit': 'Frontend Unit Tests',
            'frontend_security': 'Frontend Security Tests',
            'integration': 'Integration Tests',
            'e2e': 'End-to-End Tests'
        }
        
        for suite_key, suite_data in self.test_results.items():
            if suite_data['total'] == 0:
                continue
                
            suite_label = suite_labels.get(suite_key, suite_key)
            status_class = 'passed' if suite_data['status'] == 'PASSED' else 'failed'
            
            html_template += f"""
        <div class="test-suite">
            <div class="test-suite-header">
                <div class="test-suite-title">{suite_label}</div>
                <div class="status-badge status-{status_class.replace('failed', 'failed')}">{suite_data['status']}</div>
            </div>
            <div class="test-results">
                <div class="test-result passed">
                    <strong>{suite_data['passed']}</strong><br>Passed
                </div>
                <div class="test-result failed">
                    <strong>{suite_data['failed']}</strong><br>Failed
                </div>
                <div class="test-result skipped">
                    <strong>{suite_data['skipped']}</strong><br>Skipped
                </div>
                <div class="test-result">
                    <strong>{suite_data['total']}</strong><br>Total
                </div>
            </div>
            """
            
            # Add error details if there are any
            if suite_data['errors']:
                html_template += '<div class="error-details"><h4>Failures and Errors:</h4>'
                for error in suite_data['errors'][:10]:  # Limit to first 10 errors
                    html_template += f"""
                    <div class="error-item">
                        <strong>{error.get('test', 'Unknown Test')}</strong> ({error.get('type', 'error')})<br>
                        <em>{error.get('message', 'No message')}</em>
                    </div>
                    """
                
                if len(suite_data['errors']) > 10:
                    html_template += f"<p><em>... and {len(suite_data['errors']) - 10} more errors</em></p>"
                
                html_template += '</div>'
            
            html_template += '</div>'
        
        # Add performance section
        if self.performance_data['benchmarks']:
            html_template += """
        <h2>Performance Benchmarks</h2>
        <div class="performance-chart">
            """
            
            for benchmark in self.performance_data['benchmarks']:
                html_template += f"""
                <div class="benchmark-item">
                    <div style="flex: 1;">
                        <strong>{benchmark['name']}</strong><br>
                        Mean: {benchmark['mean']:.4f}s ± {benchmark['stddev']:.4f}s<br>
                        Iterations: {benchmark['iterations']}
                    </div>
                </div>
                """
            
            html_template += '</div>'
        
        # Add security section
        total_vulnerabilities = (
            len(self.security_data.get('npm_audit', {}).get('vulnerabilities', [])) +
            len(self.security_data.get('safety_check', {}).get('vulnerabilities', [])) +
            len(self.security_data.get('trivy_scan', {}).get('vulnerabilities', []))
        )
        
        if total_vulnerabilities > 0:
            html_template += f"""
        <h2>Security Findings</h2>
        <div class="security-section">
            <div class="stat-card">
                <div class="stat-number">{total_vulnerabilities}</div>
                <div class="stat-label">Total Vulnerabilities Found</div>
            </div>
            """
            
            # Add vulnerability details (limited)
            for scan_type, scan_data in self.security_data.items():
                if scan_data.get('vulnerabilities'):
                    html_template += f"<h4>{scan_type.replace('_', ' ').title()}</h4>"
                    for vuln in scan_data['vulnerabilities'][:5]:  # Limit to 5 per type
                        html_template += f"""
                        <div class="vulnerability-item">
                            <strong>{vuln.get('name', vuln.get('package', 'Unknown'))}</strong><br>
                            Severity: {vuln.get('severity', 'unknown')}<br>
                            {vuln.get('description', '')[:100]}...
                        </div>
                        """
            
            html_template += '</div>'
        
        # Footer
        html_template += f"""
        <div class="timestamp">
            Report generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S UTC')}
        </div>
    </div>
</body>
</html>
        """
        
        return html_template
    
    def generate_summary_json(self) -> Dict[str, Any]:
        """Generate JSON summary for programmatic consumption."""
        overall_status = self.calculate_overall_status()
        
        return {
            'overall_status': overall_status,
            'timestamp': datetime.now().isoformat(),
            'total_tests': sum(results['total'] for results in self.test_results.values()),
            'total_passed': sum(results['passed'] for results in self.test_results.values()),
            'total_failed': sum(results['failed'] for results in self.test_results.values()),
            'total_skipped': sum(results['skipped'] for results in self.test_results.values()),
            **self.test_results
        }
    
    def generate_coverage_summary(self) -> Dict[str, Any]:
        """Generate coverage summary JSON."""
        return {
            'timestamp': datetime.now().isoformat(),
            **self.coverage_data
        }
    
    def generate_reports(self):
        """Generate all reports."""
        print("Collecting test results...")
        self.collect_test_results()
        
        print("Collecting coverage data...")
        self.collect_coverage_data()
        
        print("Collecting performance data...")
        self.collect_performance_data()
        
        print("Collecting security data...")
        self.collect_security_data()
        
        print("Generating HTML report...")
        html_report = self.generate_html_report()
        with open('test-report.html', 'w', encoding='utf-8') as f:
            f.write(html_report)
        
        print("Generating summary JSON...")
        summary_json = self.generate_summary_json()
        with open('test-summary.json', 'w') as f:
            json.dump(summary_json, f, indent=2)
        
        print("Generating coverage summary...")
        coverage_json = self.generate_coverage_summary()
        with open('coverage-summary.json', 'w') as f:
            json.dump(coverage_json, f, indent=2)
        
        print(f"Reports generated successfully!")
        print(f"Overall Status: {summary_json['overall_status']}")
        print(f"Total Tests: {summary_json['total_tests']}")
        print(f"Passed: {summary_json['total_passed']}")
        print(f"Failed: {summary_json['total_failed']}")
        print(f"Coverage: {coverage_json['overall_coverage']:.1f}%")


if __name__ == "__main__":
    generator = TestReportGenerator()
    generator.generate_reports()