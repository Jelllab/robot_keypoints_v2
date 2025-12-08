"""Go2 Foot IK

Control Go2 quadruped robot foot position using Inverse Kinematics with PyRoki.
"""

import time

import jaxlie
import numpy as np
import pyroki as pk
import viser
import yourdfpy
from viser.extras import ViserUrdf

import pyroki_snippets as pks


def main():
    """Main function for Go2 foot IK."""

    # Load Go2 URDF from local path
    import os
    script_dir = os.path.dirname(os.path.abspath(__file__))
    urdf_path = os.path.join(script_dir, "..", "assets", "go2_description", "urdf", "go2_description.urdf")
    
    # Set up filename handler for package:// paths
    go2_package_dir = os.path.dirname(os.path.dirname(urdf_path))  # go2_description folder
    
    def filename_handler(fname):
        """Handle package:// URIs for Go2 meshes."""
        if fname.startswith("package://go2_description/"):
            relative_path = fname.replace("package://go2_description/", "")
            return os.path.join(go2_package_dir, relative_path)
        return fname
    
    urdf = yourdfpy.URDF.load(
        urdf_path, 
        build_scene_graph=True, 
        load_meshes=True,
        filename_handler=filename_handler
    )
    
    # Target links: All four feet
    target_link_names = ["FL_foot", "FR_foot", "RL_foot", "RR_foot"]

    # Create robot.
    robot = pk.Robot.from_urdf(urdf)

    # Set up visualizer.
    server = viser.ViserServer()
    server.scene.add_grid("/ground", width=2, height=2, cell_size=0.1)
    
    # Create base frame (for moving the robot body)
    base_frame = server.scene.add_frame("/base", show_axes=False)
    urdf_vis = ViserUrdf(server, urdf, root_node_name="/base")
    
    # Create interactive controller for the base (robot body center)
    base_gizmo = server.scene.add_transform_controls(
        "/base_control",
        scale=0.15,
        position=(0.0, 0.0, 0.0),  # Center of body
        wxyz=(1, 0, 0, 0)
    )

    # Initial foot positions - Go2 standing pose (relative to base)
    # Format: (x_forward, y_left/right, z_down)
    initial_positions = [
        (0.25, 0.15, -0.25),   # FL: Front Left
        (0.25, -0.15, -0.25),  # FR: Front Right
        (-0.25, 0.15, -0.25),  # RL: Rear Left
        (-0.25, -0.15, -0.25), # RR: Rear Right
    ]
    
    # Create interactive controller for each foot
    ik_targets = []
    for i, (link_name, pos) in enumerate(zip(target_link_names, initial_positions)):
        target = server.scene.add_transform_controls(
            f"/ik_target_{link_name}", 
            scale=0.08,
            position=pos,
            wxyz=(1, 0, 0, 0)
        )
        ik_targets.append(target)
    
    timing_handle = server.gui.add_number("Elapsed (ms)", 0.001, disabled=True)
    
    # Add GUI info
    server.gui.add_markdown(
        """
        ## Go2 Quadruped IK Control
        
        ### 控制模式说明：
        
        **模式1 - 基座控制** (移动大的白色控制器):
        - 移动/旋转机身，**足端世界坐标保持不变**
        - 通过IK自动求解关节角度，腿部自动适应
        - 适合调整机身高度、俯仰、侧倾等
        
        **模式2 - 足部控制** (移动小的彩色控制器):
        - 基座位置固定不动
        - **进行IK计算**，调整关节以达到目标足部位置
        
        ### 足部控制器：
        - **FL_foot**: 前左
        - **FR_foot**: 前右
        - **RL_foot**: 后左
        - **RR_foot**: 后右
        
        **注意**: 仅控制足部位置，方向自由旋转。
        """
    )

    # Initialize joint configuration
    cfg = np.array(robot.joint_var_cls(0).default_factory())
    
    # Update visualizer with initial configuration
    urdf_vis.update_cfg(cfg)

    # Track previous base pose to detect when it changes
    prev_base_pos = np.array(base_gizmo.position)
    prev_base_wxyz = np.array(base_gizmo.wxyz)
    
    # Track previous foot positions to detect when they change
    prev_foot_positions = np.array([target.position for target in ik_targets])

    while True:
        # Add sleep to prevent 100% CPU usage
        time.sleep(0.01)  # 100 Hz update rate
        
        start_time = time.time()
        
        # Check if base has moved
        curr_base_pos = np.array(base_gizmo.position)
        curr_base_wxyz = np.array(base_gizmo.wxyz)
        base_moved = (
            not np.allclose(curr_base_pos, prev_base_pos, atol=1e-4) or
            not np.allclose(curr_base_wxyz, prev_base_wxyz, atol=1e-4)
        )
        
        # Check if any foot has moved
        curr_foot_positions = np.array([target.position for target in ik_targets])
        feet_moved = not np.allclose(curr_foot_positions, prev_foot_positions, atol=1e-4)
        
        # Two modes: base control or foot control
        if base_moved:
            # Base control mode: Move base while keeping foot world positions fixed
            # Use IK to solve joint angles that maintain foot positions
            base_frame.position = curr_base_pos
            base_frame.wxyz = curr_base_wxyz
            
            # Keep foot world positions unchanged (use previous positions as constraints)
            foot_world_positions = prev_foot_positions.copy()
            
            # Transform foot world positions to new base frame for IK
            base_transform = jaxlie.SE3.from_rotation_and_translation(
                jaxlie.SO3(curr_base_wxyz), curr_base_pos
            )
            base_transform_inv = base_transform.inverse()
            
            # Convert world positions to base-relative positions
            target_positions_base = np.array([
                base_transform_inv @ jaxlie.SE3.from_rotation_and_translation(
                    jaxlie.SO3.identity(), pos
                ).translation()
                for pos in foot_world_positions
            ])
            
            # Solve IK with base-relative positions
            cfg = pks.solve_ik_multiple_positions_only(
                robot=robot,
                target_link_names=target_link_names,
                target_positions=target_positions_base,
            )
            
            # Update timing handle
            elapsed_time = time.time() - start_time
            timing_handle.value = 0.99 * timing_handle.value + 0.01 * (elapsed_time * 1000)
            
            # Update visualizer
            urdf_vis.update_cfg(cfg)
            
            # Update base tracking variables (foot positions stay unchanged)
            prev_base_pos = curr_base_pos.copy()
            prev_base_wxyz = curr_base_wxyz.copy()
            # Note: prev_foot_positions stays the same since foot world positions are fixed
            
        elif feet_moved:
            # Foot control mode: Base is fixed, solve IK for feet
            # Collect all target positions (in world frame)
            target_positions = curr_foot_positions
            
            # Transform target positions from world frame to base frame for IK
            base_transform = jaxlie.SE3.from_rotation_and_translation(
                jaxlie.SO3(curr_base_wxyz), curr_base_pos
            )
            base_transform_inv = base_transform.inverse()
            
            # Convert world positions to base-relative positions
            target_positions_base = np.array([
                base_transform_inv @ jaxlie.SE3.from_rotation_and_translation(
                    jaxlie.SO3.identity(), pos
                ).translation()
                for pos in target_positions
            ])
            
            # Solve IK with base-relative positions
            cfg = pks.solve_ik_multiple_positions_only(
                robot=robot,
                target_link_names=target_link_names,
                target_positions=target_positions_base,
            )
            
            # Update timing handle
            elapsed_time = time.time() - start_time
            timing_handle.value = 0.99 * timing_handle.value + 0.01 * (elapsed_time * 1000)
            
            # Update visualizer
            urdf_vis.update_cfg(cfg)
            
            # Update tracking variables
            prev_foot_positions = curr_foot_positions.copy()


if __name__ == "__main__":
    main()

