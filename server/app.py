"""
Go2 Animation Online Platform - Main Application

This is the main entry point for the online animation platform.
It combines Flask (for HTTP API and admin interface) with the Viser-based editor.
"""

import json
import logging
import os
import sys
import threading
from datetime import datetime
from pathlib import Path

from flask import Flask, render_template, request, jsonify, session, redirect, url_for, send_file

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from server.config import (
    HOST, API_PORT, VISER_PORT, SESSION_SECRET, 
    DATA_DIR, LOG_FILE
)
from server.auth import check_access_password, check_admin_password
from server.upload_handler import (
    save_animation, list_users, list_user_animations, 
    get_animation, delete_animation, get_statistics, get_npz_file
)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Create Flask app
app = Flask(__name__, 
            template_folder=str(Path(__file__).parent / 'templates'),
            static_folder=str(Path(__file__).parent / 'static'))
app.secret_key = SESSION_SECRET

# ============== User Routes ==============

@app.route('/')
def index():
    """Redirect to login or editor"""
    if session.get('authenticated'):
        return redirect(url_for('editor_redirect'))
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    """User login page"""
    error = None
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        if not username:
            error = "请输入您的名字"
        elif not check_access_password(password):
            error = "密码错误"
        else:
            session['authenticated'] = True
            session['username'] = username
            session['login_time'] = datetime.now().isoformat()
            logger.info(f"User logged in: {username}")
            return redirect(url_for('editor_redirect'))
    
    return render_template('login.html', error=error)


@app.route('/logout')
def logout():
    """User logout"""
    username = session.get('username', 'unknown')
    session.clear()
    logger.info(f"User logged out: {username}")
    return redirect(url_for('login'))


@app.route('/editor')
def editor_redirect():
    """Redirect to Viser editor"""
    if not session.get('authenticated'):
        return redirect(url_for('login'))
    
    # Redirect to Viser server
    return redirect(f'http://{request.host.split(":")[0]}:{VISER_PORT}')


# ============== API Routes ==============

@app.route('/api/upload', methods=['POST'])
def api_upload():
    """API endpoint for uploading animations"""
    # Check authentication
    if not session.get('authenticated'):
        # Also check for token-based auth
        auth_token = request.headers.get('X-Auth-Token')
        username = request.headers.get('X-Username')
        if not auth_token or not check_access_password(auth_token):
            return jsonify({'success': False, 'error': 'Authentication required'}), 401
    else:
        username = session.get('username', 'anonymous')
    
    # Get username from header if provided (for Viser clients)
    if request.headers.get('X-Username'):
        username = request.headers.get('X-Username')
    
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'No JSON data provided'}), 400
        
        animation_name = data.get('name', f'animation_{datetime.now().strftime("%H%M%S")}')
        animation_data = data.get('animation', data)
        
        # If the data itself is the animation (not wrapped)
        if 'keyframes' in data and 'animation' not in data:
            animation_data = data
        
        success, message, filepath = save_animation(
            username=username,
            animation_name=animation_name,
            animation_data=animation_data,
            metadata={'source': 'web_upload'}
        )
        
        if success:
            logger.info(f"Animation uploaded: {username}/{animation_name}")
            return jsonify({
                'success': True,
                'message': message,
                'filepath': filepath
            })
        else:
            return jsonify({'success': False, 'error': message}), 400
            
    except json.JSONDecodeError:
        return jsonify({'success': False, 'error': 'Invalid JSON'}), 400
    except Exception as e:
        logger.error(f"Upload error: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/user/info')
def api_user_info():
    """Get current user info"""
    if not session.get('authenticated'):
        return jsonify({'authenticated': False})
    
    return jsonify({
        'authenticated': True,
        'username': session.get('username'),
        'login_time': session.get('login_time')
    })


# ============== Admin Routes ==============

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    """Admin login page"""
    error = None
    if request.method == 'POST':
        password = request.form.get('password', '')
        if check_admin_password(password):
            session['is_admin'] = True
            logger.info("Admin logged in")
            return redirect(url_for('admin_dashboard'))
        else:
            error = "密码错误"
    
    return render_template('admin_login.html', error=error)


@app.route('/admin/logout')
def admin_logout():
    """Admin logout"""
    session.pop('is_admin', None)
    return redirect(url_for('admin_login'))


@app.route('/admin')
def admin_dashboard():
    """Admin dashboard"""
    if not session.get('is_admin'):
        return redirect(url_for('admin_login'))
    
    stats = get_statistics()
    return render_template('admin.html', stats=stats)


@app.route('/admin/user/<username>')
def admin_user_animations(username):
    """View user's animations"""
    if not session.get('is_admin'):
        return redirect(url_for('admin_login'))
    
    animations = list_user_animations(username)
    return render_template('admin_user.html', username=username, animations=animations)


@app.route('/admin/download/<username>/<filename>')
def admin_download(username, filename):
    """Download animation file (JSON or NPZ)"""
    if not session.get('is_admin'):
        return redirect(url_for('admin_login'))
    
    from server.upload_handler import sanitize_username, sanitize_filename
    safe_username = sanitize_username(username)
    safe_filename = sanitize_filename(filename)
    
    filepath = DATA_DIR / safe_username / safe_filename
    
    if filepath.exists():
        return send_file(filepath, as_attachment=True, download_name=filename)
    else:
        return "File not found", 404


@app.route('/admin/download_npz/<username>/<filename>')
def admin_download_npz(username, filename):
    """Download NPZ trajectory file"""
    if not session.get('is_admin'):
        return redirect(url_for('admin_login'))
    
    npz_filepath = get_npz_file(username, filename)
    
    if npz_filepath and npz_filepath.exists():
        return send_file(npz_filepath, as_attachment=True, download_name=npz_filepath.name)
    else:
        return "NPZ file not found", 404


@app.route('/admin/delete/<username>/<filename>')
def admin_delete(username, filename):
    """Delete animation file"""
    if not session.get('is_admin'):
        return redirect(url_for('admin_login'))
    
    success, message = delete_animation(username, filename)
    logger.info(f"Admin deleted animation: {username}/{filename} - {message}")
    
    return redirect(url_for('admin_user_animations', username=username))


# ============== Main ==============

def run_flask():
    """Run Flask server"""
    app.run(host=HOST, port=API_PORT, debug=False, threaded=True)


def run_viser_editor():
    """Run Viser-based editor"""
    # Import here to avoid circular imports
    from examples.go2_ik_animator_online import Go2IKAnimatorOnline
    
    editor = Go2IKAnimatorOnline(port=VISER_PORT, host=HOST)
    editor.run()


def main():
    """Main entry point"""
    print("=" * 60)
    print("🤖 Go2 Animation Online Platform")
    print("=" * 60)
    print(f"📍 Web Interface:  http://{HOST}:{API_PORT}")
    print(f"📍 3D Editor:      http://{HOST}:{VISER_PORT}")
    print(f"📍 Admin Panel:    http://{HOST}:{API_PORT}/admin")
    print("=" * 60)
    print("💡 Users access the platform through the Web Interface")
    print("=" * 60)
    
    # Start Flask in a separate thread
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    logger.info(f"Flask server started on port {API_PORT}")
    
    # Run Viser editor in main thread (it needs the main thread for some operations)
    logger.info(f"Starting Viser editor on port {VISER_PORT}")
    run_viser_editor()


if __name__ == '__main__':
    main()

