#!/usr/bin/env python3
"""
KickCAT Slave Script

This script provides utilities for building, flashing, and monitoring KickCAT slave applications.
"""

import serial
import serial.tools.list_ports
import time
import argparse
import sys
import subprocess
import os
from pathlib import Path


def list_serial_ports():
    """List available serial ports."""
    ports = serial.tools.list_ports.comports()
    return [(port.device, port.description, port.hwid) for port in ports]


def monitor_slave_serial(port, baudrate=115200, timeout=10):
    """Monitor slave output via serial port."""
    try:
        print(f"Connecting to {port} at {baudrate} baud...")
        ser = serial.Serial(port, baudrate, timeout=1)
        
        print(f"Monitoring slave output for {timeout} seconds...")
        print("Press Ctrl+C to stop monitoring")
        print("-" * 50)
        
        start_time = time.time()
        
        while True:
            if timeout and (time.time() - start_time) > timeout:
                print(f"\nMonitoring timeout after {timeout} seconds")
                break
                
            if ser.in_waiting > 0:
                line = ser.readline().decode('utf-8', errors='ignore').strip()
                if line:
                    timestamp = time.strftime("%H:%M:%S")
                    print(f"[{timestamp}] {line}")
            
            time.sleep(0.01)  # Small delay to prevent CPU spinning
            
    except serial.SerialException as e:
        print(f"Serial error: {e}")
        return False
    except KeyboardInterrupt:
        print("\nMonitoring stopped by user")
    except Exception as e:
        print(f"Error: {e}")
        return False
    finally:
        if 'ser' in locals() and ser.is_open:
            ser.close()
    
    return True


def build_slave():
    """Build the slave application."""
    print("🔨 Building XMC4800 slave application...")
    
    build_dir = "build_for_xmc"
    if not Path(build_dir).exists():
        print(f"ERROR: Build directory '{build_dir}' not found!")
        print("Please run CMake configuration first.")
        return False
    
    try:
        # Build the slave application
        cmd = ["make", "-C", build_dir, "examples/slave/nuttx/xmc4800/xmc4800_foot"]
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


def kill_jlink_processes():
    """Kill any running J-Link processes that might interfere."""
    try:
        # Find and kill J-Link processes
        result = subprocess.run(["pgrep", "-f", "JLink"], capture_output=True, text=True)
        if result.returncode == 0:
            pids = result.stdout.strip().split('\n')
            for pid in pids:
                if pid.strip():
                    print(f"🔄 Killing existing J-Link process: {pid}")
                    subprocess.run(["kill", "-9", pid], capture_output=True)
            time.sleep(1)  # Give time for processes to die
    except Exception as e:
        print(f"Warning: Could not kill J-Link processes: {e}")




