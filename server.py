"""
Flask Server with SocketIO
Handles Web UI, WebSocket connections, and API endpoints.
"""
import logging
import socket
import threading
import requests
from flask import Flask, render_template, request, jsonify, redirect, url_for, session, Response, stream_with_context
from flask_socketio import SocketIO, emit, join_room

import config
import app_secrets # Import for direct cookie access if needed
from auth import get_auth_manager
from task_manager import get_task_manager

# Configure logging
logging.basicConfig(
    level=getattr(logging, config.LOG_CONFIG["level"]),
    format=config.LOG_CONFIG["format"],
    datefmt=config.LOG_CONFIG.get("datefmt", "%H:%M:%S")
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.config['SECRET_KEY'] = config.SECRET_KEY
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='eventlet')

# Initialize managers
auth_manager = get_auth_manager()

def get_all_local_ips():
    """
    Get all available local network IP addresses with priority ordering.
    Returns list of tuples (ip, description) sorted by priority.
    """
    ips = []
    
    # Try to find all available IPs
    try:
        host_name = socket.gethostname()
        all_ips = socket.gethostbyname_ex(host_name)[2]
        
        # Remove duplicates and filter out localhost
        unique_ips = list(set([ip for ip in all_ips if not ip.startswith("127.")]))
        
        # Categorize and prioritize
        priority_ips = []
        secondary_ips = []
        other_ips = []
        
        for ip in unique_ips:
            if ip.startswith("192.168."):
                priority_ips.append((ip, "192.168.x.x (Recommended)"))
            elif ip.startswith("10."):
                secondary_ips.append((ip, "10.x.x.x Network"))
            elif ip.startswith("172."):
                secondary_ips.append((ip, "172.16-31.x.x Network"))
            else:
                other_ips.append((ip, f"Other Network ({ip})"))
        
        # Combine with priority ordering
        ips = priority_ips + secondary_ips + other_ips
        
        # Always add localhost as fallback
        ips.append(("127.0.0.1", "Localhost (this device only)"))
        
        return ips
    except Exception as e:
        logger.error(f"Error getting IPs: {e}")
        return [("127.0.0.1", "Localhost (fallback)")]

def get_local_ip():
    """
    Get the best guess local network IP address.
    Maintains backward compatibility.
    """
    all_ips = get_all_local_ips()
    return all_ips[0][0] if all_ips else "127.0.0.1"

def task_status_callback(event_type, data):
    """Callback for TaskManager to push updates via SocketIO."""
    with app.app_context():
        # Broadcast to all connected clients for now (simplification for local usage)
        socketio.emit(event_type, data)

task_manager = get_task_manager(task_status_callback)

@app.route('/')
def index():
    """
    Landing page. 
    On Desktop (Host): Shows QR code for mobile access with IP selection.
    On Mobile/Remote: Denies access to landing page (security).
    """
    # Security: Ensure request comes from localhost
    remote_addr = request.remote_addr
    # Handle possible proxy headers if needed, but for local deployment remote_addr is usually sufficient
    if remote_addr != '127.0.0.1' and remote_addr != 'localhost':
        # If accessing from remote IP, check if they have a valid token to redirect to app
        # or just show 403 Forbidden to prevent unauthorized QR generation
        token = request.args.get('token')
        if token and auth_manager.validate_token(token):
             return redirect(url_for('mobile_app', token=token))
        
        return "Access denied. Landing page is only accessible from the host machine.", 403

    # Get all available IPs
    all_ips = get_all_local_ips()
    default_ip = all_ips[0][0] if all_ips else "127.0.0.1"
    
    # Generate a fresh token for the QR code
    token = auth_manager.create_session("host_generated")
    
    return render_template('landing.html', 
                         all_ips=all_ips, 
                         default_ip=default_ip,
                         token=token,
                         port=config.SERVER_PORT)

@app.route('/api/qr')
def generate_qr():
    """Generate QR code for selected IP. Host machine only."""
    # Security: Ensure request comes from localhost
    remote_addr = request.remote_addr
    if remote_addr != '127.0.0.1' and remote_addr != 'localhost':
        return jsonify({"error": "Access denied"}), 403

    ip = request.args.get('ip', get_local_ip())
    token = request.args.get('token')
    
    if not token:
        return jsonify({"error": "Token required"}), 400
    
    host_url = f"http://{ip}:{config.SERVER_PORT}"
    mobile_url = f"{host_url}/app?token={token}"
    
    qr_image = auth_manager.generate_qr_code(mobile_url)
    
    return jsonify({
        "qr_code": qr_image,
        "mobile_url": mobile_url,
        "ip": ip
    })

@app.route('/api/config/pixiv', methods=['GET'])
def get_pixiv_config():
    """Check if Pixiv cookie is configured. Host only."""
    if request.remote_addr not in ['127.0.0.1', 'localhost']:
        return jsonify({"error": "Access denied"}), 403
        
    has_cookie = False
    if config.PIXIV_CONFIG.get("cookies"):
        for c in config.PIXIV_CONFIG["cookies"]:
            if c["name"] == "PHPSESSID" and c["value"] and c["value"] != "YOUR_PHPSESSID_HERE":
                has_cookie = True
                break
    
    return jsonify({"configured": has_cookie})

