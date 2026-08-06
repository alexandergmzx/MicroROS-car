"""Tests pinning the five defects this node shipped with.

Each test names the bug it guards, because the original code produced output that looked
plausible -- points in roughly the right shape -- while being wrong in ways only a
geometric assertion catches.
"""
import math

import pytest

from laserscan_to_point_publisher.laserscan_to_point_publish import laserscan_to_points


def test_first_point_lands_at_angle_min():
    """Bug 1: angle_min was never passed; the increment was passed twice."""
    # A single return of 2 m at angle_min = -pi/2 must land on -y.
    path = laserscan_to_points([2.0], angle_min=-math.pi / 2, angle_increment=0.1)
    assert len(path.poses) == 1
    p = path.poses[0].pose.position
    assert p.x == pytest.approx(0.0, abs=1e-9)
    assert p.y == pytest.approx(-2.0, abs=1e-9)


def test_angles_advance_by_increment():
    inc = math.pi / 2
    path = laserscan_to_points([1.0, 1.0, 1.0], angle_min=0.0, angle_increment=inc)
    xs = [q.pose.position.x for q in path.poses]
    ys = [q.pose.position.y for q in path.poses]
    assert xs[0] == pytest.approx(1.0) and ys[0] == pytest.approx(0.0)   # 0
    assert xs[1] == pytest.approx(0.0) and ys[1] == pytest.approx(1.0)   # +90
    assert xs[2] == pytest.approx(-1.0) and ys[2] == pytest.approx(0.0)  # +180


def test_no_hidden_135_offset():
    """Bug 2: the original added 135 RADIANS to every angle."""
    path = laserscan_to_points([1.0], angle_min=0.0, angle_increment=0.1)
    p = path.poses[0].pose.position
    # Straight ahead must be straight ahead.
    assert p.x == pytest.approx(1.0, abs=1e-9)
    assert p.y == pytest.approx(0.0, abs=1e-9)


def test_angle_offset_is_opt_in_and_in_radians():
    path = laserscan_to_points([1.0], angle_min=0.0, angle_increment=0.1,
                               angle_offset=math.pi / 2)
    p = path.poses[0].pose.position
    assert p.x == pytest.approx(0.0, abs=1e-9)
    assert p.y == pytest.approx(1.0, abs=1e-9)


def test_headers_are_populated():
    """Bug 3: neither the Path nor its poses carried a frame."""
    path = laserscan_to_points([1.0, 2.0], angle_min=0.0, angle_increment=0.1,
                               frame_id='laser_frame')
    assert path.header.frame_id == 'laser_frame'
    assert all(q.header.frame_id == 'laser_frame' for q in path.poses)


def test_invalid_returns_are_skipped_not_placed_at_the_origin():
    """NaN/inf must not become points at (0,0), which would read as an obstacle
    sitting on top of the robot."""
    path = laserscan_to_points(
        [float('nan'), float('inf'), 0.0, 1.5],
        angle_min=0.0, angle_increment=math.pi / 8, range_min=0.02, range_max=12.0)
    assert len(path.poses) == 1
    assert path.poses[0].pose.position.x == pytest.approx(
        1.5 * math.cos(3 * math.pi / 8), abs=1e-9)


def test_out_of_range_returns_skipped():
    path = laserscan_to_points([0.001, 50.0, 3.0], angle_min=0.0, angle_increment=0.1,
                               range_min=0.02, range_max=12.0)
    assert len(path.poses) == 1


def test_orientation_is_valid_quaternion():
    path = laserscan_to_points([1.0], angle_min=0.0, angle_increment=0.1)
    o = path.poses[0].pose.orientation
    assert (o.x, o.y, o.z, o.w) == (0.0, 0.0, 0.0, 1.0)


def test_full_360_scan_shape():
    n = 360
    inc = 2 * math.pi / n
    path = laserscan_to_points([1.0] * n, angle_min=-math.pi, angle_increment=inc)
    assert len(path.poses) == n
    # Every point on the unit circle.
    for q in path.poses:
        r = math.hypot(q.pose.position.x, q.pose.position.y)
        assert r == pytest.approx(1.0, abs=1e-9)
