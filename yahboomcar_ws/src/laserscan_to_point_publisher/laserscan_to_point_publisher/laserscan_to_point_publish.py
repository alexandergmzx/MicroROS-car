#!/usr/bin/env python3
"""Convert /scan into a Path of points for visualisation.

Vendor node, repaired. Five defects were present as shipped, all of which produced
plausible-looking but wrong output:

  1. `laserscan_to_points(laserscan, angle_increment, angle_increment)` passed the
     increment twice, so `angle_min` -- computed on the line above -- never reached the
     conversion. Every scan started from the wrong angle.
  2. `math.cos(angle + 135)` added 135 RADIANS (~7735 degrees) to each angle. Almost
     certainly meant as a degrees offset for a particular lidar mounting. It is now a
     parameter, in radians, defaulting to 0.0 -- the URDF places `laser_frame` aligned
     with `base_link`, so no offset is correct here.
  3. Neither the Path nor its PoseStamped entries carried a header, so nothing
     downstream could place the points in any frame.
  4. `robot_pose_publisher.destroy_node()` referenced an undefined name and raised on
     shutdown.
  5. The node called itself `robot_pose_publisher`, colliding with the real node of
     that name in the `robot_pose_publisher_ros2` package.
"""
import math

import rclpy
from geometry_msgs.msg import PoseStamped
from nav_msgs.msg import Path
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan


def laserscan_to_points(ranges, angle_min, angle_increment, frame_id='laser_frame',
                        stamp=None, angle_offset=0.0, range_min=0.0, range_max=float('inf')):
    """LaserScan ranges -> Path of PoseStamped, in the scanner's own frame.

    Free of ROS node state so it can be unit-tested directly. Invalid returns (NaN, inf,
    or outside [range_min, range_max]) are skipped rather than emitted as points at the
    origin, which would otherwise appear as a phantom obstacle on top of the robot.
    """
    path = Path()
    path.header.frame_id = frame_id
    if stamp is not None:
        path.header.stamp = stamp

    poses = []
    angle = angle_min + angle_offset
    for distance in ranges:
        if distance is None or not math.isfinite(distance) \
                or distance < range_min or distance > range_max:
            angle += angle_increment
            continue
        pose = PoseStamped()
        pose.header.frame_id = frame_id
        if stamp is not None:
            pose.header.stamp = stamp
        pose.pose.position.x = distance * math.cos(angle)
        pose.pose.position.y = distance * math.sin(angle)
        pose.pose.orientation.w = 1.0
        poses.append(pose)
        angle += angle_increment
    path.poses = poses
    return path


class LaserscanToPointPublish(Node):

    def __init__(self):
        super().__init__('laserscan_to_point_publisher')
        self.declare_parameter('angle_offset', 0.0)
        self.declare_parameter('frame_id', '')   # '' = use the incoming scan's frame

        self.subscription = self.create_subscription(
            LaserScan, '/scan', self.laserscan_callback, qos_profile_sensor_data)
        self.scan_point_publisher = self.create_publisher(Path, '/scan_points', 10)

    def laserscan_callback(self, msg):
        frame = self.get_parameter('frame_id').value or msg.header.frame_id \
            or 'laser_frame'
        path = laserscan_to_points(
            list(msg.ranges), msg.angle_min, msg.angle_increment,
            frame_id=frame,
            stamp=msg.header.stamp,
            angle_offset=self.get_parameter('angle_offset').value,
            range_min=msg.range_min,
            range_max=msg.range_max)
        self.scan_point_publisher.publish(path)


def main(args=None):
    rclpy.init(args=args)
    node = LaserscanToPointPublish()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
