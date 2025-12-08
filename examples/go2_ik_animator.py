"""Go2 IK Animator

集成了 PyRoki IK 和关键帧动画编辑功能的 Go2 四足机器人控制系统。

功能特性：
1. 双模式 IK 控制：
   - 基座模式：移动机器人本体，足部控制器跟随
   - 足部模式：固定基座，IK 求解关节角度
2. 关键帧动画系统：
   - 添加/更新/删除关键帧
   - 多种插值方法（linear, cubic, slerp）
   - 保存/加载 JSON 动画文件
3. 完整的 GUI 控制面板：
   - 时间轴播放控制
   - 关节角度滑块调整
   - Ghost 残影显示
"""

import json
import time
from typing import Dict, List, Optional, Tuple

import jaxlie
import numpy as np
import pyroki as pk
import viser
import yourdfpy
from scipy.interpolate import interp1d
from scipy.spatial.transform import Rotation as R, Slerp
from viser.extras import ViserUrdf

import pyroki_snippets as pks


class Animator:
    """关键帧动画管理器"""
    
    def __init__(self):
        self.keyframes = []  # List[{"time": float, "joints": dict, "base_pos": list, "base_wxyz": list}]
        self.duration = 10.0
        self.interpolation_method = "linear"
        self.needs_update = True
        self.interpolators = {}
    
    def add_keyframe(self, time: float, joints: Dict[str, float], base_pos: np.ndarray, base_wxyz: np.ndarray):
        """添加或更新关键帧"""
        # 检查是否已存在该时间点的关键帧
        existing_idx = next((i for i, k in enumerate(self.keyframes) if np.isclose(k["time"], time, atol=0.01)), None)
        
        frame_data = {
            "time": time,
            "joints": dict(joints),
            "base_pos": list(base_pos),
            "base_wxyz": list(base_wxyz)
        }
        
        if existing_idx is not None:
            self.keyframes[existing_idx] = frame_data
        else:
            self.keyframes.append(frame_data)
            self.keyframes.sort(key=lambda x: x["time"])
        
        self.needs_update = True
    
    def remove_keyframe(self, index: int):
        """删除指定索引的关键帧"""
        if 0 <= index < len(self.keyframes):
            self.keyframes.pop(index)
            self.needs_update = True
    
    def clear_keyframes(self):
        """清空所有关键帧"""
        self.keyframes = []
        self.needs_update = True
    
    def _update_interpolators(self):
        """更新插值器"""
        if len(self.keyframes) < 2:
            self.interpolators = {}
            self.needs_update = False
            return
        
        times = np.array([k["time"] for k in self.keyframes])
        
        # 1. 关节角度插值
        if self.keyframes:
            joint_names = list(self.keyframes[0]["joints"].keys())
            self.interpolators["joints"] = {}
            for name in joint_names:
                values = np.array([k["joints"][name] for k in self.keyframes])
                self.interpolators["joints"][name] = interp1d(
                    times, values, kind=self.interpolation_method, fill_value="extrapolate"
                )
        
        # 2. 基座位置插值
        base_pos_array = np.array([k["base_pos"] for k in self.keyframes])  # (N, 3)
        self.interpolators["base_pos"] = interp1d(
            times, base_pos_array, axis=0, kind=self.interpolation_method, fill_value="extrapolate"
        )
        
        # 3. 基座方向插值（Slerp）
        rotations = R.from_quat([k["base_wxyz"][1:] + [k["base_wxyz"][0]] for k in self.keyframes])  # (x,y,z,w)
        self.interpolators["base_rot"] = Slerp(times, rotations)
        
        self.needs_update = False
    
    def get_state_at_time(self, time: float) -> Tuple[Dict[str, float], np.ndarray, np.ndarray]:
        """获取指定时间的状态（关节角度、基座位置、基座姿态）"""
        if not self.keyframes:
            return {}, np.array([0, 0, 0.3]), np.array([1, 0, 0, 0])
        
        if len(self.keyframes) == 1:
            k = self.keyframes[0]
            return k["joints"], np.array(k["base_pos"]), np.array(k["base_wxyz"])
        
        if self.needs_update:
            self._update_interpolators()
        
        times_arr = np.array([k["time"] for k in self.keyframes])
        t_clamped = np.clip(time, times_arr[0], times_arr[-1])
        
        # 关节
        joints = {}
        for name, func in self.interpolators["joints"].items():
            joints[name] = float(func(time))
        
        # 基座位置
        base_pos = self.interpolators["base_pos"](time)
        
        # 基座姿态
        base_rot = self.interpolators["base_rot"](t_clamped)
        quat_xyzw = base_rot.as_quat()  # (x, y, z, w)
        base_wxyz = np.array([quat_xyzw[3], quat_xyzw[0], quat_xyzw[1], quat_xyzw[2]])
        
        return joints, base_pos, base_wxyz
    
    def save_to_file(self, filename: str):
        """保存动画到 JSON 文件"""
        data = {
            "duration": self.duration,
            "interpolation_method": self.interpolation_method,
            "keyframes": self.keyframes
        }
        with open(filename, "w") as f:
            json.dump(data, f, indent=2)
    
    def load_from_file(self, filename: str):
        """从 JSON 文件加载动画"""
        with open(filename, "r") as f:
            data = json.load(f)
        self.duration = data.get("duration", 10.0)
        self.interpolation_method = data.get("interpolation_method", "linear")
        self.keyframes = data.get("keyframes", [])
        self.needs_update = True


