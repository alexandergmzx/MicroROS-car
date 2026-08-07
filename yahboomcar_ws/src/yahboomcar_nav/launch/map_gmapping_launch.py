"""Gmapping SLAM. Works on Jazzy -- this header used to say it could not.

The original claim here was that `slam_gmapping` does not exist on Jazzy and that this
launch fails with PackageNotFoundError before anything starts. That was wrong, and was
written without trying it. `openslam_gmapping` built unmodified and `slam_gmapping` needed
seven include lines moved from `.h` to `.hpp`; both are in the workspace and this launch
runs. It is executed by tools/test_readme.py.

The launch body below is still unmodified from upstream, so it stays diffable and the
course PDFs referencing it remain accurate about what Yahboom shipped. Prefer:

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

