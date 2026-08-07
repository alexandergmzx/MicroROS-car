"""Online SLAM with Cartographer, for comparison against slam_toolbox.

    ros2 launch yahboomcar_nav cartographer_slam_launch.py

Reuses the vendor's own params/lds_2d.lua so the comparison is against what the course
material actually configures, not against a tuning of mine. Same robot requirement as
slam_toolbox_launch.py: /scan plus an odom -> base_footprint transform.

Two backends are kept because they fail differently. Cartographer's local trajectory
builder and slam_toolbox's Karto-derived correlative matcher disagree most exactly where
the geometry is weak -- and this robot's arena, a 4x4 room, was measured at median
isotropy 0.914, so it should be well conditioned for both. Somewhere they disagree is
somewhere worth looking.
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    nav_share = get_package_share_directory('yahboomcar_nav')
    args = [
        DeclareLaunchArgument('configuration_directory',
                              default_value=os.path.join(nav_share, 'params')),
        DeclareLaunchArgument('configuration_basename', default_value='lds_2d.lua'),
        DeclareLaunchArgument('resolution', default_value='0.02'),
    ]

    cartographer = Node(
        package='cartographer_ros', executable='cartographer_node',
        name='cartographer_node', output='screen',
        arguments=[
            '-configuration_directory', LaunchConfiguration('configuration_directory'),
            '-configuration_basename', LaunchConfiguration('configuration_basename'),
        ],
    )

    # Cartographer publishes its own submap format; this turns it into the
    # nav_msgs/OccupancyGrid that Nav2, RViz and map_saver all expect.
    occupancy_grid = Node(
        package='cartographer_ros', executable='cartographer_occupancy_grid_node',
        name='cartographer_occupancy_grid_node', output='screen',
        arguments=['-resolution', LaunchConfiguration('resolution')],
    )

    return LaunchDescription(args + [cartographer, occupancy_grid])
