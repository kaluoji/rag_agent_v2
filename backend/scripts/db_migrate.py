#!/usr/bin/env python3
"""
Database migration management script for RAG Agent v2
Provides commands for managing database migrations in development and production
"""
import os
import sys
import subprocess
import argparse
from pathlib import Path

# Add parent directory to path to import app modules
current_dir = Path(__file__).parent
backend_dir = current_dir.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))


def run_command(cmd, cwd=None):
    """Run a command and return the result"""
    if cwd is None:
        cwd = backend_dir
    
    print(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    
    if result.returncode != 0:
        sys.exit(result.returncode)
    
    return result


def create_migration(message):
    """Create a new migration"""
    cmd = ["alembic", "revision", "--autogenerate", "-m", message]
    run_command(cmd)
    print(f"Migration created: {message}")


def upgrade_database(revision="head"):
    """Upgrade database to a specific revision"""
    cmd = ["alembic", "upgrade", revision]
    run_command(cmd)
    print(f"Database upgraded to: {revision}")


def downgrade_database(revision):
    """Downgrade database to a specific revision"""
    cmd = ["alembic", "downgrade", revision]
    run_command(cmd)
    print(f"Database downgraded to: {revision}")


def show_current_revision():
    """Show current database revision"""
    cmd = ["alembic", "current"]
    result = run_command(cmd)
    return result.stdout.strip()


def show_migration_history():
    """Show migration history"""
    cmd = ["alembic", "history", "--verbose"]
    run_command(cmd)


def stamp_database(revision):
    """Stamp database with a specific revision without running migrations"""
    cmd = ["alembic", "stamp", revision]
    run_command(cmd)
    print(f"Database stamped with revision: {revision}")


def reset_database():
    """Reset database - WARNING: This will drop all data!"""
    response = input("This will DROP ALL DATA in the database. Are you sure? (yes/no): ")
    if response.lower() != 'yes':
        print("Aborted.")
        return
    
    # Downgrade to base (empty database)
    downgrade_database("base")
    # Upgrade to latest
    upgrade_database("head")
    print("Database reset complete.")


def init_database():
    """Initialize database for first-time setup"""
    try:
        # Check if database is already initialized
        current = show_current_revision()
        if current:
            print(f"Database already initialized at revision: {current}")
            return
    except:
        # If alembic current fails, database is not initialized
        pass
    
    # Create initial migration if migrations directory is empty
    migrations_dir = backend_dir / "migrations" / "versions"
    if not migrations_dir.exists() or not list(migrations_dir.glob("*.py")):
        print("No migrations found. Creating initial migration...")
        create_migration("Initial database schema")
    
    # Upgrade to latest
    upgrade_database("head")
    print("Database initialization complete.")


def check_migration_status():
    """Check if database needs migration"""
    try:
        current = show_current_revision()
        cmd = ["alembic", "heads"]
        result = run_command(cmd)
        head = result.stdout.strip()
        
        if current == head:
            print("Database is up to date.")
            return True
        else:
            print(f"Database needs migration. Current: {current}, Head: {head}")
            return False
    except:
        print("Cannot determine migration status. Database may not be initialized.")
        return False


def main():
    parser = argparse.ArgumentParser(description="Database migration management")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Create migration
    create_parser = subparsers.add_parser('create', help='Create a new migration')
    create_parser.add_argument('message', help='Migration message')
    
    # Upgrade database
    upgrade_parser = subparsers.add_parser('upgrade', help='Upgrade database')
    upgrade_parser.add_argument('revision', nargs='?', default='head', help='Target revision (default: head)')
    
    # Downgrade database
    downgrade_parser = subparsers.add_parser('downgrade', help='Downgrade database')
    downgrade_parser.add_argument('revision', help='Target revision')
    
    # Show current revision
    subparsers.add_parser('current', help='Show current revision')
    
    # Show history
    subparsers.add_parser('history', help='Show migration history')
    
    # Stamp database
    stamp_parser = subparsers.add_parser('stamp', help='Stamp database with revision')
    stamp_parser.add_argument('revision', help='Revision to stamp')
    
    # Reset database
    subparsers.add_parser('reset', help='Reset database (WARNING: Drops all data)')
    
    # Initialize database
    subparsers.add_parser('init', help='Initialize database for first-time setup')
    
    # Check status
    subparsers.add_parser('status', help='Check migration status')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    # Change to backend directory
    os.chdir(backend_dir)
    
    try:
        if args.command == 'create':
            create_migration(args.message)
        elif args.command == 'upgrade':
            upgrade_database(args.revision)
        elif args.command == 'downgrade':
            downgrade_database(args.revision)
        elif args.command == 'current':
            current = show_current_revision()
            print(f"Current revision: {current}")
        elif args.command == 'history':
            show_migration_history()
        elif args.command == 'stamp':
            stamp_database(args.revision)
        elif args.command == 'reset':
            reset_database()
        elif args.command == 'init':
            init_database()
        elif args.command == 'status':
            check_migration_status()
    except KeyboardInterrupt:
        print("\nOperation cancelled.")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()