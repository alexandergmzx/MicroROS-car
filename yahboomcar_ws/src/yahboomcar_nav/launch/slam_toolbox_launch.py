"""Online SLAM with slam_toolbox. The default, and what tools/simctl starts.

    ros2 launch yahboomcar_nav slam_toolbox_launch.py
    ros2 launch yahboomcar_nav slam_toolbox_launch.py rviz:=true
    ros2 launch yahboomcar_nav slam_toolbox_launch.py rviz:=true rviz_cfg:=<path-to>/nav2_debug.rviz

rviz:=true defaults to rviz/slam_debug.rviz -- this launch file never implies Nav2 is
running, so the leaner view is the correct default. Pass rviz_cfg explicitly for the
combined SLAM+Nav2 debug view (rviz/nav2_debug.rviz), e.g. when Nav2 is also running
alongside this. See docs/slam-research/findings.md for why the two configs differ.

Needs a robot -- real or simulated -- already publishing /scan and an odom -> base_footprint
transform. Either of these provides that:

    ros2 launch yahboomcar_sim  sim_bringup_launch.py      (no floor required)
    ros2 launch yahboomcar_bringup yahboomcar_bringup_launch.py

ABOUT map_gmapping_launch.py: this docstring used to say it "cannot run here" because
`slam_gmapping` does not exist on Jazzy. That was wrong and was never tested. gmapping is
ported and works -- against the simulator it scan-matched through 31 map updates and
published an occupancy grid with 604 occupied cells. Prefer slam_toolbox anyway: it is
lifecycle-managed and actively maintained, and gmapping is unmaintained upstream. But it
is a working second opinion, not a dead path.

JAZZY GOTCHA, and it costs a whole session to find the hard way: on Jazzy
async_slam_toolbox_node is a MANAGED (lifecycle) node and comes up `unconfigured`. It
reads its parameters, logs its stack size, and then sits there -- it never subscribes to
/scan and never publishes /map, with no error anywhere. `ros2 topic info /scan` shows
zero subscribers, which is the tell. It has to be driven through configure and activate,
so nav2_lifecycle_manager is started here with autostart to do it. Without that this
launch looks like it is working and produces nothing.

Save the finished map with:
    ros2 run nav2_map_server map_saver_cli -f <name>
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    nav_share = get_package_share_directory('yahboomcar_nav')
    params = os.path.join(nav_share, 'params', 'slam_toolbox.yaml')
    rviz_cfg = os.path.join(nav_share, 'rviz', 'slam_debug.rviz')

    args = [
        DeclareLaunchArgument('params_file', default_value=params),
        DeclareLaunchArgument('rviz', default_value='false'),
        DeclareLaunchArgument('rviz_cfg', default_value=rviz_cfg),
    ]

    slam = Node(
        package='slam_toolbox',
        executable='async_slam_toolbox_node',
        name='slam_toolbox',
        output='screen',
        parameters=[LaunchConfiguration('params_file')],
    )

    # Drives slam_toolbox through configure -> activate. See the module docstring: without
    # this the node starts, reads its config, and silently does nothing at all.
    lifecycle = Node(
        package='nav2_lifecycle_manager',
        executable='lifecycle_manager',
        name='lifecycle_manager_slam',
        output='screen',
        parameters=[{
            'autostart': True,
            'node_names': ['slam_toolbox'],
            # The default 4 s bond timeout is too tight here. slam_toolbox allocates a
            # 40 MB stack and builds its correlation grids during configure, and on a
            # loaded machine that overruns, giving:
            #   "Server slam_toolbox was unable to be reached after 4.00s by bond"
            #   "Failed to bring up all requested nodes. Aborting bringup."
            # The node is fine; the manager simply gave up on it. Nothing retries, so
            # SLAM sits inactive and silently produces no map -- the same end state as
            # the lifecycle trap this manager was added to avoid.
            'bond_timeout': 30.0,
            'attempt_respawn_reconnection': True,
        }],
    )

    rviz = Node(
        package='rviz2', executable='rviz2', name='rviz2',
        arguments=['-d', LaunchConfiguration('rviz_cfg')],
        condition=IfCondition(LaunchConfiguration('rviz')),
    )

    return LaunchDescription(args + [slam, lifecycle, rviz])
