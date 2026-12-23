"""Fast closed-form IK: exact, quick, and works for a new arm from a few numbers."""

import math
import time

import numpy as np
import pytest

from retarget.fastik import FastIK, chain_from_urdf_text, planar_arm_urdf, robotonic_v4_urdf
from retarget.kinematics import SerialChain


def _level_poses(chain, fast, roll, n, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    while len(out) < n:
        q = rng.uniform(chain.lower, chain.upper)
        q[4] = roll * fast.s_roll
        q[3] = (fast.psi0 - fast.s_plane[0] * q[1] - fast.s_plane[1] * q[2]) / fast.s_plane[2]
        if chain.lower[3] <= q[3] <= chain.upper[3]:
            out.append(q)
    return out


ARMS = {"so101": None, "placeholder": planar_arm_urdf, "robotonic_v4": robotonic_v4_urdf}


@pytest.mark.parametrize("arm", list(ARMS))
@pytest.mark.parametrize("roll", [0.0, math.pi / 2, -1.0])
def test_exact_against_urdf(arm, roll):
    chain = SerialChain.from_urdf() if ARMS[arm] is None else chain_from_urdf_text(ARMS[arm]())
    fast = FastIK(chain)
    for q in _level_poses(chain, fast, roll, 200):
        p = chain.fk(q)[:3, 3]
        assert np.allclose(fast.fk(q), p, atol=2e-5)  # fast FK = URDF FK
        sol = np.array(fast.solve(*p, 0.0, roll, q_prev=q))
        assert np.linalg.norm(chain.fk(sol)[:3, 3] - p) < 2e-5  # reaches the point (20 um)
        assert abs(fast.pitch_of(sol)) < 1e-6  # fingers level


def test_picks_the_answer_nearest_the_last_pose():
    chain = SerialChain.from_urdf()
    fast = FastIK(chain)
    for q in _level_poses(chain, fast, math.pi / 2, 100, seed=1):
        sol = np.array(fast.solve(*chain.fk(q)[:3, 3], 0.0, math.pi / 2, q_prev=q))
        assert np.abs(sol - q).max() < 1e-3  # same branch as where the arm already is: no flips mid-move


def test_out_of_reach_is_reported_by_fk():
    fast = FastIK(SerialChain.from_urdf())
    q = fast.solve(2.0, 0.0, 0.1, 0.0, 0.0)
    assert math.dist(fast.fk(q), (2.0, 0.0, 0.1)) > 1.0


def test_fast_enough_for_a_50_hz_loop_on_a_jetson():
    fast = FastIK(SerialChain.from_urdf())
    t0 = time.perf_counter()
    for i in range(2000):
        fast.solve(0.25 + 0.0001 * (i % 100), 0.05, 0.1, 0.0, math.pi / 2)
    per = (time.perf_counter() - t0) / 2000
    assert per < 2e-4  # 0.2 ms even on a slow CI box (measured ~7 us); one 50 Hz tick is 20 ms


def test_robotonic_v4_matches_the_cad_numbers():
    chain = chain_from_urdf_text(robotonic_v4_urdf())
    tcp = chain.fk(np.zeros(5))[:3, 3]
    assert np.allclose(tcp, [0.170 + 0.208, 0.0, 0.415], atol=1e-9)  # wrist pitch (170, 0, 415) + 208 mm to the grip point
    fast = FastIK(chain)
    assert abs(fast.A - 0.200) < 1e-9 and abs(fast.B - 0.170) < 1e-9
