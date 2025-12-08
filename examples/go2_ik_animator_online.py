"""Go2 IK Animator - Online Version

支持多用户在线访问的 Go2 动画编辑器。
基于原版 go2_ik_animator.py，增加了：
1. 多用户支持（每个客户端独立的编辑器实例）
2. 上传动画到服务器功能
3. 用户标识显示
"""

import json
import os
import sys
import time
import threading
import urllib.request
import urllib.error
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import jaxlie
import numpy as np
import pyroki as pk
import viser
import yourdfpy
from scipy.interpolate import interp1d
from scipy.spatial.transform import Rotation as R, Slerp
from viser.extras import ViserUrdf

# Add parent directory and examples directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pyroki_snippets as pks
from server.config import API_PORT


class Animator:
    """关键帧动画管理器"""
    
    def __init__(self):
        self.keyframes = []
        self.duration = 10.0
        self.interpolation_method = "linear"
        self.needs_update = True
        self.interpolators = {}
    
    def add_keyframe(self, time: float, joints: Dict[str, float], base_pos: np.ndarray, base_wxyz: np.ndarray):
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
        if 0 <= index < len(self.keyframes):
            self.keyframes.pop(index)
            self.needs_update = True
    
    def clear_keyframes(self):
        self.keyframes = []
        self.needs_update = True
    
    def _update_interpolators(self):
        if len(self.keyframes) < 2:
            self.interpolators = {}
            self.needs_update = False
            return
        
        times = np.array([k["time"] for k in self.keyframes])
        
        if self.keyframes:
            joint_names = list(self.keyframes[0]["joints"].keys())
            self.interpolators["joints"] = {}
            for name in joint_names:
                values = np.array([k["joints"][name] for k in self.keyframes])
                self.interpolators["joints"][name] = interp1d(
                    times, values, kind=self.interpolation_method, fill_value="extrapolate"
                )
        
        base_pos_array = np.array([k["base_pos"] for k in self.keyframes])
        self.interpolators["base_pos"] = interp1d(
            times, base_pos_array, axis=0, kind=self.interpolation_method, fill_value="extrapolate"
        )
        
        rotations = R.from_quat([k["base_wxyz"][1:] + [k["base_wxyz"][0]] for k in self.keyframes])
        self.interpolators["base_rot"] = Slerp(times, rotations)
        
        self.needs_update = False
    
    def get_state_at_time(self, time: float) -> Tuple[Dict[str, float], np.ndarray, np.ndarray]:
        if not self.keyframes:
            return {}, np.array([0, 0, 0.3]), np.array([1, 0, 0, 0])
        
        if len(self.keyframes) == 1:
            k = self.keyframes[0]
            return k["joints"], np.array(k["base_pos"]), np.array(k["base_wxyz"])
        
        if self.needs_update:
            self._update_interpolators()
        
        times_arr = np.array([k["time"] for k in self.keyframes])
        t_clamped = np.clip(time, times_arr[0], times_arr[-1])
        
        joints = {}
        for name, func in self.interpolators["joints"].items():
            joints[name] = float(func(time))
        
        base_pos = self.interpolators["base_pos"](time)
        
        base_rot = self.interpolators["base_rot"](t_clamped)
        quat_xyzw = base_rot.as_quat()
        base_wxyz = np.array([quat_xyzw[3], quat_xyzw[0], quat_xyzw[1], quat_xyzw[2]])
        
        return joints, base_pos, base_wxyz
    
    def to_dict(self) -> dict:
        """导出为字典格式"""
        return {
            "duration": self.duration,
            "interpolation_method": self.interpolation_method,
            "keyframes": self.keyframes
        }
    
    def save_to_file(self, filename: str):
        with open(filename, "w") as f:
            json.dump(self.to_dict(), f, indent=2)
    
    def load_from_file(self, filename: str):
        with open(filename, "r") as f:
            data = json.load(f)
        self.duration = data.get("duration", 10.0)
        self.interpolation_method = data.get("interpolation_method", "linear")
        self.keyframes = data.get("keyframes", [])
        self.needs_update = True


