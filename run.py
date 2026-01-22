import sys
import ctypes
import threading
import time
import signal
import os
import argparse
import webbrowser
from server import app, socketio
import config
from translator import initialize_translator
from task_manager import get_task_manager

# Windows 防止睡眠常亮设置
class WindowsInhibitor:
    ES_CONTINUOUS = 0x80000000
    ES_SYSTEM_REQUIRED = 0x00000001
    
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def prevent_sleep(self):
        print("Preventing Windows sleep mode (Keep-Alive thread started)...")
        # 初始设置
        ctypes.windll.kernel32.SetThreadExecutionState(
            self.ES_CONTINUOUS | self.ES_SYSTEM_REQUIRED
        )
        
        # 启动守护线程定期刷新状态 (防止某些系统忽略一次性调用)
        self._thread = threading.Thread(target=self._keep_awake_loop, daemon=True)
        self._thread.start()

    def _keep_awake_loop(self):
        while not self._stop_event.is_set():
            # 每 60 秒重置一次计时器
            ctypes.windll.kernel32.SetThreadExecutionState(
                self.ES_CONTINUOUS | self.ES_SYSTEM_REQUIRED
            )
            # Use wait instead of sleep to allow quick exit
            self._stop_event.wait(60)

    def allow_sleep(self):
        print("Allowing Windows sleep mode...")
        self._stop_event.set()
        ctypes.windll.kernel32.SetThreadExecutionState(
            self.ES_CONTINUOUS
        )

def print_ts(msg):
    """Print with timestamp"""
    print(f"[{time.strftime('%H:%M:%S')}] {msg}")

def signal_handler(sig, frame):
    """Handle Ctrl+C properly"""
    print_ts(f"\nReceived signal {sig}. Shutting down gracefully...")
    
    # Stop background workers
    try:
        print_ts("Stopping task manager...")
        tm = get_task_manager()
        tm.stop()
        print_ts("Task manager stopped.")
    except Exception as e:
        print_ts(f"Error stopping task manager: {e}")
        
    if os_inhibitor:
        try:
            print_ts("Resetting sleep settings...")
            os_inhibitor.allow_sleep()
        except Exception as e:
            print_ts(f"Error resetting sleep settings: {e}")
            
    print_ts("Exiting...")
    # Force exit to ensure we don't hang on daemon threads or blocked IO
    os._exit(0)

if __name__ == '__main__':
    # Parse command line arguments
    parser = argparse.ArgumentParser(description='Novel Translator Service')
    parser.add_argument('--llm-port', type=int, default=5001, help='Port of the LLM server (default: 5001)')
    parser.add_argument('--host', type=str, default=config.SERVER_HOST, help=f'Host interface to bind to (default: {config.SERVER_HOST})')
    parser.add_argument('--port', type=int, default=config.SERVER_PORT, help=f'Port to run the web server on (default: {config.SERVER_PORT})')
    parser.add_argument('--headless', action='store_true', help='Run without opening the browser automatically')
    
    # Check for known args to avoid conflict with other potential parsers or if script is imported
    # but here we are in main, so parse_args() is fine.
    args, unknown = parser.parse_known_args()
    
    # Update configuration
    if args.llm_port:
        config.LLM_API_PORT = args.llm_port
        config.LLM_API_URL = f"http://{config.LLM_API_HOST}:{config.LLM_API_PORT}/v1/chat/completions"
        print_ts(f"Configuration: LLM Server set to port {config.LLM_API_PORT}")
        
    if args.host:
        config.SERVER_HOST = args.host
        
    if args.port:
        config.SERVER_PORT = args.port

    # Set up signal handler for proper Ctrl+C handling
    if sys.platform == 'win32':
        # Windows doesn't handle SIGINT properly with Werkzeug/Eventlet
        # Use Windows-specific signal handling
        signal.signal(signal.SIGBREAK, signal_handler)
    else:
        signal.signal(signal.SIGINT, signal_handler)
    
    os_inhibitor = None
    if sys.platform == 'win32':
        os_inhibitor = WindowsInhibitor()
        os_inhibitor.prevent_sleep()

    print_ts(f"Starting Novel Translator Service...")
    print_ts(f"Server will run on {config.SERVER_HOST}:{config.SERVER_PORT}")
    print_ts(f"Press Ctrl+C to stop the server")
    print_ts(f"Ensure your AMD AI Max 395 environment is configured properly.")
    
    # Pre-load the model before starting the server
    print_ts("Initializing translator backend...")
    try:
        initialize_translator()
        print_ts("Translator initialized successfully (connected to external LLM).")
    except Exception as e:
        print_ts(f"Failed to initialize translator: {e}")
        print_ts("Server will start, but translation may fail.")

    try:
        # Start server in a separate thread so main thread can handle signals immediately
        print_ts("Starting web server thread...")
        server_thread = threading.Thread(target=lambda: socketio.run(
            app, 
            host=config.SERVER_HOST, 
            port=config.SERVER_PORT,
            allow_unsafe_werkzeug=True,
            debug=False,
            use_reloader=False
        ), daemon=True)
        server_thread.start()
        
        # Construct and print the landing page URL
        landing_url = f"http://localhost:{config.SERVER_PORT}"
        # If binding to 0.0.0.0, we can guide user to localhost, otherwise use the specific host
        if config.SERVER_HOST == "0.0.0.0":
            display_url = landing_url
        else:
            display_url = f"http://{config.SERVER_HOST}:{config.SERVER_PORT}"
            
        print_ts("-" * 50)
        print_ts(f"🚀 Novel Translator Service is running!")
        print_ts(f"👉 Open this URL in your browser: {display_url}")
        print_ts("-" * 50)
        
        # Open browser if not headless
        if not args.headless:
            print_ts("Opening browser...")
            # Give the server a moment to start
            time.sleep(1)
            webbrowser.open(display_url)
        
        # Main thread loop to catch signals
        print_ts("Main thread waiting for signals...")
        while server_thread.is_alive():
            time.sleep(2)
            
    except (KeyboardInterrupt, SystemExit):
        print_ts("\nShutting down...")
    finally:
        # Stop background workers on exit
        try:
            tm = get_task_manager()
            tm.stop()
        except Exception:
            pass

        if os_inhibitor:
            os_inhibitor.allow_sleep()
        sys.exit(0)
