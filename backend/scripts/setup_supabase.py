#!/usr/bin/env python3
"""
Supabase setup and configuration guide for RAG Agent.
Provides step-by-step instructions for Supabase setup and vector database configuration.
"""

import os
import sys
import logging
import json
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class SupabaseSetup:
    """Supabase setup and configuration manager"""
    
    def __init__(self):
        self.table_schema = {
            "documentacion_regulatoria": {
                "columns": [
                    {"name": "id", "type": "bigint", "primary": True},
                    {"name": "url", "type": "text"},
                    {"name": "chunk_number", "type": "integer"},
                    {"name": "title", "type": "text"},
                    {"name": "summary", "type": "text"},
                    {"name": "content", "type": "text"},
                    {"name": "metadata", "type": "jsonb"},
                    {"name": "embedding", "type": "vector(1536)"},
                    {"name": "created_at", "type": "timestamp with time zone", "default": "now()"},
                    {"name": "updated_at", "type": "timestamp with time zone", "default": "now()"}
                ],
                "indexes": [
                    {"name": "idx_documentacion_url", "columns": ["url"]},
                    {"name": "idx_documentacion_embedding", "type": "ivfflat", "columns": ["embedding"], "options": "lists = 100"},
                    {"name": "idx_documentacion_metadata", "type": "gin", "columns": ["metadata"]}
                ]
            }
        }
        
        self.rpc_functions = {
            "match_pd_mex": """
CREATE OR REPLACE FUNCTION match_pd_mex(
    query_embedding vector(1536),
    match_threshold float DEFAULT 0.7,
    match_count int DEFAULT 10
)
RETURNS TABLE (
    id bigint,
    url text,
    chunk_number integer,
    title text,
    summary text,
    content text,
    metadata jsonb,
    similarity float
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        dr.id,
        dr.url,
        dr.chunk_number,
        dr.title,
        dr.summary,
        dr.content,
        dr.metadata,
        1 - (dr.embedding <=> query_embedding) AS similarity
    FROM documentacion_regulatoria dr
    WHERE 1 - (dr.embedding <=> query_embedding) > match_threshold
    ORDER BY dr.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;
""",
            "match_pd_mex_by_cluster": """
CREATE OR REPLACE FUNCTION match_pd_mex_by_cluster(
    query_embedding vector(1536),
    cluster_filter text DEFAULT NULL,
    match_threshold float DEFAULT 0.7,
    match_count int DEFAULT 10
)
RETURNS TABLE (
    id bigint,
    url text,
    chunk_number integer,
    title text,
    summary text,
    content text,
    metadata jsonb,
    similarity float
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        dr.id,
        dr.url,
        dr.chunk_number,
        dr.title,
        dr.summary,
        dr.content,
        dr.metadata,
        1 - (dr.embedding <=> query_embedding) AS similarity
    FROM documentacion_regulatoria dr
    WHERE 
        (cluster_filter IS NULL OR dr.metadata->>'cluster' = cluster_filter)
        AND 1 - (dr.embedding <=> query_embedding) > match_threshold
    ORDER BY dr.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;
"""
        }
    
    def generate_supabase_setup_guide(self):
        """Generate comprehensive Supabase setup guide"""
        logger.info("📖 Generating Supabase setup guide...")
        
        guide_content = '''# Supabase Setup Guide for RAG Agent

## Overview
RAG Agent uses Supabase as a vector database to store document embeddings and enable semantic search. This guide will help you set up Supabase for production use.

## Step 1: Create Supabase Project

### 1.1 Sign up for Supabase
1. Go to [https://supabase.com](https://supabase.com)
2. Sign up for a free account or log in
3. Click "New Project"

### 1.2 Create New Project
1. Choose your organization
2. Enter project name: `rag-agent-production`
3. Enter database password (save this securely!)
4. Choose region closest to your users
5. Click "Create new project"

### 1.3 Wait for Setup
- Project creation takes 2-3 minutes
- Note down your project URL: `https://your-project-id.supabase.co`

## Step 2: Enable Vector Extension

### 2.1 Enable pgvector Extension
1. Go to your Supabase dashboard
2. Navigate to "SQL Editor"
3. Run this SQL command:

```sql
-- Enable the pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;
```

### 2.2 Verify Installation
```sql
-- Check if pgvector is enabled
SELECT * FROM pg_extension WHERE extname = 'vector';
```

## Step 3: Create Database Schema

### 3.1 Create Main Table
```sql
-- Create the main documentation table
CREATE TABLE documentacion_regulatoria (
    id BIGSERIAL PRIMARY KEY,
    url TEXT NOT NULL,
    chunk_number INTEGER NOT NULL,
    title TEXT,
    summary TEXT,
    content TEXT NOT NULL,
    metadata JSONB DEFAULT '{}',
    embedding vector(1536),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
```

### 3.2 Create Indexes
```sql
-- Create indexes for performance
CREATE INDEX idx_documentacion_url ON documentacion_regulatoria(url);
CREATE INDEX idx_documentacion_embedding ON documentacion_regulatoria 
    USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
CREATE INDEX idx_documentacion_metadata ON documentacion_regulatoria 
    USING gin (metadata);
```

### 3.3 Create RPC Functions
```sql
-- Function for semantic search
CREATE OR REPLACE FUNCTION match_pd_mex(
    query_embedding vector(1536),
    match_threshold float DEFAULT 0.7,
    match_count int DEFAULT 10
)
RETURNS TABLE (
    id bigint,
    url text,
    chunk_number integer,
    title text,
    summary text,
    content text,
    metadata jsonb,
    similarity float
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        dr.id,
        dr.url,
        dr.chunk_number,
        dr.title,
        dr.summary,
        dr.content,
        dr.metadata,
        1 - (dr.embedding <=> query_embedding) AS similarity
    FROM documentacion_regulatoria dr
    WHERE 1 - (dr.embedding <=> query_embedding) > match_threshold
    ORDER BY dr.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;

-- Function for cluster-based search
CREATE OR REPLACE FUNCTION match_pd_mex_by_cluster(
    query_embedding vector(1536),
    cluster_filter text DEFAULT NULL,
    match_threshold float DEFAULT 0.7,
    match_count int DEFAULT 10
)
RETURNS TABLE (
    id bigint,
    url text,
    chunk_number integer,
    title text,
    summary text,
    content text,
    metadata jsonb,
    similarity float
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        dr.id,
        dr.url,
        dr.chunk_number,
        dr.title,
        dr.summary,
        dr.content,
        dr.metadata,
        1 - (dr.embedding <=> query_embedding) AS similarity
    FROM documentacion_regulatoria dr
    WHERE 
        (cluster_filter IS NULL OR dr.metadata->>'cluster' = cluster_filter)
        AND 1 - (dr.embedding <=> query_embedding) > match_threshold
    ORDER BY dr.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;
```

## Step 4: Configure Row Level Security (RLS)

### 4.1 Enable RLS
```sql
-- Enable RLS on the table
ALTER TABLE documentacion_regulatoria ENABLE ROW LEVEL SECURITY;
```

### 4.2 Create Policies
```sql
-- Policy for service role (full access)
CREATE POLICY "Service role can manage all documents" ON documentacion_regulatoria
    FOR ALL USING (auth.role() = 'service_role');

-- Policy for authenticated users (read access)
CREATE POLICY "Authenticated users can read documents" ON documentacion_regulatoria
    FOR SELECT USING (auth.role() = 'authenticated');

-- Policy for anon users (limited read access)
CREATE POLICY "Anonymous users can search documents" ON documentacion_regulatoria
    FOR SELECT USING (auth.role() = 'anon');
```

## Step 5: Get API Keys

### 5.1 Navigate to API Settings
1. Go to your Supabase dashboard
2. Navigate to "Settings" → "API"
3. Copy the following keys:

### 5.2 Keys to Copy
- **Project URL**: `https://your-project-id.supabase.co`
- **Anon Key**: `eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...` (for client-side)
- **Service Role Key**: `eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...` (for server-side)

⚠️ **Important**: Keep your Service Role key secure - it has admin access!

## Step 6: Configure Environment Variables

### 6.1 Update .env.production
```env
# Database Configuration
SUPABASE_URL=https://your-project-id.supabase.co
SUPABASE_KEY=your-anon-key
SUPABASE_SERVICE_KEY=your-service-role-key
```

### 6.2 Test Connection
```python
# Test script to verify connection
import os
from supabase import create_client, Client

url = os.getenv("SUPABASE_URL")
key = os.getenv("SUPABASE_KEY")
supabase: Client = create_client(url, key)

# Test query
result = supabase.table("documentacion_regulatoria").select("*").limit(1).execute()
print("Connection successful!" if result.data is not None else "Connection failed!")
```

## Step 7: Production Optimization

### 7.1 Database Performance
```sql
-- Optimize for vector operations
ALTER SYSTEM SET shared_preload_libraries = 'vector';
ALTER SYSTEM SET max_connections = 200;
ALTER SYSTEM SET shared_buffers = '256MB';
```

### 7.2 Monitoring
1. Enable database insights in Supabase dashboard
2. Set up alerts for:
   - High CPU usage
   - Memory usage
   - Connection count
   - Query performance

### 7.3 Backup Strategy
1. Enable Point-in-Time Recovery (PITR)
2. Set up automated backups
3. Test backup restoration process

## Step 8: Security Best Practices

### 8.1 Database Security
- Use strong passwords
- Enable 2FA on Supabase account
- Regularly rotate API keys
- Monitor access logs

### 8.2 Network Security
- Use SSL/TLS connections only
- Implement proper firewall rules
- Consider VPN for admin access

### 8.3 Data Security
- Encrypt sensitive data at application level
- Implement proper access controls
- Regular security audits

## Troubleshooting

### Common Issues

#### 1. Vector extension not found
```sql
-- Check available extensions
SELECT * FROM pg_available_extensions WHERE name = 'vector';

-- Install if needed
CREATE EXTENSION vector;
```

#### 2. RPC function errors
```sql
-- Check function exists
SELECT routine_name FROM information_schema.routines 
WHERE routine_name = 'match_pd_mex';

-- Recreate if needed
DROP FUNCTION IF EXISTS match_pd_mex;
-- Then recreate with the SQL above
```

#### 3. Performance issues
```sql
-- Check table size
SELECT schemaname, tablename, 
       pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) as size
FROM pg_tables WHERE tablename = 'documentacion_regulatoria';

-- Analyze query performance
EXPLAIN ANALYZE SELECT * FROM documentacion_regulatoria LIMIT 10;
```

## Support Resources

- [Supabase Documentation](https://supabase.com/docs)
- [pgvector Documentation](https://github.com/pgvector/pgvector)
- [Supabase Community](https://github.com/supabase/supabase/discussions)
- [RAG Agent Issues](https://github.com/your-repo/issues)

## Next Steps

1. ✅ Complete Supabase setup
2. ✅ Test database connection
3. ✅ Configure environment variables
4. ✅ Set up document ingestion pipeline
5. ✅ Test semantic search functionality
6. ✅ Monitor performance and optimize
'''
        
        guide_file = Path("SUPABASE_SETUP_GUIDE.md")
        with open(guide_file, 'w') as f:
            f.write(guide_content)
        
        logger.info(f"✅ Created {guide_file}")
        return guide_file
    
    def generate_sql_setup_script(self):
        """Generate SQL setup script"""
        logger.info("📝 Generating SQL setup script...")
        
        sql_content = '''-- RAG Agent Supabase Setup Script
-- Run this script in your Supabase SQL Editor

-- Step 1: Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- Step 2: Create main table
CREATE TABLE IF NOT EXISTS documentacion_regulatoria (
    id BIGSERIAL PRIMARY KEY,
    url TEXT NOT NULL,
    chunk_number INTEGER NOT NULL,
    title TEXT,
    summary TEXT,
    content TEXT NOT NULL,
    metadata JSONB DEFAULT '{}',
    embedding vector(1536),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Step 3: Create indexes
CREATE INDEX IF NOT EXISTS idx_documentacion_url ON documentacion_regulatoria(url);
CREATE INDEX IF NOT EXISTS idx_documentacion_embedding ON documentacion_regulatoria 
    USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
CREATE INDEX IF NOT EXISTS idx_documentacion_metadata ON documentacion_regulatoria 
    USING gin (metadata);

-- Step 4: Create RPC functions
CREATE OR REPLACE FUNCTION match_pd_mex(
    query_embedding vector(1536),
    match_threshold float DEFAULT 0.7,
    match_count int DEFAULT 10
)
RETURNS TABLE (
    id bigint,
    url text,
    chunk_number integer,
    title text,
    summary text,
    content text,
    metadata jsonb,
    similarity float
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        dr.id,
        dr.url,
        dr.chunk_number,
        dr.title,
        dr.summary,
        dr.content,
        dr.metadata,
        1 - (dr.embedding <=> query_embedding) AS similarity
    FROM documentacion_regulatoria dr
    WHERE 1 - (dr.embedding <=> query_embedding) > match_threshold
    ORDER BY dr.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;

CREATE OR REPLACE FUNCTION match_pd_mex_by_cluster(
    query_embedding vector(1536),
    cluster_filter text DEFAULT NULL,
    match_threshold float DEFAULT 0.7,
    match_count int DEFAULT 10
)
RETURNS TABLE (
    id bigint,
    url text,
    chunk_number integer,
    title text,
    summary text,
    content text,
    metadata jsonb,
    similarity float
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        dr.id,
        dr.url,
        dr.chunk_number,
        dr.title,
        dr.summary,
        dr.content,
        dr.metadata,
        1 - (dr.embedding <=> query_embedding) AS similarity
    FROM documentacion_regulatoria dr
    WHERE 
        (cluster_filter IS NULL OR dr.metadata->>'cluster' = cluster_filter)
        AND 1 - (dr.embedding <=> query_embedding) > match_threshold
    ORDER BY dr.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;

-- Step 5: Enable RLS
ALTER TABLE documentacion_regulatoria ENABLE ROW LEVEL SECURITY;

-- Step 6: Create policies
CREATE POLICY "Service role can manage all documents" ON documentacion_regulatoria
    FOR ALL USING (auth.role() = 'service_role');

CREATE POLICY "Authenticated users can read documents" ON documentacion_regulatoria
    FOR SELECT USING (auth.role() = 'authenticated');

CREATE POLICY "Anonymous users can search documents" ON documentacion_regulatoria
    FOR SELECT USING (auth.role() = 'anon');

-- Step 7: Create updated_at trigger
CREATE OR REPLACE FUNCTION trigger_set_timestamp()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER set_timestamp
    BEFORE UPDATE ON documentacion_regulatoria
    FOR EACH ROW
    EXECUTE PROCEDURE trigger_set_timestamp();

-- Verification queries
SELECT 'Extension pgvector installed' as status WHERE EXISTS (
    SELECT 1 FROM pg_extension WHERE extname = 'vector'
);

SELECT 'Table documentacion_regulatoria created' as status WHERE EXISTS (
    SELECT 1 FROM information_schema.tables 
    WHERE table_name = 'documentacion_regulatoria'
);

SELECT 'RPC functions created' as status WHERE EXISTS (
    SELECT 1 FROM information_schema.routines 
    WHERE routine_name IN ('match_pd_mex', 'match_pd_mex_by_cluster')
);
'''
        
        sql_file = Path("supabase_setup.sql")
        with open(sql_file, 'w') as f:
            f.write(sql_content)
        
        logger.info(f"✅ Created {sql_file}")
        return sql_file
    
    def interactive_supabase_setup(self):
        """Interactive Supabase setup"""
        logger.info("🗄️  Starting interactive Supabase setup...")
        
        print("\\n" + "="*60)
        print("   RAG AGENT V2 - SUPABASE SETUP")
        print("="*60)
        print("\\nSupabase provides the vector database for document storage and semantic search.\\n")
        
        # Generate setup files
        guide_file = self.generate_supabase_setup_guide()
        sql_file = self.generate_sql_setup_script()
        
        print(f"📖 Setup guide created: {guide_file}")
        print(f"📝 SQL script created: {sql_file}")
        
        print("\\n🔧 Supabase Setup Steps:")
        print("   1. Create Supabase project")
        print("   2. Run SQL setup script")
        print("   3. Configure environment variables")
        print("   4. Test connection")
        
        # Check if user has Supabase credentials
        has_project = input("\\nDo you already have a Supabase project? (y/n): ").lower().strip()
        
        if has_project == 'y':
            return self.configure_existing_supabase()
        else:
            return self.guide_new_supabase_setup()
    
    def configure_existing_supabase(self):
        """Configure existing Supabase project"""
        logger.info("⚙️  Configuring existing Supabase project...")
        
        print("\\n⚙️  Existing Supabase Configuration")
        print("Please provide your Supabase project details:")
        
        # Get Supabase credentials
        supabase_url = input("Supabase URL (https://your-project.supabase.co): ").strip()
        if not supabase_url:
            print("❌ Supabase URL is required")
            return False
        
        if not supabase_url.startswith('https://'):
            supabase_url = f"https://{supabase_url}"
        
        supabase_key = input("Supabase Anon Key: ").strip()
        if not supabase_key:
            print("❌ Supabase Anon Key is required")
            return False
        
        supabase_service_key = input("Supabase Service Role Key: ").strip()
        if not supabase_service_key:
            print("❌ Supabase Service Role Key is required")
            return False
        
        # Test connection (basic validation)
        if self.validate_supabase_credentials(supabase_url, supabase_key, supabase_service_key):
            return self.update_environment_config(supabase_url, supabase_key, supabase_service_key)
        else:
            print("❌ Failed to validate Supabase credentials")
            return False
    
    def guide_new_supabase_setup(self):
        """Guide user through new Supabase setup"""
        logger.info("🆕 Guiding new Supabase setup...")
        
        print("\\n🆕 New Supabase Project Setup")
        print("\\nPlease follow these steps:")
        print("\\n1. 🌐 Go to https://supabase.com and create an account")
        print("2. 📝 Create a new project (name: rag-agent-production)")
        print("3. 📍 Choose a region close to your users")
        print("4. 🔒 Set a strong database password")
        print("5. ⏳ Wait for project creation (2-3 minutes)")
        print("\\n6. 🔧 In your Supabase dashboard:")
        print("   - Go to SQL Editor")
        print("   - Run the SQL script: supabase_setup.sql")
        print("   - Go to Settings → API")
        print("   - Copy your Project URL and API keys")
        
        print("\\n📋 After completing these steps, run this script again to configure the credentials.")
        
        return False
    
    def validate_supabase_credentials(self, url, anon_key, service_key):
        """Validate Supabase credentials"""
        logger.info("✅ Validating Supabase credentials...")
        
        # Basic format validation
        if not url.startswith('https://'):
            logger.error("❌ Supabase URL must start with https://")
            return False
        
        if not url.endswith('.supabase.co'):
            logger.error("❌ Supabase URL must end with .supabase.co")
            return False
        
        if len(anon_key) < 100:
            logger.error("❌ Supabase Anon Key seems too short")
            return False
        
        if len(service_key) < 100:
            logger.error("❌ Supabase Service Role Key seems too short")
            return False
        
        logger.info("✅ Credentials format validation passed")
        return True
    
    def update_environment_config(self, url, anon_key, service_key):
        """Update environment configuration with Supabase credentials"""
        logger.info("📝 Updating environment configuration...")
        
        env_file = Path(".env.production")
        
        if not env_file.exists():
            logger.error("❌ .env.production file not found")
            return False
        
        # Read current configuration
        with open(env_file, 'r') as f:
            lines = f.readlines()
        
        # Update Supabase configuration
        new_lines = []
        database_section = False
        
        for line in lines:
            if line.strip() == "# Database Configuration":
                database_section = True
                new_lines.append(line)
                continue
            
            if database_section and line.strip() == "":
                # End of database section
                database_section = False
                new_lines.append(line)
                continue
            
            if database_section:
                if line.startswith("SUPABASE_URL="):
                    new_lines.append(f"SUPABASE_URL={url}\\n")
                elif line.startswith("SUPABASE_KEY="):
                    new_lines.append(f"SUPABASE_KEY={anon_key}\\n")
                elif line.startswith("SUPABASE_SERVICE_KEY="):
                    new_lines.append(f"SUPABASE_SERVICE_KEY={service_key}\\n")
                else:
                    new_lines.append(line)
            else:
                new_lines.append(line)
        
        # Write updated configuration
        with open(env_file, 'w') as f:
            f.writelines(new_lines)
        
        logger.info("✅ Environment configuration updated")
        return True
    
    def run_setup(self):
        """Run Supabase setup"""
        try:
            success = self.interactive_supabase_setup()
            
            if success:
                print("\\n" + "="*60)
                print("🎉 SUPABASE SETUP COMPLETED!")
                print("="*60)
                print("\\n✅ Supabase credentials configured")
                print("✅ Environment variables updated")
                print("✅ SQL setup script created")
                print("✅ Documentation generated")
                print("\\n📋 Next steps:")
                print("   1. Verify database schema is created")
                print("   2. Test vector search functionality")
                print("   3. Configure OpenAI API")
                print("   4. Run integration tests")
            else:
                print("\\n" + "="*60)
                print("⚠️  SUPABASE SETUP INCOMPLETE")
                print("="*60)
                print("\\n📋 Please complete Supabase setup and run this script again.")
                print("📖 Refer to SUPABASE_SETUP_GUIDE.md for detailed instructions.")
            
            return success
            
        except KeyboardInterrupt:
            print("\\n\\n❌ Setup interrupted by user")
            return False
        except Exception as e:
            logger.error(f"Unexpected error during Supabase setup: {e}")
            return False

def main():
    """Main Supabase setup function"""
    setup = SupabaseSetup()
    success = setup.run_setup()
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())