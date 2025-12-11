"""
NPZ轨迹生成器
从JSON动画文件生成50Hz采样的NPZ轨迹文件
"""

import json
import numpy as np
from scipy.interpolate import interp1d, CubicSpline
from scipy.spatial.transform import Rotation, Slerp
import os
from typing import Dict, List, Tuple, Any
import logging

logger = logging.getLogger(__name__)

class NPZTrajectoryGenerator:
    """从JSON动画生成50Hz NPZ轨迹的生成器"""
    
    def __init__(self, sampling_rate: float = 50.0):
        """
        初始化生成器
        
        Args:
            sampling_rate: 采样频率 (Hz)，默认50Hz
        """
        self.sampling_rate = sampling_rate
        self.dt = 1.0 / sampling_rate
        
        # Go2机器人关节名称顺序（与pyroki保持一致）
        self.joint_names = [
            'FL_hip_joint', 'FL_thigh_joint', 'FL_calf_joint',
            'FR_hip_joint', 'FR_thigh_joint', 'FR_calf_joint', 
            'RL_hip_joint', 'RL_thigh_joint', 'RL_calf_joint',
            'RR_hip_joint', 'RR_thigh_joint', 'RR_calf_joint'
        ]
        
    def load_json_animation(self, json_path: str) -> Dict[str, Any]:
        """加载JSON动画文件"""
        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            logger.info(f"成功加载JSON动画文件: {json_path}")
            return data
        except Exception as e:
            logger.error(f"加载JSON文件失败 {json_path}: {e}")
            raise
    
    def validate_json_data(self, data: Dict[str, Any]) -> bool:
        """验证JSON数据格式"""
        required_fields = ['duration', 'keyframes']
        for field in required_fields:
            if field not in data:
                logger.error(f"JSON缺少必需字段: {field}")
                return False
        
        if not data['keyframes'] or len(data['keyframes']) < 1:
            logger.error("至少需要1个关键帧")
            return False
            
        # 验证关键帧格式
        for i, kf in enumerate(data['keyframes']):
            required_kf_fields = ['time', 'joints', 'base_pos', 'base_wxyz']
            for field in required_kf_fields:
                if field not in kf:
                    logger.error(f"关键帧{i}缺少字段: {field}")
                    return False
        
        return True
    
    def generate_time_sequence(self, duration: float) -> np.ndarray:
        """生成时间序列"""
        return np.arange(0.0, duration + 1e-6, self.dt)
    
    def interpolate_joints(self, keyframes: List[Dict], time_seq: np.ndarray, 
                          method: str = 'linear') -> np.ndarray:
        """
        插值关节角度
        
        Args:
            keyframes: 关键帧列表
            time_seq: 时间序列
            method: 插值方法 ('linear', 'cubic')
            
        Returns:
            shape (T, N_JOINTS) 的关节角度数组
        """
        # 提取关键帧时间和关节数据
        kf_times = np.array([kf['time'] for kf in keyframes])
        
        # 构建关节角度矩阵 (N_keyframes, N_joints)
        joint_data = []
        for kf in keyframes:
            joint_values = []
            for joint_name in self.joint_names:
                if joint_name in kf['joints']:
                    joint_values.append(kf['joints'][joint_name])
                else:
                    # 如果关节不存在，使用0作为默认值
                    joint_values.append(0.0)
                    logger.warning(f"关键帧中缺少关节 {joint_name}，使用默认值0")
            joint_data.append(joint_values)
        
        joint_data = np.array(joint_data)  # (N_keyframes, N_joints)
        
        # 插值
        if len(kf_times) == 1:
            # 只有一个关键帧，重复该值
            return np.tile(joint_data[0], (len(time_seq), 1))
        
        if method == 'cubic' and len(kf_times) >= 4:
            # 三次样条插值（至少需要4个点）
            interpolated = []
            for joint_idx in range(len(self.joint_names)):
                cs = CubicSpline(kf_times, joint_data[:, joint_idx])
                interpolated.append(cs(time_seq))
            return np.column_stack(interpolated)
        else:
            # 线性插值
            interpolated = []
            for joint_idx in range(len(self.joint_names)):
                interp_func = interp1d(kf_times, joint_data[:, joint_idx], 
                                     kind='linear', bounds_error=False, 
                                     fill_value='extrapolate')
                interpolated.append(interp_func(time_seq))
            return np.column_stack(interpolated)
    
    def interpolate_base_position(self, keyframes: List[Dict], time_seq: np.ndarray,
                                method: str = 'linear') -> np.ndarray:
        """
        插值基座位置
        
        Returns:
            shape (T, 3) 的位置数组
        """
        kf_times = np.array([kf['time'] for kf in keyframes])
        base_positions = np.array([kf['base_pos'] for kf in keyframes])
        
        if len(kf_times) == 1:
            return np.tile(base_positions[0], (len(time_seq), 1))
        
        if method == 'cubic' and len(kf_times) >= 4:
            # 三次样条插值
            interpolated = []
            for axis in range(3):
                cs = CubicSpline(kf_times, base_positions[:, axis])
                interpolated.append(cs(time_seq))
            return np.column_stack(interpolated)
        else:
            # 线性插值
            interpolated = []
            for axis in range(3):
                interp_func = interp1d(kf_times, base_positions[:, axis],
                                     kind='linear', bounds_error=False,
                                     fill_value='extrapolate')
                interpolated.append(interp_func(time_seq))
            return np.column_stack(interpolated)
    
    def interpolate_base_quaternion(self, keyframes: List[Dict], time_seq: np.ndarray,
                                  method: str = 'slerp') -> np.ndarray:
        """
        插值基座四元数
        
        Returns:
            shape (T, 4) 的四元数数组 [w, x, y, z]
        """
        kf_times = np.array([kf['time'] for kf in keyframes])
        base_quats = np.array([kf['base_wxyz'] for kf in keyframes])
        
        if len(kf_times) == 1:
            return np.tile(base_quats[0], (len(time_seq), 1))
        
        if method == 'slerp':
            # 球面线性插值
            try:
                # 创建Rotation对象
                rotations = Rotation.from_quat(base_quats[:, [1, 2, 3, 0]])  # scipy使用[x,y,z,w]
                slerp = Slerp(kf_times, rotations)
                interpolated_rots = slerp(time_seq)
                # 转换回[w,x,y,z]格式
                interpolated_quats = interpolated_rots.as_quat()  # [x,y,z,w]
                return interpolated_quats[:, [3, 0, 1, 2]]  # 转换为[w,x,y,z]
            except Exception as e:
                logger.warning(f"SLERP插值失败，回退到线性插值: {e}")
                method = 'linear'
        
        if method == 'linear':
            # 线性插值 + 归一化
            interpolated = []
            for axis in range(4):
                interp_func = interp1d(kf_times, base_quats[:, axis],
                                     kind='linear', bounds_error=False,
                                     fill_value='extrapolate')
                interpolated.append(interp_func(time_seq))
            
            interpolated = np.column_stack(interpolated)
            # 归一化四元数
            norms = np.linalg.norm(interpolated, axis=1, keepdims=True)
            return interpolated / norms
        
        return base_quats
    
    def generate_npz_trajectory(self, json_data: Dict[str, Any]) -> Dict[str, np.ndarray]:
        """
        从JSON数据生成NPZ轨迹数据
        
        Returns:
            包含轨迹数据的字典
        """
        if not self.validate_json_data(json_data):
            raise ValueError("JSON数据格式验证失败")
        
        duration = json_data['duration']
        keyframes = json_data['keyframes']
        interpolation_method = json_data.get('interpolation_method', 'linear')
        
        # 生成时间序列
        time_seq = self.generate_time_sequence(duration)
        logger.info(f"生成时间序列: {len(time_seq)} 个采样点，时长 {duration:.2f}s")
        
        # 插值关节角度
        joint_traj = self.interpolate_joints(keyframes, time_seq, interpolation_method)
        
        # 插值基座位置
        base_pos_traj = self.interpolate_base_position(keyframes, time_seq, interpolation_method)
        
        # 插值基座四元数
        quat_method = 'slerp' if interpolation_method == 'slerp' else interpolation_method
        base_quat_traj = self.interpolate_base_quaternion(keyframes, time_seq, quat_method)
        
        return {
            'time': time_seq,
            'joint_names': np.array(self.joint_names, dtype='<U20'),
            'q': joint_traj,
            'base_pos': base_pos_traj,
            'base_quat': base_quat_traj
        }
    
    def save_npz_file(self, trajectory_data: Dict[str, np.ndarray], npz_path: str):
        """保存NPZ文件"""
        try:
            # 确保目录存在
            npz_dir = os.path.dirname(npz_path)
            if npz_dir:  # 只有当目录不为空时才创建
                os.makedirs(npz_dir, exist_ok=True)
            
            # 保存NPZ文件
            np.savez(npz_path, **trajectory_data)
            
            logger.info(f"成功保存NPZ轨迹文件: {npz_path}")
            logger.info(f"  - 时间点数: {len(trajectory_data['time'])}")
            logger.info(f"  - 关节数: {len(trajectory_data['joint_names'])}")
            logger.info(f"  - 时长: {trajectory_data['time'][-1]:.2f}s")
            
        except Exception as e:
            logger.error(f"保存NPZ文件失败 {npz_path}: {e}")
            raise
    
    def json_to_npz(self, json_path: str, npz_path: str = None) -> str:
        """
        将JSON动画文件转换为NPZ轨迹文件
        
        Args:
            json_path: JSON文件路径
            npz_path: NPZ文件路径，如果为None则自动生成
            
        Returns:
            生成的NPZ文件路径
        """
        # 加载JSON数据
        json_data = self.load_json_animation(json_path)
        
        # 生成轨迹数据
        trajectory_data = self.generate_npz_trajectory(json_data)
        
        # 确定NPZ文件路径
        if npz_path is None:
            base_name = os.path.splitext(json_path)[0]
            npz_path = f"{base_name}_50hz.npz"
        
        # 保存NPZ文件
        self.save_npz_file(trajectory_data, npz_path)
        
        return npz_path


def generate_npz_from_json(json_path: str, npz_path: str = None, 
                          sampling_rate: float = 50.0) -> str:
    """
    便捷函数：从JSON生成NPZ轨迹文件
    
    Args:
        json_path: JSON动画文件路径
        npz_path: NPZ输出路径，如果为None则自动生成
        sampling_rate: 采样频率，默认50Hz
        
    Returns:
        生成的NPZ文件路径
    """
    generator = NPZTrajectoryGenerator(sampling_rate)
    return generator.json_to_npz(json_path, npz_path)


if __name__ == "__main__":
    # 测试代码
    import sys
    
    if len(sys.argv) < 2:
        print("用法: python npz_generator.py <json_file> [npz_file]")
        sys.exit(1)
    
    json_file = sys.argv[1]
    npz_file = sys.argv[2] if len(sys.argv) > 2 else None
    
    # 配置日志
    logging.basicConfig(level=logging.INFO, 
                       format='%(asctime)s - %(levelname)s - %(message)s')
    
    try:
        output_path = generate_npz_from_json(json_file, npz_file)
        print(f"成功生成NPZ轨迹文件: {output_path}")
    except Exception as e:
        print(f"生成失败: {e}")
        sys.exit(1)
