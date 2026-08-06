import os

from ament_index_python.packages import get_package_share_directory

from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node

# As shipped, this launch included imu_filter_madgwick's and robot_localization's own
# stock launch files, so neither of Yahboom's param files was ever applied:
#
#   * imu_filter_config was computed and then never used. The stock launch loaded
#     imu_filter.yaml (use_mag: true) and did no remapping, so the node listened on
#     imu/data_raw -- which nothing publishes, since the firmware publishes /imu.
#     use_mag: true is also wrong for this robot: the ICM-42670-P is a 6-axis part with
#     no magnetometer.
#   * robot_localization's stock ekf.launch.py loaded its demo ekf.yaml, leaving the
#     filter subscribed to example/odom and publishing odometry/filtered. Nothing
#     published example/odom, and the rest of the stack (Nav2's odom_topic: "odom",
#     cartographer) expects /odom -- which therefore never appeared at all.
#
# Both param files are applied explicitly below. Node names matter: ROS 2 binds
# parameters by node name, and the YAML keys are 'imu_filter_madgwick' and
# 'ekf_filter_node', so the nodes must be named to match.
#
# Sensor chain:
#   firmware /odom_raw ──────────────────────────────┐
#   firmware /imu ──▶ imu_filter_madgwick ──▶ /imu/data ──▶ ekf ──▶ /odom + odom→base_footprint TF


def generate_launch_description():
    bringup_share = get_package_share_directory('yahboomcar_bringup')
    imu_filter_config = os.path.join(bringup_share, 'param', 'imu_filter_param.yaml')
    ekf_config = os.path.join(bringup_share, 'param', 'ekf.yaml')

    # Fuses the raw 6-axis IMU into an orientation. Named to match the YAML key.
    # The firmware publishes /imu; this node's input default is imu/data_raw.
    imu_filter_node = Node(
        package='imu_filter_madgwick',
        executable='imu_filter_madgwick_node',
        name='imu_filter_madgwick',
        output='screen',
        parameters=[imu_filter_config],
        remappings=[('imu/data_raw', '/imu')],
    )

    # Fuses /odom_raw + /imu/data into /odom and broadcasts odom→base_footprint.
    # robot_localization publishes odometry/filtered by default; the rest of the
    # stack expects /odom.
    ekf_node = Node(
        package='robot_localization',
        executable='ekf_node',
        name='ekf_filter_node',
        output='screen',
        parameters=[ekf_config],
        remappings=[('odometry/filtered', '/odom')],
    )

    description_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource([
            os.path.join(get_package_share_directory('yahboomcar_description'), 'launch'),
            '/description_launch.py',
        ])
    )

    base_link_to_imu_tf_node = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        name='base_link_to_base_imu',
        arguments=['-0.002999', '-0.0030001', '0.031701', '0', '0', '0',
                   'base_link', 'imu_frame'],
    )

    return LaunchDescription([
        imu_filter_node,
        ekf_node,
        base_link_to_imu_tf_node,
        description_launch,
    ])