class Go2IKAnimator:
    """Go2 IK 动画编辑器主应用"""
    
    def __init__(self):
        # 加载 Go2 URDF
        import os
        script_dir = os.path.dirname(os.path.abspath(__file__))
        urdf_path = os.path.join(script_dir, "..", "assets", "go2_description", "urdf", "go2_description.urdf")
        go2_package_dir = os.path.join(script_dir, "..", "assets", "go2_description")
        
        def filename_handler(fname):
            if fname.startswith("package://go2_description/"):
                relative_path = fname.replace("package://go2_description/", "")
                return f"{go2_package_dir}/{relative_path}"
            return fname
        
        self.urdf = yourdfpy.URDF.load(
            urdf_path,
            build_scene_graph=True,
            load_meshes=True,
            filename_handler=filename_handler
        )
        
        # 创建 PyRoki 机器人
        self.robot = pk.Robot.from_urdf(self.urdf)
        self.target_link_names = ["FL_foot", "FR_foot", "RL_foot", "RR_foot"]
        
        # 初始化关节配置
        self.cfg = np.array(self.robot.joint_var_cls(0).default_factory())
        
        # 只使用可驱动的关节（12个驱动关节，不包括固定关节和从动关节）
        # 从 URDF 中获取驱动关节名称
        self.actuated_joint_names = [name for name in self.urdf.actuated_joint_names]
        
        # 调试：打印关节信息
        print(f"Total joints in URDF: {len(self.robot.joints.names)}")
        print(f"Actuated joints: {len(self.actuated_joint_names)}")
        print(f"Config size: {len(self.cfg)}")
        print("Actuated joint names:", self.actuated_joint_names)
        
        # 创建动画器
        self.animator = Animator()
        
        # 设置 Viser
        self.server = viser.ViserServer(label="Go2 IK Animator")
        self.server.gui.configure_theme(control_width="large")
        self._setup_scene()
        
        # 创建主机器人可视化
        self.base_frame = self.server.scene.add_frame("/base", show_axes=False)
        self.urdf_vis = ViserUrdf(self.server, self.urdf, root_node_name="/base")
        
        # 创建 Ghost 机器人
        self.ghost_frame = self.server.scene.add_frame("/ghost", show_axes=False)
        self.ghost_urdf_vis = ViserUrdf(
            self.server, self.urdf, root_node_name="/ghost",
            mesh_color_override=(0.8, 0.5, 0.5, 0.3)
        )
        self.ghost_frame.visible = False
        
        # 基座控制
        self.base_gizmo = self.server.scene.add_transform_controls(
            "/base_control",
            scale=0.15,
            position=(0.0, 0.0, 0.3),
            wxyz=(1, 0, 0, 0)
        )
        
        # 足部控制器
        initial_positions = [
            (0.25, 0.15, 0.05),   # FL
            (0.25, -0.15, 0.05),  # FR
            (-0.25, 0.15, 0.05),  # RL
            (-0.25, -0.15, 0.05), # RR
        ]
        self.ik_targets = []
        for link_name, pos in zip(self.target_link_names, initial_positions):
            target = self.server.scene.add_transform_controls(
                f"/ik_target_{link_name}",
                scale=0.08,
                position=pos,
                wxyz=(1, 0, 0, 0)
            )
            self.ik_targets.append(target)
        
        # 状态变量
        self.prev_base_pos = np.array(self.base_gizmo.position)
        self.prev_base_wxyz = np.array(self.base_gizmo.wxyz)
        self.prev_foot_positions = np.array([t.position for t in self.ik_targets])
        
        # GUI 状态
        self.gui_state = {
            "playing": False,
            "time": 0.0,
            "speed": 1.0,
            "loop": True,
            "ik_enabled": True,
            "show_ghost": False
        }
        
        # 创建 GUI
        self._setup_gui()
        
        # 初始更新
        self.urdf_vis.update_cfg(self.cfg)
    
    def _setup_scene(self):
        """设置场景"""
        self.server.scene.add_grid("/ground", width=4, height=4, cell_size=0.2)
    
    def _setup_gui(self):
        """设置 GUI 控件"""
        self.gui_elements = {}
        
        tabs = self.server.gui.add_tab_group()
        
        # ========== Timeline Tab ==========
        with tabs.add_tab("Timeline", icon=viser.Icon.CLOCK):
            self._setup_timeline_tab()
        
        # ========== Control Tab ==========
        with tabs.add_tab("Control", icon=viser.Icon.ADJUSTMENTS):
            self._setup_control_tab()
        
        # ========== File Tab ==========
        with tabs.add_tab("File", icon=viser.Icon.FOLDER):
            self._setup_file_tab()
    
    def _setup_timeline_tab(self):
        """时间轴控制"""
        with self.server.gui.add_folder("Playback"):
            self.gui_elements["play_btn"] = self.server.gui.add_button("▶ Play", icon=viser.Icon.PLAYER_PLAY)
            self.gui_elements["pause_btn"] = self.server.gui.add_button("⏸ Pause", icon=viser.Icon.PLAYER_PAUSE, visible=False)
            self.gui_elements["stop_btn"] = self.server.gui.add_button("⏹ Stop", icon=viser.Icon.PLAYER_STOP)
            
            self.gui_elements["loop_check"] = self.server.gui.add_checkbox("Loop", initial_value=True)
            self.gui_elements["speed_slider"] = self.server.gui.add_slider("Speed", min=0.1, max=3.0, step=0.1, initial_value=1.0)
            self.gui_elements["time_slider"] = self.server.gui.add_slider("Time", min=0.0, max=10.0, step=0.01, initial_value=0.0)
            self.gui_elements["duration_input"] = self.server.gui.add_number("Duration (s)", initial_value=10.0, min=0.5, max=60.0)
            self.gui_elements["interp_dropdown"] = self.server.gui.add_dropdown(
                "Interpolation",
                options=["linear", "cubic", "quadratic"],
                initial_value="linear"
            )
            
            # Callbacks
            @self.gui_elements["play_btn"].on_click
            def _(_):
                self.gui_state["playing"] = True
                self._update_play_pause_buttons()
            
            @self.gui_elements["pause_btn"].on_click
            def _(_):
                self.gui_state["playing"] = False
                self._update_play_pause_buttons()
            
            @self.gui_elements["stop_btn"].on_click
            def _(_):
                self.gui_state["playing"] = False
                self.gui_state["time"] = 0.0
                self.gui_elements["time_slider"].value = 0.0
                self._update_play_pause_buttons()
            
            @self.gui_elements["loop_check"].on_update
            def _(event):
                self.gui_state["loop"] = event.target.value
            
            @self.gui_elements["speed_slider"].on_update
            def _(event):
                self.gui_state["speed"] = event.target.value
            
            @self.gui_elements["time_slider"].on_update
            def _(event):
                if not self.gui_state["playing"]:
                    self.gui_state["time"] = event.target.value
                    self._update_from_animation(event.target.value)
            
            @self.gui_elements["duration_input"].on_update
            def _(event):
                self.animator.duration = event.target.value
                self.gui_elements["time_slider"].max = event.target.value
            
            @self.gui_elements["interp_dropdown"].on_update
            def _(event):
                self.animator.interpolation_method = event.target.value
                self.animator.needs_update = True
        
        with self.server.gui.add_folder("Keyframes"):
            self.gui_elements["add_keyframe_btn"] = self.server.gui.add_button("➕ Add Keyframe", icon=viser.Icon.PLUS)
            self.gui_elements["update_keyframe_btn"] = self.server.gui.add_button("🔄 Update Selected", icon=viser.Icon.REFRESH)
            self.gui_elements["delete_keyframe_btn"] = self.server.gui.add_button("🗑 Delete Selected", icon=viser.Icon.TRASH, color="red")
            self.gui_elements["clear_all_btn"] = self.server.gui.add_button("Clear All", icon=viser.Icon.TRASH)
            
            self.gui_elements["keyframe_selector"] = self.server.gui.add_dropdown("Select Keyframe", options=["None"], initial_value="None")
            self.gui_elements["keyframe_info"] = self.server.gui.add_text("Keyframes", initial_value="Count: 0")
            
            @self.gui_elements["add_keyframe_btn"].on_click
            def _(_):
                t = self.gui_state["time"]
                joints = self._cfg_to_joint_dict(self.cfg)
                self.animator.add_keyframe(t, joints, self.prev_base_pos, self.prev_base_wxyz)
                self._update_keyframe_list()
                print(f"✅ Added keyframe at {t:.2f}s")
            
            @self.gui_elements["update_keyframe_btn"].on_click
            def _(_):
                if self.gui_elements["keyframe_selector"].value == "None":
                    print("⚠️ No keyframe selected")
                    return
                try:
                    t = float(self.gui_elements["keyframe_selector"].value.replace("s", ""))
                    joints = self._cfg_to_joint_dict(self.cfg)
                    self.animator.add_keyframe(t, joints, self.prev_base_pos, self.prev_base_wxyz)
                    print(f"✅ Updated keyframe at {t:.2f}s")
                except ValueError:
                    pass
            
            @self.gui_elements["delete_keyframe_btn"].on_click
            def _(_):
                if self.gui_elements["keyframe_selector"].value == "None":
                    return
                try:
                    t = float(self.gui_elements["keyframe_selector"].value.replace("s", ""))
                    idx = next((i for i, k in enumerate(self.animator.keyframes) if np.isclose(k["time"], t, atol=0.01)), None)
                    if idx is not None:
                        self.animator.remove_keyframe(idx)
                        self._update_keyframe_list()
                        print(f"🗑 Deleted keyframe at {t:.2f}s")
                except ValueError:
                    pass
            
            @self.gui_elements["clear_all_btn"].on_click
            def _(_):
                self.animator.clear_keyframes()
                self._update_keyframe_list()
                print("🗑 Cleared all keyframes")
            
            @self.gui_elements["keyframe_selector"].on_update
            def _(event):
                if event.target.value == "None":
                    return
                try:
                    t = float(event.target.value.replace("s", ""))
                    if not self.gui_state["playing"]:
                        self.gui_state["time"] = t
                        self.gui_elements["time_slider"].value = t
                        self._update_from_animation(t)
                except ValueError:
                    pass
        
        with self.server.gui.add_folder("Ghost"):
            self.gui_elements["ghost_check"] = self.server.gui.add_checkbox("Show Ghost", initial_value=False)
            self.gui_elements["ghost_offset"] = self.server.gui.add_slider("Time Offset", min=-2.0, max=2.0, step=0.05, initial_value=-0.2)
            
            @self.gui_elements["ghost_check"].on_update
            def _(event):
                self.gui_state["show_ghost"] = event.target.value
                self.ghost_frame.visible = event.target.value
            
            @self.gui_elements["ghost_offset"].on_update
            def _(event):
                if self.gui_state["show_ghost"]:
                    self._update_ghost(self.gui_state["time"])
    
    def _setup_control_tab(self):
        """控制设置"""
        with self.server.gui.add_folder("IK Settings"):
            self.gui_elements["ik_enabled"] = self.server.gui.add_checkbox("Enable IK", initial_value=True)
            self.gui_elements["timing_display"] = self.server.gui.add_number("IK Time (ms)", initial_value=0.0, disabled=True)
            
            @self.gui_elements["ik_enabled"].on_update
            def _(event):
                self.gui_state["ik_enabled"] = event.target.value
            
            self.server.gui.add_markdown(
                """
                ### 控制模式说明：
                
                **模式1 - 基座控制** (大白色控制器):
                - 移动/旋转机身，足端世界坐标保持不变
                - 通过IK自动求解关节角度
                - 适合调整机身高度/姿态，腿部自动适应
                
                **模式2 - 足部控制** (小彩色控制器):
                - 基座固定，直接控制足端位置
                - IK求解关节角度
                
                **模式3 - 播放模式**:
                - 播放关键帧动画
                - 自动更新所有控制器
                """
            )
        
        with self.server.gui.add_folder("Joint Controls"):
            self.gui_elements["joint_sliders"] = {}
            self.gui_elements["reset_all_btn"] = self.server.gui.add_button("Reset All Joints", icon=viser.Icon.ROTATE_2)
            
            @self.gui_elements["reset_all_btn"].on_click
            def _(_):
                self.cfg = np.array(self.robot.joint_var_cls(0).default_factory())
                self.urdf_vis.update_cfg(self.cfg)
                self._sync_joint_sliders()
            
            # 创建关节滑块（简化版，仅腿部关节）
            legs = ["FL", "FR", "RL", "RR"]
            joint_types = ["hip", "thigh", "calf"]
            
            for leg in legs:
                with self.server.gui.add_folder(f"{leg} Leg"):
                    for jtype in joint_types:
                        joint_idx = self._get_joint_index(f"{leg}_{jtype}")
                        if joint_idx is not None:
                            slider = self.server.gui.add_slider(
                                jtype,
                                min=-3.14,
                                max=3.14,
                                step=0.01,
                                initial_value=self.cfg[joint_idx]
                            )
                            self.gui_elements["joint_sliders"][f"{leg}_{jtype}"] = slider
                            
                            def make_slider_callback(idx):
                                def callback(event):
                                    if not self.gui_state["playing"]:
                                        self.cfg[idx] = event.target.value
                                        self.urdf_vis.update_cfg(self.cfg)
                                return callback
                            
                            slider.on_update(make_slider_callback(joint_idx))
    
    def _setup_file_tab(self):
        """文件操作"""
        with self.server.gui.add_folder("Animation File"):
            self.gui_elements["filename_input"] = self.server.gui.add_text("Filename", initial_value="go2_animation.json")
            self.gui_elements["save_btn"] = self.server.gui.add_button("💾 Save", icon=viser.Icon.DEVICE_FLOPPY)
            self.gui_elements["load_btn"] = self.server.gui.add_button("📂 Load", icon=viser.Icon.FOLDER_OPEN)
            
            @self.gui_elements["save_btn"].on_click
            def _(_):
                filename = self.gui_elements["filename_input"].value
                try:
                    self.animator.save_to_file(filename)
                    print(f"✅ Saved animation to {filename}")
                except Exception as e:
                    print(f"❌ Error saving: {e}")
            
            @self.gui_elements["load_btn"].on_click
            def _(_):
                filename = self.gui_elements["filename_input"].value
                try:
                    self.animator.load_from_file(filename)
                    self._update_keyframe_list()
                    self.gui_elements["duration_input"].value = self.animator.duration
                    self.gui_elements["interp_dropdown"].value = self.animator.interpolation_method
                    print(f"✅ Loaded animation from {filename}")
                except Exception as e:
                    print(f"❌ Error loading: {e}")
    
    def _update_play_pause_buttons(self):
        """更新播放/暂停按钮可见性"""
        playing = self.gui_state["playing"]
        self.gui_elements["play_btn"].visible = not playing
        self.gui_elements["pause_btn"].visible = playing
    
    def _update_keyframe_list(self):
        """更新关键帧列表"""
        count = len(self.animator.keyframes)
        self.gui_elements["keyframe_info"].value = f"Count: {count}"
        
        if count == 0:
            self.gui_elements["keyframe_selector"].options = ["None"]
            self.gui_elements["keyframe_selector"].value = "None"
        else:
            options = [f"{k['time']:.2f}s" for k in self.animator.keyframes]
            self.gui_elements["keyframe_selector"].options = options
    
    def _update_from_animation(self, time: float):
        """从动画更新机器人状态"""
        if not self.animator.keyframes:
            return
        
        joints, base_pos, base_wxyz = self.animator.get_state_at_time(time)
        
        # 更新配置
        for i, name in enumerate(self.actuated_joint_names):
            if name in joints:
                self.cfg[i] = joints[name]
        
        # 更新基座
        self.prev_base_pos = base_pos
        self.prev_base_wxyz = base_wxyz
        self.base_gizmo.position = tuple(base_pos)
        self.base_gizmo.wxyz = tuple(base_wxyz)
        self.base_frame.position = tuple(base_pos)
        self.base_frame.wxyz = tuple(base_wxyz)
        
        # 更新足部控制器
        fk_result = self.robot.forward_kinematics(self.cfg)
        foot_indices = [self.robot.links.names.index(name) for name in self.target_link_names]
        base_transform = jaxlie.SE3.from_rotation_and_translation(jaxlie.SO3(base_wxyz), base_pos)
        
        for i, foot_idx in enumerate(foot_indices):
            foot_pose_local = jaxlie.SE3(fk_result[foot_idx])
            foot_pose_world = base_transform @ foot_pose_local
            self.ik_targets[i].position = tuple(foot_pose_world.translation())
        
        self.prev_foot_positions = np.array([t.position for t in self.ik_targets])
        
        # 更新可视化
        self.urdf_vis.update_cfg(self.cfg)
        self._sync_joint_sliders()
        
        # 更新 Ghost
        if self.gui_state["show_ghost"]:
            self._update_ghost(time)
    
    def _update_ghost(self, time: float):
        """更新 Ghost 机器人"""
        offset = self.gui_elements["ghost_offset"].value
        ghost_time = time + offset
        
        if self.gui_state["loop"] and self.animator.duration > 0:
            ghost_time = ghost_time % self.animator.duration
        
        if self.animator.keyframes:
            joints, base_pos, base_wxyz = self.animator.get_state_at_time(ghost_time)
            
            # 更新 Ghost 配置
            ghost_cfg = np.zeros_like(self.cfg)
            for i, name in enumerate(self.actuated_joint_names):
                if name in joints:
                    ghost_cfg[i] = joints[name]
            
            self.ghost_frame.position = tuple(base_pos)
            self.ghost_frame.wxyz = tuple(base_wxyz)
            self.ghost_urdf_vis.update_cfg(ghost_cfg)
    
    def _cfg_to_joint_dict(self, cfg: np.ndarray) -> Dict[str, float]:
        """将配置数组转换为关节字典"""
        return {name: float(cfg[i]) for i, name in enumerate(self.actuated_joint_names)}
    
    def _get_joint_index(self, joint_name: str) -> Optional[int]:
        """获取关节索引（在可驱动关节列表中）"""
        try:
            # 尝试直接查找
            if joint_name in self.actuated_joint_names:
                return self.actuated_joint_names.index(joint_name)
            # 尝试添加 _joint 后缀
            joint_name_with_suffix = joint_name + "_joint"
            if joint_name_with_suffix in self.actuated_joint_names:
                return self.actuated_joint_names.index(joint_name_with_suffix)
            return None
        except ValueError:
            return None
    
    def _sync_joint_sliders(self):
        """同步关节滑块值"""
        for name, slider in self.gui_elements["joint_sliders"].items():
            idx = self._get_joint_index(name)
            if idx is not None:
                slider.value = float(self.cfg[idx])
    
    def run(self):
        """主循环"""
        print("✅ Go2 IK Animator started! Open http://localhost:8080 in your browser.")
        
        last_time = time.time()
        
        while True:
            time.sleep(0.01)  # 100 Hz
            
            now = time.time()
            dt = now - last_time
            last_time = now
            
            # 播放模式
            if self.gui_state["playing"]:
                self.gui_state["time"] += dt * self.gui_state["speed"]
                
                # 循环处理
                if self.gui_state["time"] > self.animator.duration:
                    if self.gui_state["loop"]:
                        self.gui_state["time"] %= self.animator.duration
                    else:
                        self.gui_state["time"] = self.animator.duration
                        self.gui_state["playing"] = False
                        self._update_play_pause_buttons()
                
                # 更新时间滑块
                self.gui_elements["time_slider"].value = self.gui_state["time"]
                
                # 更新机器人状态
                self._update_from_animation(self.gui_state["time"])
                continue
            
            # 手动控制模式
            curr_base_pos = np.array(self.base_gizmo.position)
            curr_base_wxyz = np.array(self.base_gizmo.wxyz)
            base_moved = (
                not np.allclose(curr_base_pos, self.prev_base_pos, atol=1e-4) or
                not np.allclose(curr_base_wxyz, self.prev_base_wxyz, atol=1e-4)
            )
            
            curr_foot_positions = np.array([t.position for t in self.ik_targets])
            feet_moved = not np.allclose(curr_foot_positions, self.prev_foot_positions, atol=1e-4)
            
            # 基座控制模式（新行为：保持足端世界坐标不变，通过IK求解关节角度）
            if base_moved:
                start_ik = time.time()
                
                # 更新机身可视化位置
                self.base_frame.position = curr_base_pos
                self.base_frame.wxyz = curr_base_wxyz
                
                # 获取当前足端的世界坐标（保持不变作为约束）
                foot_world_positions = self.prev_foot_positions.copy()
                
                # 将足端世界坐标转换到新的机身坐标系下
                base_transform = jaxlie.SE3.from_rotation_and_translation(jaxlie.SO3(curr_base_wxyz), curr_base_pos)
                base_transform_inv = base_transform.inverse()
                
                target_positions_base = np.array([
                    base_transform_inv @ jaxlie.SE3.from_rotation_and_translation(
                        jaxlie.SO3.identity(), pos
                    ).translation()
                    for pos in foot_world_positions
                ])
                
                # 用IK求解新的关节角度，使机身移动后的姿态与足端原有位置兼容
                self.cfg = pks.solve_ik_multiple_positions_only(
                    robot=self.robot,
                    target_link_names=self.target_link_names,
                    target_positions=target_positions_base
                )
                
                elapsed_ik = (time.time() - start_ik) * 1000
                self.gui_elements["timing_display"].value = elapsed_ik
                
                # 注意：足端gizmo位置保持不变！（不更新 self.ik_targets[i].position）
                # prev_foot_positions 也保持不变，因为足端世界坐标没有改变
                
                self.prev_base_pos = curr_base_pos.copy()
                self.prev_base_wxyz = curr_base_wxyz.copy()
                self.urdf_vis.update_cfg(self.cfg)
                self._sync_joint_sliders()
            
            # 足部控制模式（IK）
            elif feet_moved and self.gui_state["ik_enabled"]:
                start_ik = time.time()
                
                # 坐标转换：世界 -> 基座
                base_transform = jaxlie.SE3.from_rotation_and_translation(jaxlie.SO3(curr_base_wxyz), curr_base_pos)
                base_transform_inv = base_transform.inverse()
                
                target_positions_base = np.array([
                    base_transform_inv @ jaxlie.SE3.from_rotation_and_translation(
                        jaxlie.SO3.identity(), pos
                    ).translation()
                    for pos in curr_foot_positions
                ])
                
                # IK 求解
                self.cfg = pks.solve_ik_multiple_positions_only(
                    robot=self.robot,
                    target_link_names=self.target_link_names,
                    target_positions=target_positions_base
                )
                
                elapsed_ik = (time.time() - start_ik) * 1000
                self.gui_elements["timing_display"].value = elapsed_ik
                
                self.urdf_vis.update_cfg(self.cfg)
                self.prev_foot_positions = curr_foot_positions.copy()
                self._sync_joint_sliders()


def main():
    app = Go2IKAnimator()
    app.run()


if __name__ == "__main__":
    main()

