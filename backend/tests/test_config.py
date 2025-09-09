"""
Global test configuration and fixtures.
This module sets up the test environment.
"""
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

# Set up test environment before any imports
os.environ["TESTING"] = "true"
os.environ["ENVIRONMENT"] = "testing"

# Ensure backend directory is in path
backend_dir = Path(__file__).parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

# Basic mocks for external services
def create_mock_redis():
    """Create a comprehensive Redis mock."""
    mock_redis = MagicMock()
    
    # Basic operations
    mock_redis.ping.return_value = True
    mock_redis.get.return_value = None
    mock_redis.set.return_value = True
    mock_redis.delete.return_value = 1
    mock_redis.exists.return_value = 0
    mock_redis.expire.return_value = True
    mock_redis.ttl.return_value = 3600
    mock_redis.incr.return_value = 1
    
    # Hash operations
    mock_redis.hset.return_value = 1
    mock_redis.hget.return_value = None
    mock_redis.hgetall.return_value = {}
    mock_redis.hdel.return_value = 1
    
    # Pipeline
    mock_pipeline = MagicMock()
    mock_pipeline.execute.return_value = []
    mock_redis.pipeline.return_value = mock_pipeline
    
    # Info
    mock_redis.info.return_value = {"redis_version": "6.0.0"}
    
    return mock_redis