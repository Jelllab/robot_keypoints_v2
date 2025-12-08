"""
Go2 Animation Platform - Simple Authentication
"""

import hashlib
import secrets
from functools import wraps
from flask import request, jsonify, session, redirect, url_for

from .config import ACCESS_PASSWORD, ADMIN_PASSWORD


def hash_password(password: str) -> str:
    """Simple password hashing"""
    return hashlib.sha256(password.encode()).hexdigest()


def check_access_password(password: str) -> bool:
    """Check if the provided password matches the access password"""
    return password == ACCESS_PASSWORD


def check_admin_password(password: str) -> bool:
    """Check if the provided password matches the admin password"""
    return password == ADMIN_PASSWORD


def require_auth(f):
    """Decorator to require authentication for API endpoints"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Check session
        if session.get('authenticated'):
            return f(*args, **kwargs)
        
        # Check header token
        auth_token = request.headers.get('X-Auth-Token')
        if auth_token and check_access_password(auth_token):
            return f(*args, **kwargs)
        
        return jsonify({'error': 'Authentication required'}), 401
    return decorated_function


def require_admin(f):
    """Decorator to require admin authentication"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('is_admin'):
            return f(*args, **kwargs)
        return redirect(url_for('admin_login'))
    return decorated_function


def generate_session_token() -> str:
    """Generate a secure session token"""
    return secrets.token_urlsafe(32)

