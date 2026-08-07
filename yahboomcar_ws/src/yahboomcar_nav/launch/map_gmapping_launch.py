"""DOES NOT WORK ON ROS 2 JAZZY. Left unmodified on purpose.

This launch includes the `slam_gmapping` package, which does not exist on Jazzy -- it was
never ported past Humble. Running it fails with a PackageNotFoundError before anything
starts, so there is no partial behaviour to salvage.

The file is kept as-is so it stays diffable against upstream and so the course PDFs that
reference it remain accurate about what Yahboom shipped. Use instead:

    ros2 launch yahboomcar_nav slam_toolbox_launch.py        (recommended)
    ros2 launch yahboomcar_nav cartographer_slam_launch.py   (for comparison)

slam_toolbox is the maintained 2D SLAM in Jazzy and is what Nav2's own documentation
assumes; cartographer_ros is also installed and reuses this package's own params/lds_2d.lua.
See docs/porting-notes.md.
"""
from launch import LaunchDescription
from launch_ros.actions import Node
import os
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    slam_gmapping_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource([os.path.join(
        get_package_share_directory('slam_gmapping'), 'launch'),
         '/slam_gmapping.launch.py'])
    )

    base_link_to_laser_tf_node = Node(
     package='tf2_ros',
     executable='static_transform_publisher',
     name='base_link_to_base_laser',
     arguments=['-0.0046412', '0' , '0.094079','0','0','0','base_link','laser_frame']
    )
    
    return LaunchDescription([slam_gmapping_launch,base_link_to_laser_tf_node])

