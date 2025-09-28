#!/usr/bin/env python3
"""
KickCAT Master Script

This script provides utilities for building and running KickCAT master applications.
"""

import subprocess
import sys
import time
import argparse
import os
from pathlib import Path


def build_master():
    """Build the master application."""
    print("🔨 Building KickCAT master application...")
    
    build_dir = "build"
    if not Path(build_dir).exists():
        print(f"ERROR: Build directory '{build_dir}' not found!")
        print("Please run CMake configuration first.")
        return False
    
    try:
        # Build the master application
        cmd = ["make", "-C", build_dir, "wdc_foot_example"]
        print(f"Running: {' '.join(cmd)}")
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            print("✅ Build completed successfully!")
            return True
        else:
            print("❌ Build failed!")
            print("STDOUT:", result.stdout)
            print("STDERR:", result.stderr)
            return False
            
    except Exception as e:
        print(f"ERROR: Build failed with exception: {e}")
        return False


def find_wdc_foot_example():
    """Find the wdc_foot_example executable."""
    possible_paths = [
        "build/examples/master/wdc_foot/wdc_foot_example",
        "../build/examples/master/wdc_foot/wdc_foot_example",
        "./wdc_foot_example"
    ]
    
    for path in possible_paths:
        if Path(path).exists():
            return path
    
    return None


def run_master(interface, timeout=None):
    """Run the KickCAT master with the specified interface."""
    executable = find_wdc_foot_example()
    if not executable:
        print("ERROR: wdc_foot_example executable not found!")
        print("Please build the project first with: uv run ./scripts/master.py build")
        return False
    
    print(f"Found wdc_foot_example, using it")
    print(f"Running master with sudo (single connection, no redundancy)...")
    
    cmd = ["sudo", executable, interface]
    print(f"Running: {' '.join(cmd)}")
    
    try:
        if timeout:
            result = subprocess.run(cmd, timeout=timeout, capture_output=False)
        else:
            result = subprocess.run(cmd, capture_output=False)
        
        return result.returncode == 0
    
    except subprocess.TimeoutExpired:
        print(f"Master execution timed out after {timeout} seconds")
        return False
    except KeyboardInterrupt:
        print("\nMaster execution interrupted by user")
        return False
    except Exception as e:
        print(f"Error running master: {e}")
        return False


def main():
    """Main function."""
    # Simple argument parsing
    if len(sys.argv) == 1:
        print("Usage:")
        print("  uv run ./scripts/master.py <interface>          # build and run")
        print("  uv run ./scripts/master.py build                # build only")
        print("  uv run ./scripts/master.py run <interface>      # run only")
        sys.exit(1)
    
    command = sys.argv[1]
    
    if command == 'build':
        success = build_master()
        sys.exit(0 if success else 1)
    
    elif command == 'run':
        if len(sys.argv) < 3:
            print("ERROR: Interface name is required for run command!")
            print("Usage: uv run ./scripts/master.py run <interface>")
            sys.exit(1)
        
        interface = sys.argv[2]
        verbose = '--verbose' in sys.argv or '-v' in sys.argv
        
        if verbose:
            print(f"Interface: {interface}")
        
        success = run_master(interface)
        
        if success:
            print("Master execution completed successfully")
            sys.exit(0)
        else:
            print("Master execution failed")
            sys.exit(1)
    
    elif command in ['--help', '-h']:
        print("KickCAT Master Script")
        print("")
        print("Usage:")
        print("  uv run ./scripts/master.py <interface>          # build and run")
        print("  uv run ./scripts/master.py build                # build only")
        print("  uv run ./scripts/master.py run <interface>      # run only")
        print("")
        print("Options:")
        print("  --verbose, -v    Verbose output")
        print("  --help, -h       Show this help message")
        sys.exit(0)
    
    else:
        # Default behavior: treat first argument as interface for build+run
        interface = command
        verbose = '--verbose' in sys.argv or '-v' in sys.argv
        
        print("🚀 Running full master workflow: build → run")
        print("=" * 60)
        
        # Step 1: Build
        print("Step 1/2: Building...")
        if not build_master():
            print("❌ Build failed, stopping workflow")
            sys.exit(1)
        
        print("\n" + "=" * 60)
        
        # Step 2: Run
        print("Step 2/2: Running master...")
        if verbose:
            print(f"Interface: {interface}")
        
        success = run_master(interface)
        
        if success:
            print("Master execution completed successfully")
            sys.exit(0)
        else:
            print("Master execution failed")
            sys.exit(1)


if __name__ == "__main__":
    main()