"""
Solves IK problem with multiple position-only constraints (no orientation).
"""

from typing import Sequence

import jax
import jax.numpy as jnp
import jax_dataclasses as jdc
import jaxlie
import jaxls
import numpy as onp
import pyroki as pk


def solve_ik_multiple_positions_only(
    robot: pk.Robot,
    target_link_names: Sequence[str],
    target_positions: onp.ndarray,
) -> onp.ndarray:
    """
    Solves IK problem with only position constraints for multiple links.
    The orientations of the target links are free to rotate.

    Args:
        robot: PyRoKi Robot.
        target_link_names: Sequence[str]. List of link names to be controlled.
        target_positions: onp.ndarray. Shape: (num_targets, 3). Target positions.

    Returns:
        cfg: onp.ndarray. Shape: (robot.joints.num_actuated_joints,).
    """
    num_targets = len(target_link_names)
    assert target_positions.shape == (num_targets, 3)
    target_link_indices = [robot.links.names.index(name) for name in target_link_names]

    cfg = _solve_ik_jax(
        robot,
        jnp.array(target_positions),
        jnp.array(target_link_indices),
    )
    assert cfg.shape == (robot.joints.num_actuated_joints,)

    return onp.array(cfg)


@jdc.jit
def _solve_ik_jax(
    robot: pk.Robot,
    target_positions: jax.Array,
    target_link_indices: jax.Array,
) -> jax.Array:
    JointVar = robot.joint_var_cls

    # Create target poses with identity orientations (doesn't matter since ori_weight=0.0)
    batch_size = target_positions.shape[0]
    identity_rotations = jaxlie.SO3.identity().as_matrix()
    identity_rotations = jnp.tile(identity_rotations[None, ...], (batch_size, 1, 1))
    
    target_pose = jaxlie.SE3.from_rotation_and_translation(
        jaxlie.SO3.from_matrix(identity_rotations),
        target_positions
    )
    batch_axes = target_pose.get_batch_axes()

    factors = [
        pk.costs.pose_cost_analytic_jac(
            jax.tree.map(lambda x: x[None], robot),
            JointVar(jnp.full(batch_axes, 0)),
            target_pose,
            target_link_indices,
            pos_weight=50.0,
            ori_weight=0.0,  # Zero orientation weight = position-only IK
        ),
        pk.costs.rest_cost(
            JointVar(0),
            rest_pose=JointVar.default_factory(),
            weight=1.0,
        ),
        pk.costs.limit_cost(
            robot,
            JointVar(0),
            jnp.array([100.0] * robot.joints.num_joints),
        ),
    ]
    sol = (
        jaxls.LeastSquaresProblem(factors, [JointVar(0)])
        .analyze()
        .solve(
            verbose=False,
            linear_solver="dense_cholesky",
            trust_region=jaxls.TrustRegionConfig(lambda_initial=10.0),
        )
    )
    return sol[JointVar(0)]