def flash_slave():
    """Flash the slave application to XMC4800."""
    print("📡 Flashing XMC4800 slave application...")
    
    # Find the built executable
    executable_path = "build_for_xmc/examples/slave/nuttx/xmc4800/xmc4800_foot"
    # Check for existing binary file in build directory
    bin_in_build = "build_for_xmc/xmc4800_foot.bin"
    
    if not Path(executable_path).exists():
        print(f"ERROR: Executable not found at {executable_path}")
        print("Please build the application first with: uv run ./scripts/slave.py build")
        return False
    
    try:
        # Kill any existing J-Link processes first
        kill_jlink_processes()
        
        print("Looking for J-Link flasher...")
        
        # Check if Segger J-Link is available by checking if executable exists
        jlink_cmd = None
        for cmd in ["JLinkExe"]:  # Focus on JLinkExe only
            try:
                # Just check if the command exists using 'which'
                result = subprocess.run(["which", cmd], capture_output=True, timeout=2)
                if result.returncode == 0:
                    jlink_cmd = cmd
                    print(f"✅ Found J-Link: {jlink_cmd}")
                    break
            except (subprocess.TimeoutExpired, FileNotFoundError) as e:
                print(f"⚠️  {cmd} not found: {e}")
                continue
        
        if jlink_cmd:
            print("📡 Flashing with J-Link...")
            
            # Check for existing binary file first
            if Path(bin_in_build).exists():
                print(f"✅ Using existing binary file: {bin_in_build}")
                flash_file = bin_in_build
            else:
                # Check if we need to convert ELF to binary
                bin_path = executable_path + ".bin"
                if not Path(bin_path).exists():
                    print("🔄 Converting ELF to binary format...")
                    try:
                        # Try to create binary file using objcopy
                        objcopy_cmd = None
                        for cmd in ["arm-none-eabi-objcopy", "objcopy"]:
                            try:
                                result = subprocess.run(["which", cmd], capture_output=True, timeout=2)
                                if result.returncode == 0:
                                    objcopy_cmd = cmd
                                    break
                            except:
                                continue
                        
                        if objcopy_cmd:
                            result = subprocess.run([
                                objcopy_cmd, "-O", "binary", 
                                executable_path, bin_path
                            ], capture_output=True, text=True, timeout=10)
                            
                            if result.returncode == 0:
                                print(f"✅ Binary file created: {bin_path}")
                                flash_file = bin_path
                            else:
                                print("⚠️  Binary conversion failed, using ELF file")
                                flash_file = executable_path
                        else:
                            print("⚠️  objcopy not found, using ELF file")
                            flash_file = executable_path
                    except Exception as e:
                        print(f"⚠️  Binary conversion failed: {e}")
                        flash_file = executable_path
                else:
                    print(f"✅ Using existing binary file: {bin_path}")
                    flash_file = bin_path
            
            # Create J-Link script - try different approaches for ELF files
            if flash_file.endswith('.bin'):
                # For binary files, specify the load address
                jlink_script = f"""loadfile {flash_file} 0x08000000
reset
quit
"""
            else:
                # For ELF files, try using loadfile without address (auto-detect)
                # or use alternative commands
                jlink_script = f"""loadfile {flash_file}
reset
quit
"""
            
            script_file = Path("flash_script.jlink")
            script_file.write_text(jlink_script)
            
            try:
                # Use the same command format as the provided script
                print("Executing J-Link command...")
                cmd = [
                    jlink_cmd,
                    "-device", "XMC4800-2048",
                    "-nogui", "1",
                    "-if", "swd", 
                    "-speed", "4000kHz",
                    "-commandfile", str(script_file)
                ]
                print(f"Running: {' '.join(cmd)}")
                
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                
                print("J-Link output:")
                print("STDOUT:", result.stdout)
                if result.stderr:
                    print("STDERR:", result.stderr)
                
                # Check for success indicators in output
                if (result.returncode == 0 or "O.K." in result.stdout or 
                    "Downloading file" in result.stdout):
                    print("✅ Flashing completed successfully!")
                    return True
                else:
                    print("❌ Flashing may have failed!")
                    print(f"Exit code: {result.returncode}")
                    return False
                    
            except subprocess.TimeoutExpired:
                print("❌ J-Link command timed out!")
                print("This might indicate a hardware connection issue.")
                return False
            finally:
                # Clean up script file
                if script_file.exists():
                    script_file.unlink()
        else:
            print("❌ Segger J-Link not found!")
            print("")
            print("📋 To use flashing, please install Segger J-Link Software:")
            print("")
            print("🔧 Installation Steps:")
            print("   1. Download J-Link Software Package from:")
            print("      https://www.segger.com/downloads/jlink/")
            print("")
            print("   2. Install the package for your system:")
            print("      - Linux: Download .deb/.rpm and install")
            print("      - Windows: Download .exe installer")
            print("      - macOS: Download .pkg installer")
            print("")
            print("   3. After installation, JLinkExe will be available")
            print("      Then retry: uv run ./scripts/slave.py flash")
            print("")
            print("📍 Target Information:")
            print(f"   Device: XMC4800-2048")
            print(f"   Interface: SWD")
            print(f"   Executable: {executable_path}")
            print(f"   Flash Address: 0x08000000")
            print("")
            print("💡 Alternative: Use DAVE IDE to manually flash the executable")
            
            return False
            
    except Exception as e:
        print(f"ERROR: Flashing failed with exception: {e}")
        return False


