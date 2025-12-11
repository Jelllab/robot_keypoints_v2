"""
Go2 Animation Platform - Upload Handler
"""

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import logging

from .config import DATA_DIR, MAX_UPLOAD_SIZE_MB, MAX_FILENAME_LENGTH
from .npz_generator import generate_npz_from_json

logger = logging.getLogger(__name__)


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
        
        # Save JSON file
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(json_str)
        
        # Generate NPZ trajectory file
        logger.info(f"开始生成NPZ轨迹文件...")
        try:
            npz_filename = f"{timestamp}_{safe_name}_50hz.npz"
            npz_filepath = user_dir / npz_filename
            logger.info(f"NPZ文件路径: {npz_filepath}")
            
            # 只保存动画数据到临时JSON文件用于NPZ生成
            temp_json_path = user_dir / f"temp_{timestamp}_{safe_name}.json"
            logger.info(f"临时JSON文件路径: {temp_json_path}")
            
            with open(temp_json_path, 'w', encoding='utf-8') as f:
                json.dump(animation_data, f, indent=2)
            logger.info(f"临时JSON文件已保存")
            
            # 生成NPZ文件
            logger.info(f"调用NPZ生成器...")
            generate_npz_from_json(str(temp_json_path), str(npz_filepath))
            logger.info(f"NPZ生成器调用完成")
            
            # 删除临时文件
            temp_json_path.unlink()
            logger.info(f"临时文件已删除")
            
            logger.info(f"✅ 成功生成NPZ轨迹文件: {npz_filepath}")
            
        except Exception as e:
            logger.error(f"❌ 生成NPZ文件失败 (JSON保存成功): {e}")
            import traceback
            logger.error(f"详细错误信息: {traceback.format_exc()}")
            # NPZ生成失败不影响JSON保存的成功
        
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
                
                # 查找对应的NPZ文件
                npz_filename = f.stem + "_50hz.npz"
                npz_filepath = user_dir / npz_filename
                npz_exists = npz_filepath.exists()
                npz_size_kb = npz_filepath.stat().st_size / 1024 if npz_exists else 0
                
                animations.append({
                    'filename': f.name,
                    'filepath': str(f),
                    'animation_name': metadata.get('animation_name', f.stem),
                    'uploaded_at': metadata.get('uploaded_at', ''),
                    'size_kb': f.stat().st_size / 1024,
                    'keyframe_count': len(data.get('animation', {}).get('keyframes', [])),
                    'npz_filename': npz_filename if npz_exists else None,
                    'npz_filepath': str(npz_filepath) if npz_exists else None,
                    'npz_size_kb': npz_size_kb,
                    'has_npz': npz_exists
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
    """Delete a specific animation file and its corresponding NPZ file"""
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
        # Delete JSON file
        filepath.unlink()
        
        # Delete corresponding NPZ file if exists
        if filename.endswith('.json'):
            npz_filename = filename[:-5] + "_50hz.npz"  # Remove .json, add _50hz.npz
            npz_filepath = DATA_DIR / safe_username / npz_filename
            if npz_filepath.exists():
                npz_filepath.unlink()
                logger.info(f"同时删除NPZ文件: {npz_filepath}")
        
        return True, "File deleted"
    except Exception as e:
        return False, str(e)


def get_npz_file(username: str, filename: str) -> Optional[Path]:
    """Get NPZ file path for download"""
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
    
    return filepath


def get_statistics() -> Dict:
    """Get overall statistics"""
    users = list_users()
    total_animations = 0
    total_npz_files = 0
    total_size = 0
    
    for user in users:
        user_dir = DATA_DIR / user
        for f in user_dir.glob("*.json"):
            total_animations += 1
            total_size += f.stat().st_size
        for f in user_dir.glob("*.npz"):
            total_npz_files += 1
            total_size += f.stat().st_size
    
    return {
        'total_users': len(users),
        'total_animations': total_animations,
        'total_npz_files': total_npz_files,
        'total_size_mb': total_size / (1024 * 1024),
        'users': users
    }

