"""
Solves IK problem with position-only constraint (no orientation).
"""

import jax
import jax.numpy as jnp
import jax_dataclasses as jdc
import jaxlie
import jaxls
import numpy as onp
import pyroki as pk


def solve_ik_position_only(
    robot: pk.Robot,
    target_link_name: str,
    target_position: onp.ndarray,
) -> onp.ndarray:
    """
    Solves IK problem with only position constraint.
    The orientation of the target link is free to rotate.

    Args:
        robot: PyRoKi Robot.
        target_link_name: String name of the link to be controlled.
        target_position: onp.ndarray. Target position.

    Returns:
        cfg: onp.ndarray. Shape: (robot.joints.num_actuated_joints,).
    """
    assert target_position.shape == (3,)
    target_link_index = robot.links.names.index(target_link_name)
    cfg = _solve_ik_jax(
        robot,
        jnp.array(target_link_index),
        jnp.array(target_position),
    )

    return onp.array(cfg)


@jdc.jit
def _solve_ik_jax(
    robot: pk.Robot,
    target_link_index: jax.Array,
    target_position: jax.Array,
) -> jax.Array:
    joint_var = robot.joint_var_cls(0)
    
    # Use identity orientation (doesn't matter since ori_weight=0.0)
    target_pose = jaxlie.SE3.from_rotation_and_translation(
        jaxlie.SO3.identity(), target_position
    )
    
    factors = [
        pk.costs.pose_cost_analytic_jac(
            robot,
            joint_var,
            target_pose,
            target_link_index,
            pos_weight=50.0,
            ori_weight=0.0,  # Zero orientation weight = position-only IK
        ),
        pk.costs.limit_cost(
            robot,
            joint_var,
            weight=100.0,
        ),
    ]
    sol = (
        jaxls.LeastSquaresProblem(factors, [joint_var])
        .analyze()
        .solve(
            verbose=False,
            linear_solver="dense_cholesky",
            trust_region=jaxls.TrustRegionConfig(lambda_initial=1.0),
        )
    )
    return sol[joint_var]