def find_slave_port():
    """Find the most likely slave serial port."""
    ports = list_serial_ports()
    
    # Look for J-Link CDC port first
    for device, description, hwid in ports:
        if "J-Link" in description and "CDC" in description:
            return device
    
    # Look for ACM ports
    for device, description, hwid in ports:
        if "/dev/ttyACM" in device:
            return device
    
    # Look for USB serial ports
    for device, description, hwid in ports:
        if "USB" in description.upper():
            return device
    
    return None


def log_slave(port=None, baudrate=115200, timeout=None):
    """Monitor slave output via serial port."""
    if not port:
        port = find_slave_port()
        if not port:
            print("❌ No suitable serial port found!")
            print("Available ports:")
            ports = list_serial_ports()
            for device, description, hwid in ports:
                print(f"  {device}: {description}")
            return False
        else:
            print(f"🔍 Auto-detected serial port: {port}")
    
    return monitor_slave_serial(port, baudrate, timeout)


def main():
    """Main function."""
    parser = argparse.ArgumentParser(description="KickCAT Slave Script")
    
    # Add subcommands
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Build command
    build_parser = subparsers.add_parser('build', help='Build the slave application')
    build_parser.add_argument("--verbose", "-v", action="store_true", help="Verbose output")
    
    # Flash command
    flash_parser = subparsers.add_parser('flash', help='Flash the slave application')
    flash_parser.add_argument("--verbose", "-v", action="store_true", help="Verbose output")
    
    # Log command
    log_parser = subparsers.add_parser('log', help='Monitor slave serial output')
    log_parser.add_argument("--port", help="Serial port to monitor (e.g., /dev/ttyACM0)")
    log_parser.add_argument("--baudrate", type=int, default=115200, help="Serial baudrate (default: 115200)")
    log_parser.add_argument("--timeout", type=int, help="Monitoring timeout in seconds")
    log_parser.add_argument("--verbose", "-v", action="store_true", help="Verbose output")
    
    # Legacy options (for backward compatibility)
    parser.add_argument("--list-ports", action="store_true", help="List available serial ports")
    parser.add_argument("--port", help="Serial port to monitor (e.g., /dev/ttyACM0)")
    parser.add_argument("--baudrate", type=int, default=115200, help="Serial baudrate (default: 115200)")
    parser.add_argument("--timeout", type=int, help="Monitoring timeout in seconds")
    parser.add_argument("--verbose", "-v", action="store_true", help="Verbose output")
    
    args = parser.parse_args()
    
    # Handle legacy --list-ports
    if args.list_ports:
        print("Available serial ports:")
        ports = list_serial_ports()
        if ports:
            for device, description, hwid in ports:
                print(f"  {device}: {description}")
                if args.verbose:
                    print(f"    Hardware ID: {hwid}")
        else:
            print("  No serial ports found")
        return
    
    # Handle commands
    if args.command == 'build':
        success = build_slave()
        sys.exit(0 if success else 1)
    
    elif args.command == 'flash':
        success = flash_slave()
        sys.exit(0 if success else 1)
    
    elif args.command == 'log':
        success = log_slave(args.port, args.baudrate, args.timeout)
        sys.exit(0 if success else 1)
    
    elif args.command is None:
        # Default behavior: build, flash, and log
        print("🚀 Running full slave workflow: build → flash → log")
        print("=" * 60)
        
        # Step 1: Build
        print("Step 1/3: Building...")
        if not build_slave():
            print("❌ Build failed, stopping workflow")
            sys.exit(1)
        
        print("\n" + "=" * 60)
        
        # Step 2: Flash
        print("Step 2/3: Flashing...")
        flash_result = flash_slave()
        if not flash_result:
            print("⚠️  Flashing failed, but continuing to log monitoring...")
            print("   (You may need to flash manually)")
        else:
            print("✅ Flashing completed successfully!")
        
        print("\n" + "=" * 60)
        
        # Step 3: Log
        print("Step 3/3: Starting log monitoring...")
        print("Press Ctrl+C to stop monitoring")
        time.sleep(2)  # Give time for device to restart
        
        success = log_slave(args.port, args.baudrate, args.timeout)
        sys.exit(0 if success else 1)
    
    # Legacy behavior for --port
    elif args.port:
        success = monitor_slave_serial(args.port, args.baudrate, args.timeout)
        sys.exit(0 if success else 1)
    
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()