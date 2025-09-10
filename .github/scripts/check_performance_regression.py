#!/usr/bin/env python3
"""
Performance Regression Detection Script
Compares current performance metrics with historical baselines to detect regressions.
"""

import json
import os
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timedelta
import statistics


class PerformanceRegressionChecker:
    """Check for performance regressions in test results."""
    
    def __init__(self):
        self.current_benchmarks = []
        self.baseline_benchmarks = []
        self.regression_threshold = 0.20  # 20% slower is considered regression
        self.improvement_threshold = 0.10  # 10% faster is considered improvement
        self.min_samples = 3  # Minimum samples needed for reliable comparison
        
        self.results = {
            'regressions': [],
            'improvements': [],
            'stable': [],
            'new_benchmarks': [],
            'missing_benchmarks': []
        }
    
    def load_current_benchmarks(self, benchmark_file: Path) -> bool:
        """Load current benchmark results."""
        try:
            with open(benchmark_file, 'r') as f:
                data = json.load(f)
            
            if 'benchmarks' in data:
                self.current_benchmarks = data['benchmarks']
                return True
            
            return False
            
        except Exception as e:
            print(f"Error loading current benchmarks from {benchmark_file}: {e}")
            return False
    
    def load_baseline_benchmarks(self) -> bool:
        """Load historical baseline benchmarks."""
        baseline_file = Path("performance-baseline.json")
        
        if not baseline_file.exists():
            print("No baseline file found. Creating new baseline from current results.")
            return self.create_new_baseline()
        
        try:
            with open(baseline_file, 'r') as f:
                data = json.load(f)
            
            self.baseline_benchmarks = data.get('benchmarks', [])
            return len(self.baseline_benchmarks) > 0
            
        except Exception as e:
            print(f"Error loading baseline benchmarks: {e}")
            return False
    
    def create_new_baseline(self) -> bool:
        """Create a new performance baseline from current benchmarks."""
        if not self.current_benchmarks:
            return False
        
        baseline_data = {
            'created_date': datetime.now().isoformat(),
            'version': os.getenv('GITHUB_SHA', 'unknown'),
            'benchmarks': self.current_benchmarks.copy()
        }
        
        try:
            with open('performance-baseline.json', 'w') as f:
                json.dump(baseline_data, f, indent=2)
            
            print(f"Created new performance baseline with {len(self.current_benchmarks)} benchmarks")
            return True
            
        except Exception as e:
            print(f"Error creating baseline: {e}")
            return False
    
    def find_matching_baseline(self, current_benchmark: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Find matching baseline benchmark by name."""
        current_name = current_benchmark.get('name', '')
        
        for baseline_benchmark in self.baseline_benchmarks:
            if baseline_benchmark.get('name') == current_name:
                return baseline_benchmark
        
        return None
    
    def calculate_performance_change(
        self, 
        current_time: float, 
        baseline_time: float
    ) -> Tuple[float, str]:
        """Calculate performance change percentage and classification."""
        if baseline_time == 0:
            return 0.0, 'stable'
        
        change_ratio = (current_time - baseline_time) / baseline_time
        change_percent = change_ratio * 100
        
        if change_ratio > self.regression_threshold:
            return change_percent, 'regression'
        elif change_ratio < -self.improvement_threshold:
            return change_percent, 'improvement'
        else:
            return change_percent, 'stable'
    
    def analyze_benchmark_comparison(
        self, 
        current: Dict[str, Any], 
        baseline: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Analyze a single benchmark comparison."""
        current_stats = current.get('stats', {})
        baseline_stats = baseline.get('stats', {})
        
        # Use mean time for comparison
        current_mean = current_stats.get('mean', current.get('mean', 0))
        baseline_mean = baseline_stats.get('mean', baseline.get('mean', 0))
        
        change_percent, classification = self.calculate_performance_change(
            current_mean, baseline_mean
        )
        
        # Calculate confidence based on standard deviation
        current_stddev = current_stats.get('stddev', current.get('stddev', 0))
        baseline_stddev = baseline_stats.get('stddev', baseline.get('stddev', 0))
        
        confidence = 'high'
        if current_stddev > current_mean * 0.2 or baseline_stddev > baseline_mean * 0.2:
            confidence = 'low'
        elif current_stddev > current_mean * 0.1 or baseline_stddev > baseline_mean * 0.1:
            confidence = 'medium'
        
        return {
            'name': current.get('name', ''),
            'current_mean': current_mean,
            'baseline_mean': baseline_mean,
            'change_percent': change_percent,
            'classification': classification,
            'confidence': confidence,
            'current_iterations': current_stats.get('iterations', current.get('iterations', 0)),
            'baseline_iterations': baseline_stats.get('iterations', baseline.get('iterations', 0)),
            'current_stddev': current_stddev,
            'baseline_stddev': baseline_stddev
        }
    
    def perform_regression_analysis(self):
        """Perform comprehensive regression analysis."""
        if not self.current_benchmarks:
            print("No current benchmarks to analyze")
            return
        
        current_benchmark_names = {b.get('name') for b in self.current_benchmarks}
        baseline_benchmark_names = {b.get('name') for b in self.baseline_benchmarks}
        
        # Analyze current benchmarks
        for current_benchmark in self.current_benchmarks:
            baseline_benchmark = self.find_matching_baseline(current_benchmark)
            
            if baseline_benchmark:
                analysis = self.analyze_benchmark_comparison(current_benchmark, baseline_benchmark)
                
                classification = analysis['classification']
                if classification == 'regression':
                    self.results['regressions'].append(analysis)
                elif classification == 'improvement':
                    self.results['improvements'].append(analysis)
                else:
                    self.results['stable'].append(analysis)
            else:
                # New benchmark without baseline
                self.results['new_benchmarks'].append({
                    'name': current_benchmark.get('name', ''),
                    'mean': current_benchmark.get('stats', {}).get('mean', 
                                                               current_benchmark.get('mean', 0)),
                    'iterations': current_benchmark.get('stats', {}).get('iterations',
                                                                        current_benchmark.get('iterations', 0))
                })
        
        # Find missing benchmarks (in baseline but not current)
        for baseline_benchmark in self.baseline_benchmarks:
            if baseline_benchmark.get('name') not in current_benchmark_names:
                self.results['missing_benchmarks'].append({
                    'name': baseline_benchmark.get('name', ''),
                    'baseline_mean': baseline_benchmark.get('stats', {}).get('mean',
                                                                           baseline_benchmark.get('mean', 0))
                })
    
    def generate_performance_report(self) -> Dict[str, Any]:
        """Generate comprehensive performance report."""
        total_benchmarks = len(self.current_benchmarks)
        total_regressions = len(self.results['regressions'])
        total_improvements = len(self.results['improvements'])
        
        # Calculate summary statistics
        if total_regressions > 0:
            avg_regression = statistics.mean(r['change_percent'] for r in self.results['regressions'])
            max_regression = max(r['change_percent'] for r in self.results['regressions'])
        else:
            avg_regression = 0.0
            max_regression = 0.0
        
        if total_improvements > 0:
            avg_improvement = statistics.mean(abs(i['change_percent']) for i in self.results['improvements'])
            max_improvement = max(abs(i['change_percent']) for i in self.results['improvements'])
        else:
            avg_improvement = 0.0
            max_improvement = 0.0
        
        # Determine overall status
        if total_regressions == 0:
            overall_status = 'PASSED'
        elif total_regressions > total_benchmarks * 0.2:  # More than 20% regressed
            overall_status = 'CRITICAL'
        elif any(r['change_percent'] > 50 for r in self.results['regressions']):  # Any >50% regression
            overall_status = 'CRITICAL'
        else:
            overall_status = 'WARNING'
        
        return {
            'overall_status': overall_status,
            'summary': {
                'total_benchmarks': total_benchmarks,
                'regressions': total_regressions,
                'improvements': total_improvements,
                'stable': len(self.results['stable']),
                'new_benchmarks': len(self.results['new_benchmarks']),
                'missing_benchmarks': len(self.results['missing_benchmarks']),
                'avg_regression_percent': avg_regression,
                'max_regression_percent': max_regression,
                'avg_improvement_percent': avg_improvement,
                'max_improvement_percent': max_improvement
            },
            'details': self.results,
            'timestamp': datetime.now().isoformat(),
            'thresholds': {
                'regression_threshold': self.regression_threshold * 100,
                'improvement_threshold': self.improvement_threshold * 100
            }
        }
    
    def generate_performance_html_report(self, report_data: Dict[str, Any]) -> str:
        """Generate HTML performance report."""
        status = report_data['overall_status']
        summary = report_data['summary']
        details = report_data['details']
        
        status_color = {
            'PASSED': '#28a745',
            'WARNING': '#ffc107', 
            'CRITICAL': '#dc3545'
        }.get(status, '#6c757d')
        
        html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Performance Regression Report</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; padding: 20px; background: #f5f5f5; }}
        .container {{ max-width: 1000px; margin: 0 auto; background: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
        .header {{ text-align: center; margin-bottom: 30px; }}
        .status-badge {{ padding: 8px 16px; border-radius: 20px; color: white; font-weight: bold; background: {status_color}; }}
        .stats-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 20px; margin: 30px 0; }}
        .stat-card {{ background: #f8f9fa; padding: 20px; border-radius: 8px; text-align: center; }}
        .stat-number {{ font-size: 2em; font-weight: bold; color: #007bff; }}
        .stat-label {{ color: #6c757d; margin-top: 5px; }}
        .regression {{ color: #dc3545; }}
        .improvement {{ color: #28a745; }}
        .section {{ margin: 30px 0; }}
        .benchmark-item {{ display: flex; justify-content: space-between; align-items: center; padding: 15px; margin: 10px 0; background: #f8f9fa; border-radius: 8px; border-left: 4px solid #dee2e6; }}
        .benchmark-item.regression {{ border-left-color: #dc3545; background: #f8d7da; }}
        .benchmark-item.improvement {{ border-left-color: #28a745; background: #d4edda; }}
        .benchmark-name {{ font-weight: bold; }}
        .benchmark-stats {{ text-align: right; }}
        .change-percent {{ font-size: 1.2em; font-weight: bold; }}
        .confidence-low {{ opacity: 0.7; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Performance Regression Report</h1>
            <div class="status-badge">{status}</div>
        </div>

        <div class="stats-grid">
            <div class="stat-card">
                <div class="stat-number">{summary['total_benchmarks']}</div>
                <div class="stat-label">Total Benchmarks</div>
            </div>
            <div class="stat-card">
                <div class="stat-number regression">{summary['regressions']}</div>
                <div class="stat-label">Regressions</div>
            </div>
            <div class="stat-card">
                <div class="stat-number improvement">{summary['improvements']}</div>
                <div class="stat-label">Improvements</div>
            </div>
            <div class="stat-card">
                <div class="stat-number">{summary['stable']}</div>
                <div class="stat-label">Stable</div>
            </div>
        </div>
        """
        
        # Regressions section
        if details['regressions']:
            html += """
        <div class="section">
            <h2>⚠️ Performance Regressions</h2>
            """
            
            for regression in details['regressions']:
                confidence_class = 'confidence-low' if regression['confidence'] == 'low' else ''
                html += f"""
            <div class="benchmark-item regression {confidence_class}">
                <div>
                    <div class="benchmark-name">{regression['name']}</div>
                    <div>Current: {regression['current_mean']:.4f}s → Baseline: {regression['baseline_mean']:.4f}s</div>
                    <div>Confidence: {regression['confidence']}</div>
                </div>
                <div class="benchmark-stats">
                    <div class="change-percent regression">+{regression['change_percent']:.1f}%</div>
                </div>
            </div>
                """
            
            html += "</div>"
        
        # Improvements section
        if details['improvements']:
            html += """
        <div class="section">
            <h2>🚀 Performance Improvements</h2>
            """
            
            for improvement in details['improvements']:
                confidence_class = 'confidence-low' if improvement['confidence'] == 'low' else ''
                html += f"""
            <div class="benchmark-item improvement {confidence_class}">
                <div>
                    <div class="benchmark-name">{improvement['name']}</div>
                    <div>Current: {improvement['current_mean']:.4f}s → Baseline: {improvement['baseline_mean']:.4f}s</div>
                    <div>Confidence: {improvement['confidence']}</div>
                </div>
                <div class="benchmark-stats">
                    <div class="change-percent improvement">{improvement['change_percent']:.1f}%</div>
                </div>
            </div>
                """
            
            html += "</div>"
        
        # New benchmarks
        if details['new_benchmarks']:
            html += """
        <div class="section">
            <h2>📊 New Benchmarks</h2>
            """
            
            for new_benchmark in details['new_benchmarks']:
                html += f"""
            <div class="benchmark-item">
                <div>
                    <div class="benchmark-name">{new_benchmark['name']}</div>
                    <div>Mean: {new_benchmark['mean']:.4f}s</div>
                </div>
            </div>
                """
            
            html += "</div>"
        
        html += f"""
        <div style="text-align: center; margin-top: 30px; color: #6c757d; font-size: 0.9em;">
            Report generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S UTC')}
        </div>
    </div>
</body>
</html>
        """
        
        return html
    
    def check_performance_regression(self, benchmark_file_path: str = None):
        """Main method to check for performance regressions."""
        print("Starting performance regression analysis...")
        
        # Find benchmark file
        if benchmark_file_path:
            benchmark_file = Path(benchmark_file_path)
        else:
            # Look for benchmark files in common locations
            possible_paths = [
                "benchmark-results.json",
                "**/benchmark-results.json",
                "backend/benchmark-results.json"
            ]
            
            benchmark_file = None
            for pattern in possible_paths:
                import glob
                files = glob.glob(pattern, recursive=True)
                if files:
                    benchmark_file = Path(files[0])
                    break
        
        if not benchmark_file or not benchmark_file.exists():
            print("No benchmark results found. Skipping regression analysis.")
            return
        
        print(f"Loading current benchmarks from {benchmark_file}")
        if not self.load_current_benchmarks(benchmark_file):
            print("Failed to load current benchmarks")
            return
        
        print("Loading baseline benchmarks...")
        if not self.load_baseline_benchmarks():
            print("Failed to load baseline benchmarks")
            return
        
        print("Performing regression analysis...")
        self.perform_regression_analysis()
        
        print("Generating performance report...")
        report_data = self.generate_performance_report()
        
        # Save JSON report
        with open('performance-regression-report.json', 'w') as f:
            json.dump(report_data, f, indent=2)
        
        # Generate HTML report
        html_report = self.generate_performance_html_report(report_data)
        with open('performance-report.html', 'w') as f:
            f.write(html_report)
        
        # Update baseline if needed (only if no critical regressions)
        if report_data['overall_status'] != 'CRITICAL':
            print("Updating performance baseline...")
            self.update_baseline()
        
        # Print summary
        summary = report_data['summary']
        print(f"\nPerformance Analysis Summary:")
        print(f"Overall Status: {report_data['overall_status']}")
        print(f"Total Benchmarks: {summary['total_benchmarks']}")
        print(f"Regressions: {summary['regressions']}")
        print(f"Improvements: {summary['improvements']}")
        print(f"Stable: {summary['stable']}")
        
        if summary['regressions'] > 0:
            print(f"Average Regression: {summary['avg_regression_percent']:.1f}%")
            print(f"Max Regression: {summary['max_regression_percent']:.1f}%")
        
        if summary['improvements'] > 0:
            print(f"Average Improvement: {summary['avg_improvement_percent']:.1f}%")
        
        # Exit with appropriate code
        if report_data['overall_status'] == 'CRITICAL':
            print("\n❌ Critical performance regressions detected!")
            exit(1)
        elif report_data['overall_status'] == 'WARNING':
            print("\n⚠️  Performance regressions detected but within acceptable range.")
            exit(0)
        else:
            print("\n✅ No significant performance regressions detected.")
            exit(0)
    
    def update_baseline(self):
        """Update baseline with current results."""
        try:
            # Load existing baseline
            baseline_file = Path("performance-baseline.json")
            if baseline_file.exists():
                with open(baseline_file, 'r') as f:
                    baseline_data = json.load(f)
            else:
                baseline_data = {}
            
            # Update with current benchmarks
            baseline_data.update({
                'updated_date': datetime.now().isoformat(),
                'version': os.getenv('GITHUB_SHA', 'unknown'),
                'benchmarks': self.current_benchmarks
            })
            
            # Write updated baseline
            with open('performance-baseline.json', 'w') as f:
                json.dump(baseline_data, f, indent=2)
            
            print("Performance baseline updated successfully")
            
        except Exception as e:
            print(f"Failed to update baseline: {e}")


if __name__ == "__main__":
    import sys
    
    benchmark_file = sys.argv[1] if len(sys.argv) > 1 else None
    checker = PerformanceRegressionChecker()
    checker.check_performance_regression(benchmark_file)