@dataclass
class ClientSession:
    """每个客户端的独立会话状态"""
    client_id: int
    username: str = "anonymous"
    
    # Robot state
    cfg: np.ndarray = field(default_factory=lambda: np.zeros(12))
    prev_base_pos: np.ndarray = field(default_factory=lambda: np.array([0.0, 0.0, 0.3]))
    prev_base_wxyz: np.ndarray = field(default_factory=lambda: np.array([1.0, 0.0, 0.0, 0.0]))
    prev_foot_positions: np.ndarray = field(default_factory=lambda: np.zeros((4, 3)))
    
    # GUI state
    playing: bool = False
    time: float = 0.0
    speed: float = 1.0
    loop: bool = True
    ik_enabled: bool = True
    show_ghost: bool = False
    
    # Animator
    animator: Animator = field(default_factory=Animator)
    
    # GUI elements (will be set after creation)
    gui_elements: Dict = field(default_factory=dict)
    
    # Scene elements
    base_frame: any = None
    urdf_vis: any = None
    ghost_frame: any = None
    ghost_urdf_vis: any = None
    base_gizmo: any = None
    ik_targets: List = field(default_factory=list)


class Go2IKAnimatorOnline:
    """支持多用户的在线版 Go2 IK 动画编辑器"""
    
    def __init__(self, port: int = 8080, host: str = "0.0.0.0"):
        self.port = port
        self.host = host
        
        # 加载 URDF
        script_dir = os.path.dirname(os.path.abspath(__file__))
        urdf_path = os.path.join(script_dir, "..", "assets", "go2_description", "urdf", "go2_description.urdf")
        self.go2_package_dir = os.path.join(script_dir, "..", "assets", "go2_description")
        
        def filename_handler(fname):
            if fname.startswith("package://go2_description/"):
                relative_path = fname.replace("package://go2_description/", "")
                return f"{self.go2_package_dir}/{relative_path}"
            return fname
        
        self.urdf = yourdfpy.URDF.load(
            urdf_path,
            build_scene_graph=True,
            load_meshes=True,
            filename_handler=filename_handler
        )
        
        self.robot = pk.Robot.from_urdf(self.urdf)
        self.target_link_names = ["FL_foot", "FR_foot", "RL_foot", "RR_foot"]
        self.actuated_joint_names = [name for name in self.urdf.actuated_joint_names]
        
        # 客户端会话管理
        self.sessions: Dict[int, ClientSession] = {}
        self.sessions_lock = threading.Lock()
        
        # 创建 Viser 服务器
        self.server = viser.ViserServer(host=host, port=port, label="Go2 Animation Platform")
        self.server.gui.configure_theme(control_width="large")
        
        # 设置全局场景
        self.server.scene.add_grid("/ground", width=4, height=4, cell_size=0.2)
        
        # 注册客户端连接回调
        @self.server.on_client_connect
        def on_client_connect(client: viser.ClientHandle):
            self._setup_client(client)
        
        @self.server.on_client_disconnect
        def on_client_disconnect(client: viser.ClientHandle):
            self._cleanup_client(client)
        
        print(f"Total joints in URDF: {len(self.robot.joints.names)}")
        print(f"Actuated joints: {len(self.actuated_joint_names)}")
    
    def _setup_client(self, client: viser.ClientHandle):
        """为新客户端设置独立的编辑器环境"""
        client_id = client.client_id
        
        # 创建会话
        session = ClientSession(client_id=client_id)
        session.cfg = np.array(self.robot.joint_var_cls(0).default_factory())
        
        with self.sessions_lock:
            self.sessions[client_id] = session
        
        # 为该客户端创建独立的场景元素（使用客户端ID作为命名空间）
        prefix = f"/client_{client_id}"
        
        # 机器人可视化
        session.base_frame = client.scene.add_frame(f"{prefix}/base", show_axes=False)
        session.urdf_vis = ViserUrdf(client, self.urdf, root_node_name=f"{prefix}/base")
        
        # Ghost 机器人
        session.ghost_frame = client.scene.add_frame(f"{prefix}/ghost", show_axes=False)
        session.ghost_urdf_vis = ViserUrdf(
            client, self.urdf, root_node_name=f"{prefix}/ghost",
            mesh_color_override=(0.8, 0.5, 0.5, 0.3)
        )
        session.ghost_frame.visible = False
        
        # 基座控制
        session.base_gizmo = client.scene.add_transform_controls(
            f"{prefix}/base_control",
            scale=0.15,
            position=(0.0, 0.0, 0.3),
            wxyz=(1, 0, 0, 0)
        )
        
        # 足部控制器
        initial_positions = [
            (0.25, 0.15, 0.05),
            (0.25, -0.15, 0.05),
            (-0.25, 0.15, 0.05),
            (-0.25, -0.15, 0.05),
        ]
        session.ik_targets = []
        for link_name, pos in zip(self.target_link_names, initial_positions):
            target = client.scene.add_transform_controls(
                f"{prefix}/ik_target_{link_name}",
                scale=0.08,
                position=pos,
                wxyz=(1, 0, 0, 0)
            )
            session.ik_targets.append(target)
        
        # 初始化状态
        session.prev_base_pos = np.array(session.base_gizmo.position)
        session.prev_base_wxyz = np.array(session.base_gizmo.wxyz)
        session.prev_foot_positions = np.array([t.position for t in session.ik_targets])
        
        # 创建 GUI
        self._setup_client_gui(client, session)
        
        # 更新可视化
        session.urdf_vis.update_cfg(session.cfg)
        
        print(f"✅ Client {client_id} connected")
    
    def _cleanup_client(self, client: viser.ClientHandle):
        """清理断开连接的客户端"""
        client_id = client.client_id
        with self.sessions_lock:
            if client_id in self.sessions:
                del self.sessions[client_id]
        print(f"👋 Client {client_id} disconnected")
    
    def _setup_client_gui(self, client: viser.ClientHandle, session: ClientSession):
        """为客户端设置 GUI"""
        gui = session.gui_elements
        
        # 用户信息区域
        with client.gui.add_folder("👤 用户信息"):
            gui["username_input"] = client.gui.add_text("您的名字", initial_value="anonymous")
            gui["user_info"] = client.gui.add_markdown("*请输入您的名字以标识您的作品*")
            
            @gui["username_input"].on_update
            def _(event):
                session.username = event.target.value
                gui["user_info"].content = f"**当前用户**: {session.username}"
        
        tabs = client.gui.add_tab_group()
        
        # Timeline Tab
        with tabs.add_tab("Timeline", icon=viser.Icon.CLOCK):
            self._setup_timeline_tab(client, session)
        
        # Control Tab
        with tabs.add_tab("Control", icon=viser.Icon.ADJUSTMENTS):
            self._setup_control_tab(client, session)
        
        # File Tab
        with tabs.add_tab("File", icon=viser.Icon.FOLDER):
            self._setup_file_tab(client, session)
    
    def _setup_timeline_tab(self, client: viser.ClientHandle, session: ClientSession):
        """时间轴控制"""
        gui = session.gui_elements
        
        with client.gui.add_folder("Playback"):
            gui["play_btn"] = client.gui.add_button("▶ Play", icon=viser.Icon.PLAYER_PLAY)
            gui["pause_btn"] = client.gui.add_button("⏸ Pause", icon=viser.Icon.PLAYER_PAUSE, visible=False)
            gui["stop_btn"] = client.gui.add_button("⏹ Stop", icon=viser.Icon.PLAYER_STOP)
            
            gui["loop_check"] = client.gui.add_checkbox("Loop", initial_value=True)
            gui["speed_slider"] = client.gui.add_slider("Speed", min=0.1, max=3.0, step=0.1, initial_value=1.0)
            gui["time_slider"] = client.gui.add_slider("Time", min=0.0, max=10.0, step=0.01, initial_value=0.0)
            gui["duration_input"] = client.gui.add_number("Duration (s)", initial_value=10.0, min=0.5, max=60.0)
            gui["interp_dropdown"] = client.gui.add_dropdown(
                "Interpolation",
                options=["linear", "cubic", "quadratic"],
                initial_value="linear"
            )
            
            @gui["play_btn"].on_click
            def _(_):
                session.playing = True
                self._update_play_pause_buttons(session)
            
            @gui["pause_btn"].on_click
            def _(_):
                session.playing = False
                self._update_play_pause_buttons(session)
            
            @gui["stop_btn"].on_click
            def _(_):
                session.playing = False
                session.time = 0.0
                gui["time_slider"].value = 0.0
                self._update_play_pause_buttons(session)
            
            @gui["loop_check"].on_update
            def _(event):
                session.loop = event.target.value
            
            @gui["speed_slider"].on_update
            def _(event):
                session.speed = event.target.value
            
            @gui["time_slider"].on_update
            def _(event):
                if not session.playing:
                    session.time = event.target.value
                    self._update_from_animation(session, event.target.value)
            
            @gui["duration_input"].on_update
            def _(event):
                session.animator.duration = event.target.value
                gui["time_slider"].max = event.target.value
            
            @gui["interp_dropdown"].on_update
            def _(event):
                session.animator.interpolation_method = event.target.value
                session.animator.needs_update = True
        
        with client.gui.add_folder("Keyframes"):
            gui["add_keyframe_btn"] = client.gui.add_button("➕ Add Keyframe", icon=viser.Icon.PLUS)
            gui["update_keyframe_btn"] = client.gui.add_button("🔄 Update Selected", icon=viser.Icon.REFRESH)
            gui["delete_keyframe_btn"] = client.gui.add_button("🗑 Delete Selected", icon=viser.Icon.TRASH, color="red")
            gui["clear_all_btn"] = client.gui.add_button("Clear All", icon=viser.Icon.TRASH)
            
            gui["keyframe_selector"] = client.gui.add_dropdown("Select Keyframe", options=["None"], initial_value="None")
            gui["keyframe_info"] = client.gui.add_text("Keyframes", initial_value="Count: 0")
            
            @gui["add_keyframe_btn"].on_click
            def _(_):
                t = session.time
                joints = self._cfg_to_joint_dict(session.cfg)
                session.animator.add_keyframe(t, joints, session.prev_base_pos, session.prev_base_wxyz)
                self._update_keyframe_list(session)
                print(f"✅ Client {session.client_id}: Added keyframe at {t:.2f}s")
            
            @gui["update_keyframe_btn"].on_click
            def _(_):
                if gui["keyframe_selector"].value == "None":
                    return
                try:
                    t = float(gui["keyframe_selector"].value.replace("s", ""))
                    joints = self._cfg_to_joint_dict(session.cfg)
                    session.animator.add_keyframe(t, joints, session.prev_base_pos, session.prev_base_wxyz)
                except ValueError:
                    pass
            
            @gui["delete_keyframe_btn"].on_click
            def _(_):
                if gui["keyframe_selector"].value == "None":
                    return
                try:
                    t = float(gui["keyframe_selector"].value.replace("s", ""))
                    idx = next((i for i, k in enumerate(session.animator.keyframes) if np.isclose(k["time"], t, atol=0.01)), None)
                    if idx is not None:
                        session.animator.remove_keyframe(idx)
                        self._update_keyframe_list(session)
                except ValueError:
                    pass
            
            @gui["clear_all_btn"].on_click
            def _(_):
                session.animator.clear_keyframes()
                self._update_keyframe_list(session)
            
            @gui["keyframe_selector"].on_update
            def _(event):
                if event.target.value == "None":
                    return
                try:
                    t = float(event.target.value.replace("s", ""))
                    if not session.playing:
                        session.time = t
                        gui["time_slider"].value = t
                        self._update_from_animation(session, t)
                except ValueError:
                    pass
        
        with client.gui.add_folder("Ghost"):
            gui["ghost_check"] = client.gui.add_checkbox("Show Ghost", initial_value=False)
            gui["ghost_offset"] = client.gui.add_slider("Time Offset", min=-2.0, max=2.0, step=0.05, initial_value=-0.2)
            
            @gui["ghost_check"].on_update
            def _(event):
                session.show_ghost = event.target.value
                session.ghost_frame.visible = event.target.value
            
            @gui["ghost_offset"].on_update
            def _(event):
                if session.show_ghost:
                    self._update_ghost(session, session.time)
    
    def _setup_control_tab(self, client: viser.ClientHandle, session: ClientSession):
        """控制设置"""
        gui = session.gui_elements
        
        with client.gui.add_folder("IK Settings"):
            gui["ik_enabled"] = client.gui.add_checkbox("Enable IK", initial_value=True)
            gui["timing_display"] = client.gui.add_number("IK Time (ms)", initial_value=0.0, disabled=True)
            
            @gui["ik_enabled"].on_update
            def _(event):
                session.ik_enabled = event.target.value
            
            client.gui.add_markdown(
                """
                ### 控制模式说明：
                
                **基座控制** (大白色控制器):
                - 移动/旋转机身，足端保持不变
                - IK 自动求解关节角度
                
                **足部控制** (小彩色控制器):
                - 基座固定，控制足端位置
                - IK 求解关节角度
                """
            )
        
        with client.gui.add_folder("Joint Controls"):
            gui["joint_sliders"] = {}
            gui["reset_all_btn"] = client.gui.add_button("Reset All Joints", icon=viser.Icon.ROTATE_2)
            
            @gui["reset_all_btn"].on_click
            def _(_):
                session.cfg = np.array(self.robot.joint_var_cls(0).default_factory())
                session.urdf_vis.update_cfg(session.cfg)
                self._sync_joint_sliders(session)
            
            legs = ["FL", "FR", "RL", "RR"]
            joint_types = ["hip", "thigh", "calf"]
            
            for leg in legs:
                with client.gui.add_folder(f"{leg} Leg"):
                    for jtype in joint_types:
                        joint_idx = self._get_joint_index(f"{leg}_{jtype}")
                        if joint_idx is not None:
                            slider = client.gui.add_slider(
                                jtype,
                                min=-3.14,
                                max=3.14,
                                step=0.01,
                                initial_value=session.cfg[joint_idx]
                            )
                            gui["joint_sliders"][f"{leg}_{jtype}"] = slider
                            
                            def make_slider_callback(idx, sess):
                                def callback(event):
                                    if not sess.playing:
                                        sess.cfg[idx] = event.target.value
                                        sess.urdf_vis.update_cfg(sess.cfg)
                                return callback
                            
                            slider.on_update(make_slider_callback(joint_idx, session))
    
    def _setup_file_tab(self, client: viser.ClientHandle, session: ClientSession):
        """文件操作"""
        gui = session.gui_elements
        
        with client.gui.add_folder("📤 上传到服务器"):
            gui["anim_name_input"] = client.gui.add_text("动画名称", initial_value="my_animation")
            gui["upload_btn"] = client.gui.add_button("🚀 上传动画", color="green")
            gui["upload_status"] = client.gui.add_markdown("*点击上传按钮将动画保存到服务器*")
            
            @gui["upload_btn"].on_click
            def _(_):
                if not session.animator.keyframes:
                    gui["upload_status"].content = "❌ **错误**: 请先添加至少一个关键帧"
                    return
                
                gui["upload_status"].content = "⏳ 正在上传..."
                
                try:
                    # 准备上传数据
                    upload_data = {
                        "name": gui["anim_name_input"].value,
                        "animation": session.animator.to_dict()
                    }
                    
                    # 发送到 API
                    req = urllib.request.Request(
                        f"http://localhost:{API_PORT}/api/upload",
                        data=json.dumps(upload_data).encode('utf-8'),
                        headers={
                            'Content-Type': 'application/json',
                            'X-Username': session.username,
                            'X-Auth-Token': 'go2animation2024'  # 使用配置的密码
                        },
                        method='POST'
                    )
                    
                    with urllib.request.urlopen(req, timeout=10) as response:
                        result = json.loads(response.read().decode('utf-8'))
                        if result.get('success'):
                            gui["upload_status"].content = f"✅ **上传成功!**\n\n动画已保存到服务器"
                            print(f"✅ Client {session.client_id} ({session.username}): Uploaded animation")
                        else:
                            gui["upload_status"].content = f"❌ **上传失败**: {result.get('error', 'Unknown error')}"
                
                except urllib.error.URLError as e:
                    gui["upload_status"].content = f"❌ **网络错误**: {str(e)}"
                except Exception as e:
                    gui["upload_status"].content = f"❌ **错误**: {str(e)}"
        
        with client.gui.add_folder("💾 本地保存/加载"):
            gui["filename_input"] = client.gui.add_text("Filename", initial_value="go2_animation.json")
            gui["save_btn"] = client.gui.add_button("💾 Save Local", icon=viser.Icon.DEVICE_FLOPPY)
            gui["load_btn"] = client.gui.add_button("📂 Load Local", icon=viser.Icon.FOLDER_OPEN)
            
            @gui["save_btn"].on_click
            def _(_):
                filename = gui["filename_input"].value
                try:
                    session.animator.save_to_file(filename)
                    print(f"✅ Saved animation to {filename}")
                except Exception as e:
                    print(f"❌ Error saving: {e}")
            
            @gui["load_btn"].on_click
            def _(_):
                filename = gui["filename_input"].value
                try:
                    session.animator.load_from_file(filename)
                    self._update_keyframe_list(session)
                    gui["duration_input"].value = session.animator.duration
                    gui["interp_dropdown"].value = session.animator.interpolation_method
                    print(f"✅ Loaded animation from {filename}")
                except Exception as e:
                    print(f"❌ Error loading: {e}")
    
    def _update_play_pause_buttons(self, session: ClientSession):
        gui = session.gui_elements
        gui["play_btn"].visible = not session.playing
        gui["pause_btn"].visible = session.playing
    
    def _update_keyframe_list(self, session: ClientSession):
        gui = session.gui_elements
        count = len(session.animator.keyframes)
        gui["keyframe_info"].value = f"Count: {count}"
        
        if count == 0:
            gui["keyframe_selector"].options = ["None"]
            gui["keyframe_selector"].value = "None"
        else:
            options = [f"{k['time']:.2f}s" for k in session.animator.keyframes]
            gui["keyframe_selector"].options = options
    
    def _update_from_animation(self, session: ClientSession, time: float):
        if not session.animator.keyframes:
            return
        
        joints, base_pos, base_wxyz = session.animator.get_state_at_time(time)
        
        for i, name in enumerate(self.actuated_joint_names):
            if name in joints:
                session.cfg[i] = joints[name]
        
        session.prev_base_pos = base_pos
        session.prev_base_wxyz = base_wxyz
        session.base_gizmo.position = tuple(base_pos)
        session.base_gizmo.wxyz = tuple(base_wxyz)
        session.base_frame.position = tuple(base_pos)
        session.base_frame.wxyz = tuple(base_wxyz)
        
        fk_result = self.robot.forward_kinematics(session.cfg)
        foot_indices = [self.robot.links.names.index(name) for name in self.target_link_names]
        base_transform = jaxlie.SE3.from_rotation_and_translation(jaxlie.SO3(base_wxyz), base_pos)
        
        for i, foot_idx in enumerate(foot_indices):
            foot_pose_local = jaxlie.SE3(fk_result[foot_idx])
            foot_pose_world = base_transform @ foot_pose_local
            session.ik_targets[i].position = tuple(foot_pose_world.translation())
        
        session.prev_foot_positions = np.array([t.position for t in session.ik_targets])
        
        session.urdf_vis.update_cfg(session.cfg)
        self._sync_joint_sliders(session)
        
        if session.show_ghost:
            self._update_ghost(session, time)
    
    def _update_ghost(self, session: ClientSession, time: float):
        gui = session.gui_elements
        offset = gui["ghost_offset"].value
        ghost_time = time + offset
        
        if session.loop and session.animator.duration > 0:
            ghost_time = ghost_time % session.animator.duration
        
        if session.animator.keyframes:
            joints, base_pos, base_wxyz = session.animator.get_state_at_time(ghost_time)
            
            ghost_cfg = np.zeros_like(session.cfg)
            for i, name in enumerate(self.actuated_joint_names):
                if name in joints:
                    ghost_cfg[i] = joints[name]
            
            session.ghost_frame.position = tuple(base_pos)
            session.ghost_frame.wxyz = tuple(base_wxyz)
            session.ghost_urdf_vis.update_cfg(ghost_cfg)
    
    def _cfg_to_joint_dict(self, cfg: np.ndarray) -> Dict[str, float]:
        return {name: float(cfg[i]) for i, name in enumerate(self.actuated_joint_names)}
    
    def _get_joint_index(self, joint_name: str) -> Optional[int]:
        try:
            if joint_name in self.actuated_joint_names:
                return self.actuated_joint_names.index(joint_name)
            joint_name_with_suffix = joint_name + "_joint"
            if joint_name_with_suffix in self.actuated_joint_names:
                return self.actuated_joint_names.index(joint_name_with_suffix)
            return None
        except ValueError:
            return None
    
    def _sync_joint_sliders(self, session: ClientSession):
        gui = session.gui_elements
        for name, slider in gui.get("joint_sliders", {}).items():
            idx = self._get_joint_index(name)
            if idx is not None:
                slider.value = float(session.cfg[idx])
    
    def _process_client(self, session: ClientSession, dt: float):
        """处理单个客户端的更新"""
        gui = session.gui_elements
        
        # 播放模式
        if session.playing:
            session.time += dt * session.speed
            
            if session.time > session.animator.duration:
                if session.loop:
                    session.time %= session.animator.duration
                else:
                    session.time = session.animator.duration
                    session.playing = False
                    self._update_play_pause_buttons(session)
            
            gui["time_slider"].value = session.time
            self._update_from_animation(session, session.time)
            return
        
        # 手动控制模式
        curr_base_pos = np.array(session.base_gizmo.position)
        curr_base_wxyz = np.array(session.base_gizmo.wxyz)
        base_moved = (
            not np.allclose(curr_base_pos, session.prev_base_pos, atol=1e-4) or
            not np.allclose(curr_base_wxyz, session.prev_base_wxyz, atol=1e-4)
        )
        
        curr_foot_positions = np.array([t.position for t in session.ik_targets])
        feet_moved = not np.allclose(curr_foot_positions, session.prev_foot_positions, atol=1e-4)
        
        if base_moved:
            start_ik = time.time()
            
            session.base_frame.position = curr_base_pos
            session.base_frame.wxyz = curr_base_wxyz
            
            foot_world_positions = session.prev_foot_positions.copy()
            
            base_transform = jaxlie.SE3.from_rotation_and_translation(jaxlie.SO3(curr_base_wxyz), curr_base_pos)
            base_transform_inv = base_transform.inverse()
            
            target_positions_base = np.array([
                base_transform_inv @ jaxlie.SE3.from_rotation_and_translation(
                    jaxlie.SO3.identity(), pos
                ).translation()
                for pos in foot_world_positions
            ])
            
            session.cfg = pks.solve_ik_multiple_positions_only(
                robot=self.robot,
                target_link_names=self.target_link_names,
                target_positions=target_positions_base
            )
            
            elapsed_ik = (time.time() - start_ik) * 1000
            gui["timing_display"].value = elapsed_ik
            
            session.prev_base_pos = curr_base_pos.copy()
            session.prev_base_wxyz = curr_base_wxyz.copy()
            session.urdf_vis.update_cfg(session.cfg)
            self._sync_joint_sliders(session)
        
        elif feet_moved and session.ik_enabled:
            start_ik = time.time()
            
            base_transform = jaxlie.SE3.from_rotation_and_translation(jaxlie.SO3(curr_base_wxyz), curr_base_pos)
            base_transform_inv = base_transform.inverse()
            
            target_positions_base = np.array([
                base_transform_inv @ jaxlie.SE3.from_rotation_and_translation(
                    jaxlie.SO3.identity(), pos
                ).translation()
                for pos in curr_foot_positions
            ])
            
            session.cfg = pks.solve_ik_multiple_positions_only(
                robot=self.robot,
                target_link_names=self.target_link_names,
                target_positions=target_positions_base
            )
            
            elapsed_ik = (time.time() - start_ik) * 1000
            gui["timing_display"].value = elapsed_ik
            
            session.urdf_vis.update_cfg(session.cfg)
            session.prev_foot_positions = curr_foot_positions.copy()
            self._sync_joint_sliders(session)
    
    def run(self):
        """主循环"""
        print(f"✅ Go2 IK Animator Online started!")
        print(f"📍 Open http://{self.host}:{self.port} in your browser")
        
        last_time = time.time()
        
        while True:
            time.sleep(0.01)  # 100 Hz
            
            now = time.time()
            dt = now - last_time
            last_time = now
            
            # 处理所有客户端
            with self.sessions_lock:
                for client_id, session in list(self.sessions.items()):
                    try:
                        self._process_client(session, dt)
                    except Exception as e:
                        print(f"Error processing client {client_id}: {e}")


def main():
    """主入口"""
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--host", type=str, default="0.0.0.0")
    args = parser.parse_args()
    
    app = Go2IKAnimatorOnline(port=args.port, host=args.host)
    app.run()


if __name__ == "__main__":
    main()

