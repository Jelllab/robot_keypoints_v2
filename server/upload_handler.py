"""
Go2 Animation Platform - Upload Handler
"""

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .config import DATA_DIR, MAX_UPLOAD_SIZE_MB, MAX_FILENAME_LENGTH


def sanitize_filename(filename: str) -> str:
    """Sanitize filename to prevent directory traversal and invalid characters"""
    # Remove path separators and other dangerous characters
    filename = re.sub(r'[<>:"/\\|?*]', '_', filename)
    filename = re.sub(r'\.\.', '_', filename)
    filename = filename.strip('. ')
    
    # Limit length
    if len(filename) > MAX_FILENAME_LENGTH:
        name, ext = os.path.splitext(filename)
        filename = name[:MAX_FILENAME_LENGTH - len(ext)] + ext
    
    return filename or "unnamed"


def sanitize_username(username: str) -> str:
    """Sanitize username for use as directory name"""
    username = re.sub(r'[<>:"/\\|?*\s]', '_', username)
    username = re.sub(r'\.\.', '_', username)
    username = username.strip('. ')
    return username[:50] or "anonymous"


def validate_animation_json(data: dict) -> Tuple[bool, str]:
    """Validate that the uploaded data is a valid animation JSON"""
    required_fields = ['keyframes']
    
    for field in required_fields:
        if field not in data:
            return False, f"Missing required field: {field}"
    
    if not isinstance(data.get('keyframes'), list):
        return False, "keyframes must be a list"
    
    # Check keyframe structure
    for i, kf in enumerate(data['keyframes']):
        if not isinstance(kf, dict):
            return False, f"Keyframe {i} is not a valid object"
        if 'time' not in kf:
            return False, f"Keyframe {i} missing 'time' field"
    
    return True, "Valid"


def save_animation(
    username: str,
    animation_name: str,
    animation_data: dict,
    metadata: Optional[dict] = None
) -> Tuple[bool, str, Optional[str]]:
    """
    Save animation to the user's directory
    
    Returns:
        Tuple of (success, message, filepath)
    """
    try:
        # Validate
        is_valid, msg = validate_animation_json(animation_data)
        if not is_valid:
            return False, msg, None
        
        # Sanitize inputs
        safe_username = sanitize_username(username)
        safe_name = sanitize_filename(animation_name)
        
        # Create user directory
        user_dir = DATA_DIR / safe_username
        user_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate filename with timestamp
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        filename = f"{timestamp}_{safe_name}.json"
        filepath = user_dir / filename
        
        # Add metadata
        save_data = {
            "metadata": {
                "username": username,
                "animation_name": animation_name,
                "uploaded_at": datetime.now().isoformat(),
                "original_filename": animation_name,
                **(metadata or {})
            },
            "animation": animation_data
        }
        
        # Check size
        json_str = json.dumps(save_data, indent=2)
        size_mb = len(json_str.encode('utf-8')) / (1024 * 1024)
        if size_mb > MAX_UPLOAD_SIZE_MB:
            return False, f"File too large: {size_mb:.2f}MB (max: {MAX_UPLOAD_SIZE_MB}MB)", None
        
        # Save
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(json_str)
        
        return True, f"Animation saved successfully", str(filepath)
    
    except Exception as e:
        return False, f"Error saving animation: {str(e)}", None


def list_users() -> List[str]:
    """List all users who have uploaded animations"""
    if not DATA_DIR.exists():
        return []
    return [d.name for d in DATA_DIR.iterdir() if d.is_dir()]


def list_user_animations(username: str) -> List[Dict]:
    """List all animations for a specific user"""
    safe_username = sanitize_username(username)
    user_dir = DATA_DIR / safe_username
    
    if not user_dir.exists():
        return []
    
    animations = []
    for f in sorted(user_dir.glob("*.json"), reverse=True):
        try:
            with open(f, 'r', encoding='utf-8') as file:
                data = json.load(file)
                metadata = data.get('metadata', {})
                animations.append({
                    'filename': f.name,
                    'filepath': str(f),
                    'animation_name': metadata.get('animation_name', f.stem),
                    'uploaded_at': metadata.get('uploaded_at', ''),
                    'size_kb': f.stat().st_size / 1024,
                    'keyframe_count': len(data.get('animation', {}).get('keyframes', []))
                })
        except Exception as e:
            animations.append({
                'filename': f.name,
                'filepath': str(f),
                'error': str(e)
            })
    
    return animations


def get_animation(username: str, filename: str) -> Optional[dict]:
    """Get a specific animation file"""
    safe_username = sanitize_username(username)
    safe_filename = sanitize_filename(filename)
    
    filepath = DATA_DIR / safe_username / safe_filename
    
    if not filepath.exists() or not filepath.is_file():
        return None
    
    # Security check: ensure path is within DATA_DIR
    try:
        filepath.resolve().relative_to(DATA_DIR.resolve())
    except ValueError:
        return None
    
    with open(filepath, 'r', encoding='utf-8') as f:
        return json.load(f)


def delete_animation(username: str, filename: str) -> Tuple[bool, str]:
    """Delete a specific animation file"""
    safe_username = sanitize_username(username)
    safe_filename = sanitize_filename(filename)
    
    filepath = DATA_DIR / safe_username / safe_filename
    
    if not filepath.exists():
        return False, "File not found"
    
    # Security check
    try:
        filepath.resolve().relative_to(DATA_DIR.resolve())
    except ValueError:
        return False, "Invalid path"
    
    try:
        filepath.unlink()
        return True, "File deleted"
    except Exception as e:
        return False, str(e)


def get_statistics() -> Dict:
    """Get overall statistics"""
    users = list_users()
    total_animations = 0
    total_size = 0
    
    for user in users:
        user_dir = DATA_DIR / user
        for f in user_dir.glob("*.json"):
            total_animations += 1
            total_size += f.stat().st_size
    
    return {
        'total_users': len(users),
        'total_animations': total_animations,
        'total_size_mb': total_size / (1024 * 1024),
        'users': users
    }

