#!/usr/bin/env python3
"""
Redis setup and configuration guide for RAG Agent.
Provides step-by-step instructions for Redis installation and configuration.
"""

import os
import sys
import logging
import subprocess
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class RedisSetup:
    """Redis setup and configuration manager"""
    
    def __init__(self):
        self.redis_configs = {
            'local': {
                'url': 'redis://localhost:6379',
                'password': '',
                'db': 0
            },
            'docker': {
                'url': 'redis://redis:6379',
                'password': '',
                'db': 0
            },
            'production': {
                'url': 'redis://production-redis:6379',
                'password': 'your-secure-redis-password',
                'db': 0
            }
        }
    
    def detect_redis_installation(self):
        """Detect if Redis is installed locally"""
        logger.info("🔍 Checking for Redis installation...")
        
        # Check if redis-cli is available
        try:
            result = subprocess.run([
                'redis-cli', '--version'
            ], capture_output=True, text=True, check=True)
            
            logger.info("✅ Redis CLI found")
            logger.info(f"Version: {result.stdout.strip()}")
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            logger.info("❌ Redis CLI not found")
            return False
    
    def test_redis_connection(self, url, password=''):
        """Test Redis connection"""
        logger.info(f"🔗 Testing Redis connection to {url}...")
        
        # Simple connection test without redis-py
        try:
            import socket
            import time
            
            # Parse Redis URL
            if url.startswith('redis://'):
                url = url[8:]  # Remove redis:// prefix
            
            if ':' in url:
                host, port = url.split(':', 1)
                port = int(port)
            else:
                host = url
                port = 6379
            
            # Test socket connection
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            
            result = sock.connect_ex((host, port))
            sock.close()
            
            if result == 0:
                logger.info("✅ Redis connection successful")
                return True
            else:
                logger.error(f"❌ Redis connection failed: Cannot connect to {host}:{port}")
                return False
                
        except Exception as e:
            logger.error(f"❌ Redis connection test failed: {e}")
            return False
    
    def generate_redis_docker_compose(self):
        """Generate Docker Compose configuration for Redis"""
        logger.info("🐳 Generating Redis Docker Compose configuration...")
        
        docker_compose_content = '''version: '3.8'

services:
  redis:
    image: redis:7-alpine
    container_name: rag-agent-redis
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
      - ./redis.conf:/usr/local/etc/redis/redis.conf
    command: redis-server /usr/local/etc/redis/redis.conf
    restart: unless-stopped
    networks:
      - rag-network

volumes:
  redis_data:
    driver: local

networks:
  rag-network:
    driver: bridge
'''
        
        redis_conf_content = '''# Redis configuration for RAG Agent
bind 127.0.0.1
port 6379

# Security
requirepass your-secure-redis-password

# Persistence
save 900 1
save 300 10
save 60 10000

# Memory management
maxmemory 256mb
maxmemory-policy allkeys-lru

# Logging
loglevel notice
logfile /var/log/redis/redis-server.log

# Network
timeout 300
tcp-keepalive 60

# Performance
databases 16
'''
        
        # Write Docker Compose file
        compose_file = Path("redis-docker-compose.yml")
        with open(compose_file, 'w') as f:
            f.write(docker_compose_content)
        
        # Write Redis config file
        redis_conf_file = Path("redis.conf")
        with open(redis_conf_file, 'w') as f:
            f.write(redis_conf_content)
        
        logger.info(f"✅ Created {compose_file}")
        logger.info(f"✅ Created {redis_conf_file}")
        
        return compose_file, redis_conf_file
    
    def generate_redis_installation_guide(self):
        """Generate installation guide for different platforms"""
        logger.info("📖 Generating Redis installation guide...")
        
        guide_content = '''# Redis Installation Guide for RAG Agent

## Option 1: Local Installation

### Ubuntu/Debian:
```bash
sudo apt update
sudo apt install redis-server
sudo systemctl start redis-server
sudo systemctl enable redis-server
```

### CentOS/RHEL:
```bash
sudo yum install epel-release
sudo yum install redis
sudo systemctl start redis
sudo systemctl enable redis
```

### macOS:
```bash
brew install redis
brew services start redis
```

### Windows:
- Download Redis for Windows from: https://github.com/microsoftarchive/redis/releases
- Or use Windows Subsystem for Linux (WSL)

## Option 2: Docker Installation

### Using Docker Compose:
```bash
# Use the generated redis-docker-compose.yml file
docker-compose -f redis-docker-compose.yml up -d
```

### Using Docker directly:
```bash
docker run -d \\
  --name rag-agent-redis \\
  -p 6379:6379 \\
  -v redis_data:/data \\
  redis:7-alpine \\
  redis-server --requirepass your-secure-redis-password
```

## Option 3: Cloud Redis Services

### AWS ElastiCache:
1. Go to AWS ElastiCache console
2. Create Redis cluster
3. Note the endpoint and configure security groups
4. Update REDIS_URL in your .env file

### Google Cloud Memorystore:
1. Go to Google Cloud Console
2. Navigate to Memorystore for Redis
3. Create Redis instance
4. Note the IP address and configure VPC

### Azure Cache for Redis:
1. Go to Azure Portal
2. Create Azure Cache for Redis
3. Note the hostname and access keys
4. Update configuration

## Configuration

### Basic Configuration (.env):
```
REDIS_URL=redis://localhost:6379
REDIS_PASSWORD=your-secure-redis-password
REDIS_DB=0
```

### Production Configuration:
```
REDIS_URL=redis://your-production-redis:6379
REDIS_PASSWORD=your-very-secure-production-password
REDIS_DB=0
```

## Testing Redis Connection

### Using redis-cli:
```bash
redis-cli -h localhost -p 6379 -a your-password ping
```

### Using Python:
```python
import redis
r = redis.Redis(host='localhost', port=6379, password='your-password', db=0)
r.ping()
```

## Security Recommendations

1. **Always use passwords** in production
2. **Bind to specific interfaces** (not 0.0.0.0 in production)
3. **Use TLS/SSL** for production deployments
4. **Regular backups** of Redis data
5. **Monitor Redis performance** and memory usage
6. **Update Redis regularly** for security patches

## Performance Tuning

### Memory Configuration:
```
maxmemory 1gb
maxmemory-policy allkeys-lru
```

### Persistence Configuration:
```
save 900 1
save 300 10
save 60 10000
```

### Network Configuration:
```
timeout 300
tcp-keepalive 60
```
'''
        
        guide_file = Path("REDIS_SETUP_GUIDE.md")
        with open(guide_file, 'w') as f:
            f.write(guide_content)
        
        logger.info(f"✅ Created {guide_file}")
        return guide_file
    
    def interactive_redis_setup(self):
        """Interactive Redis setup"""
        logger.info("🔧 Starting interactive Redis setup...")
        
        print("\\n" + "="*60)
        print("   RAG AGENT V2 - REDIS SETUP")
        print("="*60)
        print("\\nRedis is required for rate limiting and caching functionality.\\n")
        
        # Check if Redis is already installed
        redis_installed = self.detect_redis_installation()
        
        if redis_installed:
            print("✅ Redis is already installed on this system!")
            
            # Test local connection
            if self.test_redis_connection('localhost:6379'):
                print("✅ Redis is running and accessible")
                
                # Update environment configuration
                return self.configure_environment('local')
            else:
                print("❌ Redis is installed but not running")
                print("\\nTo start Redis:")
                print("  Linux/macOS: sudo systemctl start redis")
                print("  or: redis-server")
        
        # Show setup options
        print("\\n🔧 Redis Setup Options:")
        print("   1. Install Redis locally")
        print("   2. Use Docker/Docker Compose")
        print("   3. Use cloud Redis service")
        print("   4. Configure existing Redis")
        print("   5. Skip Redis setup (limited functionality)")
        
        choice = input("\\nChoose setup option (1-5): ").strip()
        
        if choice == '1':
            return self.setup_local_redis()
        elif choice == '2':
            return self.setup_docker_redis()
        elif choice == '3':
            return self.setup_cloud_redis()
        elif choice == '4':
            return self.configure_existing_redis()
        else:
            return self.skip_redis_setup()
    
    def setup_local_redis(self):
        """Setup local Redis installation"""
        logger.info("🏠 Setting up local Redis...")
        
        # Generate installation guide
        guide_file = self.generate_redis_installation_guide()
        
        print(f"\\n📖 Redis installation guide created: {guide_file}")
        print("\\nPlease follow the installation instructions for your platform.")
        print("After installation, run this script again to configure Redis.")
        
        return False
    
    def setup_docker_redis(self):
        """Setup Docker Redis"""
        logger.info("🐳 Setting up Docker Redis...")
        
        # Generate Docker Compose files
        compose_file, redis_conf = self.generate_redis_docker_compose()
        
        print(f"\\n✅ Docker configuration created:")
        print(f"   - {compose_file}")
        print(f"   - {redis_conf}")
        print("\\nTo start Redis with Docker:")
        print(f"   docker-compose -f {compose_file} up -d")
        print("\\nAfter starting Docker Redis, run this script again to test the connection.")
        
        return False
    
    def setup_cloud_redis(self):
        """Setup cloud Redis service"""
        logger.info("☁️  Setting up cloud Redis...")
        
        print("\\n☁️  Cloud Redis Setup")
        print("Please provide your cloud Redis connection details:")
        
        redis_url = input("Redis URL (redis://host:port): ").strip()
        if not redis_url:
            print("❌ Redis URL is required")
            return False
        
        redis_password = input("Redis password (optional): ").strip()
        
        # Test connection
        if self.test_redis_connection(redis_url, redis_password):
            return self.configure_environment('cloud', redis_url, redis_password)
        else:
            print("❌ Failed to connect to cloud Redis")
            return False
    
    def configure_existing_redis(self):
        """Configure existing Redis"""
        logger.info("⚙️  Configuring existing Redis...")
        
        print("\\n⚙️  Existing Redis Configuration")
        
        redis_url = input("Redis URL [redis://localhost:6379]: ").strip()
        if not redis_url:
            redis_url = "redis://localhost:6379"
        
        redis_password = input("Redis password (optional): ").strip()
        
        # Test connection
        if self.test_redis_connection(redis_url, redis_password):
            return self.configure_environment('existing', redis_url, redis_password)
        else:
            print("❌ Failed to connect to Redis")
            return False
    
    def skip_redis_setup(self):
        """Skip Redis setup"""
        logger.info("⏭️  Skipping Redis setup...")
        
        print("\\n⚠️  Skipping Redis Setup")
        print("\\nRedis provides important functionality:")
        print("   - Rate limiting for API protection")
        print("   - Caching for improved performance")
        print("   - Session management")
        print("\\nThe application will work with limited functionality.")
        
        return self.configure_environment('none')
    
    def configure_environment(self, setup_type, url=None, password=None):
        """Configure environment variables for Redis"""
        logger.info(f"📝 Configuring environment for {setup_type} Redis...")
        
        env_file = Path(".env.production")
        
        if not env_file.exists():
            logger.error("❌ .env.production file not found")
            return False
        
        # Read current configuration
        with open(env_file, 'r') as f:
            lines = f.readlines()
        
        # Update Redis configuration
        new_lines = []
        redis_section = False
        
        for line in lines:
            if line.strip() == "# Redis Configuration":
                redis_section = True
                new_lines.append(line)
                continue
            
            if redis_section and line.strip() == "":
                # End of Redis section
                redis_section = False
                new_lines.append(line)
                continue
            
            if redis_section:
                if line.startswith("REDIS_URL="):
                    if setup_type == 'none':
                        new_lines.append("REDIS_URL=\\n")
                    else:
                        redis_url = url or self.redis_configs.get(setup_type, {}).get('url', '')
                        new_lines.append(f"REDIS_URL={redis_url}\\n")
                elif line.startswith("REDIS_PASSWORD="):
                    if setup_type == 'none':
                        new_lines.append("REDIS_PASSWORD=\\n")
                    else:
                        redis_password = password or self.redis_configs.get(setup_type, {}).get('password', '')
                        new_lines.append(f"REDIS_PASSWORD={redis_password}\\n")
                else:
                    new_lines.append(line)
            else:
                new_lines.append(line)
        
        # Write updated configuration
        with open(env_file, 'w') as f:
            f.writelines(new_lines)
        
        logger.info(f"✅ Environment configured for {setup_type} Redis")
        return True
    
    def run_setup(self):
        """Run Redis setup"""
        try:
            success = self.interactive_redis_setup()
            
            if success:
                print("\\n" + "="*60)
                print("🎉 REDIS SETUP COMPLETED!")
                print("="*60)
                print("\\n✅ Redis configuration updated")
                print("✅ Environment variables configured")
                print("\\n📋 Next steps:")
                print("   1. Test Redis connection")
                print("   2. Configure Supabase database")
                print("   3. Set up OpenAI API credentials")
                print("   4. Run integration tests")
            else:
                print("\\n" + "="*60)
                print("⚠️  REDIS SETUP INCOMPLETE")
                print("="*60)
                print("\\n📋 Please complete Redis setup and run this script again.")
            
            return success
            
        except KeyboardInterrupt:
            print("\\n\\n❌ Setup interrupted by user")
            return False
        except Exception as e:
            logger.error(f"Unexpected error during Redis setup: {e}")
            return False

def main():
    """Main Redis setup function"""
    setup = RedisSetup()
    success = setup.run_setup()
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())