@app.route('/api/config/pixiv', methods=['POST'])
def save_pixiv_config():
    """Save Pixiv PHPSESSID to app_secrets.py. Host only."""
    if request.remote_addr not in ['127.0.0.1', 'localhost']:
        return jsonify({"error": "Access denied"}), 403
        
    data = request.json
    phpsessid = data.get('phpsessid')
    
    if not phpsessid:
        return jsonify({"error": "PHPSESSID required"}), 400
        
    # 1. Update memory config
    config.PIXIV_CONFIG["cookies"] = [
        {
            "name": "PHPSESSID",
            "value": phpsessid,
            "domain": ".pixiv.net",
            "path": "/"
        }
    ]
    
    # 2. Persist to file
    try:
        with open('app_secrets.py', 'w', encoding='utf-8') as f:
            f.write('"""\nSecrets configuration for Novel Translator Service.\nThis file is ignored by git.\n"""\n\n')
            f.write(f'# Pixiv Authentication\n')
            f.write(f'# Updated via Web UI\n')
            f.write(f'PIXIV_PHPSESSID = "{phpsessid}"\n')
        return jsonify({"status": "saved"})
    except Exception as e:
        logger.error(f"Failed to save secrets: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/app')
def mobile_app():
    """Main Mobile UI."""
    token = request.args.get('token')
    if not token or not auth_manager.validate_token(token):
        return render_template('error.html', message="Invalid or expired session. Please rescan the QR code."), 403
    
    return render_template('index.html', token=token)

@app.route('/api/proxy')
def image_proxy():
    """Proxy for images to bypass Referer checks (Pixiv)."""
    url = request.args.get('url')
    if not url:
        return "URL required", 400
        
    # Security: Whitelist domains
    allowed_domains = ['pximg.net', 'kemono.cr', 'kemono.su', 'kemono.party']
    from urllib.parse import urlparse
    domain = urlparse(url).netloc
    
    # Loose check for allowed domains
    if not any(d in domain for d in allowed_domains):
        return "Domain not allowed", 403

    # Headers for Pixiv
    headers = {
        "Referer": "https://www.pixiv.net/",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    try:
        resp = requests.get(url, headers=headers, stream=True, timeout=10)
        excluded_headers = ['content-encoding', 'content-length', 'transfer-encoding', 'connection']
        headers = [(name, value) for (name, value) in resp.raw.headers.items()
                   if name.lower() not in excluded_headers]
        
        return Response(stream_with_context(resp.iter_content(chunk_size=4096)),
                        status=resp.status_code,
                        headers=headers)
    except Exception as e:
        logger.error(f"Proxy error: {e}")
        return str(e), 500

@app.route('/api/tasks', methods=['GET'])
def get_tasks():
    token = request.headers.get('Authorization')
    if not token or not auth_manager.validate_token(token):
        return jsonify({"error": "Unauthorized"}), 401
    
    tasks = task_manager.get_all_tasks()
    return jsonify(tasks)

@app.route('/api/tasks', methods=['POST'])
def create_task():
    token = request.headers.get('Authorization')
    if not token or not auth_manager.validate_token(token):
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.json
    url = data.get('url') if data else None
    if not url:
        return jsonify({"error": "URL required"}), 400
        
    task_id = task_manager.create_task(url)
    return jsonify({"id": task_id, "status": "pending"})

@app.route('/api/tasks/<task_id>', methods=['GET'])
def get_task_detail(task_id):
    token = request.headers.get('Authorization')
    if not token or not auth_manager.validate_token(token):
        return jsonify({"error": "Unauthorized"}), 401
    
    task = task_manager.get_task(task_id)
    if not task:
        return jsonify({"error": "Not found"}), 404
        
    return jsonify(task)

@app.route('/api/tasks/<task_id>/resume', methods=['POST'])
def resume_task(task_id):
    token = request.headers.get('Authorization')
    if not token or not auth_manager.validate_token(token):
        return jsonify({"error": "Unauthorized"}), 401
    
    task_manager.resume_task(task_id)
    return jsonify({"status": "resumed"})

@app.route('/api/tasks/<task_id>/retry_extract', methods=['POST'])
def retry_extract(task_id):
    token = request.headers.get('Authorization')
    if not token or not auth_manager.validate_token(token):
        return jsonify({"error": "Unauthorized"}), 401
    
    task_manager.retry_extraction(task_id)
    return jsonify({"status": "retrying_extraction"})

@app.route('/api/tasks/<task_id>/retry_translate', methods=['POST'])
def retry_translate(task_id):
    token = request.headers.get('Authorization')
    if not token or not auth_manager.validate_token(token):
        return jsonify({"error": "Unauthorized"}), 401
    
    task_manager.retry_translation(task_id)
    return jsonify({"status": "retrying_translation"})

@app.route('/api/tasks/<task_id>', methods=['DELETE'])
def delete_task(task_id):
    token = request.headers.get('Authorization')
    if not token or not auth_manager.validate_token(token):
        return jsonify({"error": "Unauthorized"}), 401
    
    task_manager.delete_task(task_id)
    return jsonify({"status": "deleted"})

@socketio.on('connect')
def handle_connect():
    token = request.args.get('token')
    if token and auth_manager.validate_token(token):
        join_room('authenticated')
        emit('connection_response', {'status': 'connected'})
    else:
        return False  # Reject connection

if __name__ == '__main__':
    logger.info(f"Starting server on {config.SERVER_HOST}:{config.SERVER_PORT}")
    socketio.run(app, host=config.SERVER_HOST, port=config.SERVER_PORT, debug=True)
