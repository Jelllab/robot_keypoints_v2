#!/usr/bin/env python3
"""
为现有的JSON动画文件补充生成NPZ轨迹文件
"""

import json
import os
from pathlib import Path
from server.npz_generator import generate_npz_from_json
import logging

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def process_existing_animations():
    """处理现有的动画文件，为缺少NPZ的JSON文件生成NPZ"""
    data_dir = Path("data/go2_animations")
    
    if not data_dir.exists():
        logger.error(f"数据目录不存在: {data_dir}")
        return
    
    processed_count = 0
    error_count = 0
    
    # 遍历所有用户目录
    for user_dir in data_dir.iterdir():
        if not user_dir.is_dir():
            continue
            
        logger.info(f"处理用户: {user_dir.name}")
        
        # 遍历该用户的所有JSON文件
        for json_file in user_dir.glob("*.json"):
            # 跳过临时文件
            if json_file.name.startswith("temp_"):
                continue
                
            # 检查对应的NPZ文件是否存在
            npz_filename = json_file.stem + "_50hz.npz"
            npz_file = json_file.parent / npz_filename
            
            if npz_file.exists():
                logger.info(f"  ✅ NPZ已存在: {npz_file.name}")
                continue
            
            logger.info(f"  🔄 生成NPZ: {json_file.name}")
            
            try:
                # 读取JSON文件
                with open(json_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                # 提取动画数据
                if 'animation' in data:
                    animation_data = data['animation']
                elif 'keyframes' in data:
                    animation_data = data
                else:
                    logger.warning(f"  ⚠️  无法识别的JSON格式: {json_file.name}")
                    error_count += 1
                    continue
                
                # 创建临时JSON文件
                temp_json = json_file.parent / f"temp_{json_file.stem}.json"
                with open(temp_json, 'w', encoding='utf-8') as f:
                    json.dump(animation_data, f, indent=2)
                
                # 生成NPZ文件
                generate_npz_from_json(str(temp_json), str(npz_file))
                
                # 删除临时文件
                temp_json.unlink()
                
                logger.info(f"  ✅ 成功生成: {npz_file.name}")
                processed_count += 1
                
            except Exception as e:
                logger.error(f"  ❌ 生成失败: {json_file.name} - {e}")
                error_count += 1
                
                # 清理临时文件
                temp_json = json_file.parent / f"temp_{json_file.stem}.json"
                if temp_json.exists():
                    temp_json.unlink()
    
    logger.info(f"\n📊 处理完成:")
    logger.info(f"  - 成功生成: {processed_count} 个NPZ文件")
    logger.info(f"  - 失败: {error_count} 个文件")

if __name__ == "__main__":
    logger.info("开始为现有动画文件生成NPZ轨迹...")
    process_existing_animations()
    logger.info("处理完成！")
