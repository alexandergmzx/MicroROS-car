# Humble → Jazzy porting notes

Running changelog of every change made to Yahboom's workspace to get it onto ROS 2 Jazzy
(Ubuntu 24.04 noble). Vendor source is the pristine drop in
`MicroROS-assets/ROS_Source_Code/yahboomcar_ws/function_package_without_WiFi_module/`;
diff against it to see what moved.

Append entries as work happens. Newest at the bottom of each section.

---

## Status

| Phase | State |
|---|---|
| 0 · Fork hygiene, CLAUDE.md | done |
| 1 · Remove orphaned `/opt/ros/humble` | not started |
| 2 · Board provisioning + **agent compatibility gate** | not started |
| 3 · Port the workspace | blocked on Phase 2 |
| 4 · ESP-IDF cleanup | not started |

## The gate (Phase 2)

The factory firmware is binary-only and frozen at Micro XRCE-DDS **v2.x** (built from
`micro_ros_espidf_component` v3.0.1, June 2023, humble branch). Jazzy's agent is **v3.x**.
No compatibility statement exists between them, so this is settled empirically before
any porting effort is spent.

**Test:**

```bash
docker run -it --rm -v /dev:/dev -v /dev/shm:/dev/shm --privileged --net=host \
  microros/micro-ros-agent:jazzy udp4 --port 8090 -v6
# power on car → expect session establishment, then /YB_Car_Node in `ros2 node list`
```

**Result:** _(not yet run)_

**Escalation ladder if the session never establishes — in order, do not skip:**

1. Build `micro_ros_agent` from source on Jazzy via `micro_ros_setup` (jazzy branch) in
   `~/uros_ws`, with `Micro-XRCE-DDS-Agent` pinned to a **2.x** tag. The agent's XRCE
   wire version is independent of the ROS 2 side it bridges to, so this gives v2.x
   compatibility with the frozen firmware *and* Jazzy-native ROS 2 entities. This is the
   real fix.
2. Move the entire PC side into a Humble container. Humble↔Jazzy DDS interop is
   unsupported, so the agent *and* workspace both go in — native Jazzy is abandoned,
   not patched. **This invalidates the rest of this document.**

---

## Dependency substitutions

Yahboom's `package.xml` files declare almost no real dependencies, so these were found
by inspection and runtime failure rather than `rosdep`.

| Vendor artifact | Jazzy replacement | Reason |
|---|---|---|
| vendored `robot_localization` | `ros-jazzy-robot-localization` 3.8.3 | released for Jazzy; no reason to carry a fork |
| `imu_ws/src/imu_tools-humble` | `ros-jazzy-imu-tools` 2.1.5 | released for Jazzy |
| `import PyKDL` | `python3-pykdl` 1.5.1 (Debian) | **`ros-jazzy-python-orocos-kdl` does not exist** |

Baseline apt set:

```bash
sudo apt install ros-jazzy-navigation2 ros-jazzy-nav2-bringup ros-jazzy-nav2-common \
                 ros-jazzy-cartographer-ros ros-jazzy-slam-toolbox \
                 ros-jazzy-robot-localization ros-jazzy-imu-tools \
                 ros-jazzy-joint-state-publisher-gui ros-jazzy-joy-linux \
                 ros-jazzy-tf-transformations python3-pykdl \
                 python3-colcon-common-extensions
pip3 install transforms3d
```

## Build order

Lowest layer first — do not `colcon build` the whole tree and drown in errors.

1. `yahboom_web_savmap_interfaces` — custom interfaces, expected clean
2. `yahboomcar_base_node` — C++, rclcpp/tf2/nav_msgs; turns `/odom_raw` into `/odom` + TF
3. `yahboomcar_bringup` — after this, `/odom` and `/tf` should be live
4. `yahboomcar_ctrl` — `yahboom_keyboard`, `yahboom_joy`; **first end-to-end win: drive the car**
5. `yahboomcar_description` — URDF/xacro + rviz
6. `yahboomcar_laser`, `laserscan_to_point_publisher`, `robot_pose_publisher_ros2`
7. `yahboomcar_nav` — the hard one
8. `yahboomcar_multi` — only for the multi-machine courses

## Anticipated breakage

Predictions, to be replaced with findings as they are confirmed or disproved.

- **Nav2 params** — Humble ships Nav2 1.1.x, Jazzy 1.3.12. `navigation_dwb_launch.py`
  and its YAML will need parameter renames and BT-navigator updates. Expect the bulk of
  the effort here.
- **Launch files** — 111 `launch` / 42 `launch_ros` imports across the workspace, the
  largest single surface. Jazzy tightened several substitution APIs.
- **`declare_parameter` without a default** — raises in Jazzy, tolerated in Humble.
- **Gmapping** — `gmapping_ws` ships full `openslam_gmapping` + `slam_gmapping` source,
  so it is buildable from source rather than an automatic write-off. If it resists,
  `slam_toolbox` is the modern replacement. Cartographer is fine: `ros-jazzy-cartographer-ros`
  2.0.9003 exists and the `.lua` configs are portable.
- **Python 3.12 vs 3.10** — `imp` and `distutils` are gone in 3.12.

## Change log

_(one entry per fix: package, file, what changed, why)_

| Date | Package | Change | Reason |
|---|---|---|---|
| — | — | — | — |
