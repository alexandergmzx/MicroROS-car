# CLAUDE.md

Yahboom ESP32 MicroROS robot car — course material plus a port of the vendor ROS 2
workspace from **Humble to Jazzy**.

## Read this first

This repo is a fork of [YahboomTechnology/Mirco-Ros-Car_VM](https://github.com/YahboomTechnology/Mirco-Ros-Car_VM),
which contains **documentation only**: 162 course PDFs, no source code. All runnable
material comes from a Google Drive bundle that lands in `MicroROS-assets/` (git-ignored;
see [`MicroROS-assets/README.md`](MicroROS-assets/README.md) for what to fetch and where it goes).

**⚠️ Every PDF in this repo targets ROS 2 Humble on Ubuntu 22.04. This machine runs
Ubuntu 24.04 (noble) and ROS 2 Jazzy.** `ros-humble-desktop` has no apt candidate on
noble — it is not installable, and there is no partial workaround. Commands copied
verbatim out of a PDF will be wrong. In particular:

| PDF says | Use instead |
|---|---|
| `microros/micro-ros-agent:humble` | `microros/micro-ros-agent:jazzy` |
| `source /opt/ros/humble/setup.bash` | `source /opt/ros/jazzy/setup.bash` |
| `ros-humble-*` apt packages | `ros-jazzy-*` |
| ESP-IDF v5.1.2 + component branch `humble` | ESP-IDF v5.4.1 + component branch `jazzy` (verified: Yahboom's `publisher` sample builds unmodified) |
| CP2102 driver install, Flash Download Tool, UartAssist | Windows-only. `cp210x` is in-kernel; use `esptool.py` and `idf.py monitor`. |

The same applies to `MicroROS-assets/ROS_Source_Code/start_agent_computer.sh`, which
hardcodes the humble agent.

## Architecture

```
ESP32-S3 control board (on the car)              PC (this machine)
  factory firmware = micro-ROS client
  reads encoders, IMU, lidar        ──WiFi/UDP:8090──▶  micro-ROS agent (Docker)
  drives motors, servos, buzzer                              │ DDS
                                                             ▼
                                                       yahboomcar_ws (ROS 2 Jazzy)
```

The board does all real-time work. The PC runs the ROS 2 graph. There is no
Jetson/Raspberry Pi in this variant — that is what "VM/computer version" means in the
PDFs, and it is why the board must be configured as `CAR_TYPE_COMPUTER`.

## Firmware topic contract

The board's interface, from `MicroROS-assets/Factory-Firmware/ROS node topic information.pdf`.
This is the smoke test for any bring-up. **Note it publishes `/odom_raw`, not `/odom`.**

`/odom` comes from the **`robot_localization` EKF**, which `yahboomcar_bringup_launch.py`
starts alongside `imu_filter_madgwick` (raw IMU → fused orientation), the description
launch, and a static `base_link`→imu TF. Nav2 then consumes `odom_topic: "odom"`.

`yahboomcar_base_node base_node_X3` is **not** part of that launch. It is a standalone
alternative that subscribes to `/odom_raw` and broadcasts the `odom`→`base_footprint` TF
*only* — it has no odom publisher at all. Don't run it alongside the EKF, or two nodes
will broadcast the same transform. Its `pub_odom_tf` parameter is dead code: declared and
read into a member that is never checked, so `sendTransform` is unconditional.

| Direction | Topic | Type | Rate |
|---|---|---|---|
| pub | `/odom_raw` | `nav_msgs/msg/Odometry` | 11 Hz |
| pub | `/imu` | `sensor_msgs/msg/Imu` | 25 Hz |
| pub | `/scan` | `sensor_msgs/msg/LaserScan` | 12 Hz |
| pub | `/battery` | `std_msgs/msg/UInt16` — **divide by 10 for volts** | 1 Hz |
| sub | `/cmd_vel` | `geometry_msgs/msg/Twist` | — |
| sub | `/beep` | `std_msgs/msg/UInt16` — 0 off, 1 continuous, ≥10 = milliseconds | — |
| sub | `/servo_s1` | `std_msgs/msg/Int32` — range −90..90 | — |
| sub | `/servo_s2` | `std_msgs/msg/Int32` — range −90..20 (asymmetric) | — |

Node name: `/YB_Car_Node`.

**This robot has NO CAMERA.** The list above is the whole sensor suite: wheel encoders,
a 6-axis IMU, and a 2D lidar. There is no image topic in the firmware contract and none
on the live robot. That rules out visual odometry, AprilTag or ArUco localisation,
camera-based Nav2 costmaps, visual servoing and anything else in the vision family — and
it is why `cv2` / `image_geometry` is left broken by the numpy 2 ABI change rather than
fixed. Course PDFs that show a camera belong to a different Yahboom variant.

## Hard constraints

- **The factory firmware cannot be rebuilt.** Yahboom ships `.bin` only, no source.
  Flashing any example project from `Samples/` overwrites it, and
  `Factory-Firmware/microROS_Robot_V2.1.0.bin` is the only way back. Never flash the
  board without that file to hand.
- **The firmware is Humble-era and frozen**, built against
  `micro_ros_espidf_component` v3.0.1 (June 2023) → Micro XRCE-DDS **v2.x** client.
  Jazzy's agent is **v3.x** and eProsima documents no compatibility between them. If
  the board will not establish a session with the `:jazzy` agent, the fix is to build
  `micro_ros_agent` from source via `micro_ros_setup` (jazzy branch) with
  `Micro-XRCE-DDS-Agent` pinned to a 2.x tag — the agent's wire version is independent
  of the ROS 2 side it bridges to. See [`docs/porting-notes.md`](docs/porting-notes.md).
- **The firmware has NO command watchdog. A commanded speed is retained indefinitely.**
  Measured three ways on 2026-08-06 (`tools/test_failsafe.py`): commands ceasing, the
  governor `SIGKILL`ed, and the agent frozen all leave the car driving; a follow-up probe
  held 0.15 m/s for 45 s with nothing publishing. It stops only on an explicit zero, and
  `config_robot.py` exposes no timeout to change that. **Any crash leaves the car
  driving, and Wi-Fi loss is unmitigable from this machine.** Always run
  `cmd_vel_deadman` (it covers publisher death — measured 742 ms — and nothing else), and
  keep a hand on the power switch on the floor. See [`docs/safety-case.md`](docs/safety-case.md).
- **Only one agent may run at a time.** Exit with Ctrl+C, never by closing the terminal,
  or the container lingers and the next start fails:
  `docker ps -a | grep micro-ros-agent` then `docker stop <id>`.
- **`ROS_DOMAIN_ID` must match the board** (set via `config_robot.py`) or `ros2 node list`
  silently returns nothing. Range 0–101.
- **The gyro is INTERMITTENTLY FAULTY, and a stationary robot cannot tell you.** When it
  fails it publishes exactly `0.000000` on all three axes, which reads as *"not rotating"*
  — a confident zero any filter will fuse. Confirmed in **3 of 5 informative** 2026-08-06
  bags, by cross-checking against whether rotation was actually *commanded*; a fourth
  flat run had no rotation commanded and was fine. The accelerometer stays live
  throughout (accel-z reads 9.80 with real variance), so it is the gyro specifically.
  **Neither a power cycle nor a serial reset has recovered it.**
  At rest a working gyro and a broken one look identical, so
  `./tools/sensor_health.py --rotate-test` (you turn the car by hand) is the only
  decisive check. It is also why `measure_braking.py --calibrate` refuses to certify a
  push it cannot witness as straight.
- **The board can be reset over USB serial** without touching the power switch:
  `./tools/board_reset.py`. It pulses the CP2102's DTR/RTS lines into the ESP32
  auto-reset circuit — verified to restart the board and re-establish the micro-ROS
  session. Note it restarts the **processor** only; peripherals keep their power, so it
  is strictly weaker than a power cycle for clearing sensor state.
- **The IMU is 6-axis, not 9** — TDK InvenSense ICM-42670-P, gyro + accel, **no
  magnetometer**. Run `imu_filter_madgwick` with `use_mag: false`. Absolute yaw drifts
  with nothing to correct it; that is expected, not a bug to chase.
- **Let the gyro settle.** Before any mapping run: car on the ground, powered on,
  stationary for 5 s. Skip it and the rviz model spins or drifts while the car sits
  still. (`09.Lidar course/Precautions for Radar Mapping and Navigation.txt`)
- **This machine has two NICs on the same /24** (`enp6s0` 192.168.1.94, `wlp5s0`
  192.168.1.123). Commit to one — its IP gets burned into the board — or expect ARP
  flux and duplicate DDS multicast discovery.

## `rosdep` is unreliable here

Yahboom's `package.xml` files declare almost nothing real — most list only linters
(`ament_copyright`, `ament_flake8`, `python3-pytest`) while the code imports `rclpy`,
`tf2_ros`, `geometry_msgs`, `sensor_msgs`, `numpy`, `PyKDL`, `nav2_common`. Expect to
discover dependencies from runtime `ImportError`, not from manifests. Known
substitutions on Jazzy:

- `PyKDL` → `python3-pykdl` (the Debian package). **`ros-jazzy-python-orocos-kdl` does not exist.**
- vendored `robot_localization` → `ros-jazzy-robot-localization`
- `imu_ws/src/imu_tools-humble` → `ros-jazzy-imu-tools`

## Quickstart

```bash
# 1. Environment
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=20            # must match the board

# 2. Agent (own terminal, leave running; Ctrl+C to stop)
docker run -it --rm -v /dev:/dev -v /dev/shm:/dev/shm --privileged --net=host \
  microros/micro-ros-agent:jazzy udp4 --port 8090 -v6

# 3. Power on the car, then verify the link
ros2 node list                     # expect /YB_Car_Node
ros2 topic hz /scan                # expect ~12 Hz
ros2 topic pub --once /beep std_msgs/msg/UInt16 "data: 300"   # audible round-trip

# 4. Bring up the robot + drive it
ros2 launch yahboomcar_bringup yahboomcar_bringup_launch.py
ros2 run yahboomcar_ctrl yahboom_keyboard
```

Board provisioning (once, over USB-C to the port marked **Serial**, not `5V OUT`):

```bash
./tools/provision_board.py --ssid <your-wifi> --agent-ip 192.168.1.123 --dry-run
./tools/provision_board.py --ssid <your-wifi> --agent-ip 192.168.1.123
```

Use that, **not** the vendor's `config_robot.py` — see the warning below. It handles the
~5 s config window itself (the LED flashes every 300 ms while it is open), leaves PID and
servo calibration untouched, and reads back to verify. Stop any running agent first; it
holds `/dev/ttyUSB0`.

⚠️ **Never run `MicroROS-assets/Factory-Firmware/config_robot.py` directly.** Its
`__main__` block writes placeholder config (`ssid123`, `192.168.2.116`) and resets the
servo offsets and both PID sets the moment it runs. It also lives under the git-ignored
`MicroROS-assets/`, so edits there are neither tracked nor safe from a re-download.

When reading the board through the vendor class, note that **every `read_*` method
returns a string** — `read_agent_ip_port` and `read_ros_domain_id` format ints with
`"%d"`, and `read_car_type` returns `"CAR_TYPE_COMPUTER"`, not `0`. Comparing a read-back
against an int is always False.

LED status: 300 ms = config window · 1 s = connecting to agent · 50 ms = micro-ROS
error · 2 fast blinks per 3 s = normal · 100 ms = low battery (car will not drive).

## Python environment

**Do not `pip install` into user or system scope.** A venv exists at
`~/.venvs/microros` (`--system-site-packages`, plus a `.pth` for Debian's
`/usr/lib/python3/dist-packages` and its own numpy). Use it:

```bash
source ~/.venvs/microros/bin/activate
```

A pip numpy in `~/.local` once shadowed apt's and silently broke **every compiled scipy
submodule** machine-wide (`spatial`, `optimize`, `linalg`, `stats`) *and* `transforms3d`,
which took `tf_transformations`, `tf2_geometry_msgs` and `tf2_sensor_msgs` down with it —
so all Python TF maths was broken. Both resolved (`scipy>=1.14`, `transforms3d 0.4.2`);
an audit of all 187 ROS Python modules now shows **184 clean**. The one remaining
numpy-2 casualty is `cv2`/`image_geometry`, left alone deliberately because this robot
has no camera.

**Never bulk-update from `pip list --outdated`** — inside a `--system-site-packages` venv
it lists the whole apt inventory, and "upgrading" shadows the packages ROS is built
against. Update only what is demonstrably broken. See
[`docs/porting-notes.md`](docs/porting-notes.md). Note `ros2 run` uses the *system*
interpreter regardless of the venv, so ROS node dependencies must be satisfied there.

## ESP-IDF

Pinned to **v5.4.1** at `~/esp/v5.4.1/esp-idf`, with `micro_ros_espidf_component`
branch **`jazzy`** (tested on IDF v5.2–v5.5 and v6.0). The v5.1.2 figure in
`15.microROS control board development environment/` is obsolete — it belongs to the
component's humble branch.

Activate **per terminal only**, never from `~/.bashrc`:

```bash
source ~/esp/v5.4.1/esp-idf/export.sh
```

Other IDF trees exist on this machine (`~/esp/esp-idf` on `master`,
`~/.espressif/v6.0.1/esp-idf`) and their registry entries disagree with reality — do
not assume `~/esp/esp-idf` is what its metadata claims. `eim` (`~/.espressif/eim_gui/eim`)
is the intended manager.

## Safety

**The vendor EKF believes the wheels, measured.** On the stand with the body held still,
`ekf.yaml` reported **2239 mm** of travel against a true 0 — tracking the commanded wheel
distance to 0.5%, because it fuses wheel pose *and* twist and nothing in it observes the
world. `ekf_corrected.yaml` (twist only, IMU rate only, plus `/odom_laser`) reported
**6 mm**. Run it with `tools/ekf_ab_test.py`. Still unvalidated in real motion.

**Lidar odometry** (`yahboomcar_localization`) gives a movement estimate independent of
the wheels — the only one this robot has, since encoders, gyro and accelerometer all
accumulate their own opinion. It reports geometry **degeneracy** as a first-class output
and withholds estimates the geometry cannot support. `tools/sensor_agreement.py`
cross-checks all three witnesses from a bag; on the wheels-off-ground dataset it reports
92% slip, and it caught a **dead gyro channel** (exactly zero across 1256 samples) that a
filter would have fused as a confident measurement. See
[`docs/sensor-fusion-research.md`](docs/sensor-fusion-research.md) — which also records
that the vendor `ekf.yaml` double-counts pose+twist, and that a bare 4×4 m room is
**well conditioned** for scan matching (median isotropy 0.914), contrary to what I
predicted before measuring it.

`yahboomcar_safety` limits `/cmd_vel_raw` against `/scan` and republishes `/cmd_vel`.
**Coverage is partial by design** — the vendor course nodes still publish `/cmd_vel`
directly and are unprotected. Read [`docs/safety-case.md`](docs/safety-case.md) before
driving on the floor; it states exactly which paths are protected, and that **real
braking distance has never been measured**.

```bash
ros2 launch yahboomcar_safety safe_teleop_launch.py   # governed teleop
```

## Port status

The workspace **builds on Jazzy with zero source changes** — `colcon build` gives 11/11
packages, and every launch file parses without a single Jazzy API break. See
[`docs/porting-notes.md`](docs/porting-notes.md) for the full record. What remains is
dependency installation (needs sudo) and everything that requires the physical car,
above all the agent compatibility gate.

## Simulation, SLAM and Nav2

`yahboomcar_sim` is a simulated robot that replaces the **firmware**, not the stack: it
publishes the topic contract above at the real rates and QoS, so bringup, the EKF, the
governor, the deadman, `laser_odometry`, SLAM, Nav2 and RViz all run against it
**unmodified**. No `use_sim_time`, no simulation branch anywhere.

```bash
ros2 launch yahboomcar_sim sim_bringup_launch.py            # robot + real bringup
ros2 launch yahboomcar_sim sim_bringup_launch.py slip:=1.0  # car on its stand
ros2 launch yahboomcar_nav slam_toolbox_launch.py rviz:=true
ros2 launch yahboomcar_nav navigation_dwb_launch.py maps:=/abs/path/map.yaml
./tools/nav2_smoke.py --x 0.8 --y 0.0
```

It models the firmware's awkward parts deliberately — **no command watchdog**, strafe
producing exactly zero, BEST_EFFORT QoS, an IMU with no orientation — so
`tools/test_failsafe.py` reaches the *same verdict* against it as against the car.

Two Jazzy traps found by running this, each of which would have cost a floor session:
**`slam_toolbox` is a lifecycle node** that starts unconfigured and silently does nothing,
and **AMCL will not publish `map→odom` without an initial pose**, which aborts the entire
Nav2 bringup. Both fixed. See [`docs/simulation-guide.md`](docs/simulation-guide.md) and
[`docs/rviz-guide.md`](docs/rviz-guide.md).

**`map_gmapping_launch.py` cannot work on Jazzy** — `slam_gmapping` was never ported. Use
`slam_toolbox_launch.py`.

⚠️ **Simulation validates the stack, not the robot.** No stopping distance, no odometry
accuracy, no real latency — sim deadman timings are ~200 ms optimistic because there is no
Wi-Fi hop. A map built in simulation is a map of the simulation.

## Isaac Sim digital twin

**Isaac Sim 5.1.0** (pip) at `~/isaac/env_isaaclab`, running on the RTX 5070 Ti (`sm_120` Blackwell —
which requires Isaac Sim ≥5.1.0). ROS 2 Jazzy is Isaac's *recommended* distro on Ubuntu
24.04, so no bridge-compatibility problem here.

```bash
# convert URDF -> USD (headless, uses Isaac's own interpreter)
~/isaac/env_isaaclab/bin/python tools/urdf_to_usd.py

# publish /joint_states for the twin
ros2 launch yahboomcar_twin twin_launch.py
```

Gotchas that cost real time, all handled in [`tools/urdf_to_usd.py`](tools/urdf_to_usd.py):

- **The importer API changed in 6.0.1** — `_urdf` and the `URDFParseAndImportFile` kit
  command are gone, replaced by `URDFImporter` / `URDFImporterConfig`. `usd_path` is a
  **directory**, not a file.
- **The importer extension is not enabled headless** — without
  `enable_extension('isaacsim.asset.importer.urdf')` the import silently does nothing.
- **Isaac's carb logger swallows `print()`** after `SimulationApp` starts, so a failed run
  looks like a silent success (exit 0, no output, no USD). The tool writes a report file.
- Extraction of the installer trips ext4's 255-char filename limit under
  `tests/doc_snippets/`; re-run `unzip` with `-x 'tests/*'`.
- `isaac-sim.compatibility_check.sh` is a GUI tool and hangs headless — not a failure.

**The chassis is differential, not mecanum** — measured, despite the `Mcnamu_driver_X3`
executable in `yahboomcar_bringup` suggesting otherwise. A commanded strafe produces
*exactly zero* on every `/odom_raw` axis; the motors never run. The vendor package ships
drivers for several chassis variants, so that name proves nothing — the firmware decides.

**The twin's wheels are visual only.** The firmware has no wheel encoders, so
`yahboomcar_twin` derives wheel angles from body twist and integrates them. Never feed
them back into state estimation. The gimbal *is* real: `/servo_s1`/`/servo_s2` are
commanded angles onto `jq1_Joint`/`jq2_Joint`.

**Drive wheel animation from `/odom_raw`, not `/odom`.** On a stand the EKF correctly
reports ~0 yaw (the IMU reads zero because the body really isn't rotating) while the
wheels spin at 1 rad/s. Using `/odom` would freeze the twin's wheels on the bench.

**Chassis pose sync now exists**, in [`tools/verify_twin.py`](tools/verify_twin.py) —
verified tracking a 5-waypoint square to 0 mm / 0.0°, with both negative controls
(`--no-tf`, `--drop-test`) confirmed to exit nonzero. It supersedes the older claim that
the twin animates joints only, which was true of `isaac_twin_setup.py` and still is.

**Isaac now publishes the firmware contract**, via `sim_runner.py --ros`: `/scan`,
`/odom_raw`, `/imu`, `/battery`, driven by `/cmd_vel`, at realtime ×1.00. The arena's RTX
lidar is authored and parameter-verified by `build_arena.py`. Measured by an external
subscriber: 360 beams at 1.0000°, −180.0…179.0°, 0.120–8.000 m, `laser_frame` — identical
to the 2D sim — plus `/odom_raw` 11.0 Hz, `/imu` 25.0 Hz with `orientation_covariance[0] =
−1` and accel_z 9.800 ± 0.0127, `/battery` 8.3 V.

**`/odom_raw` is ENCODER-derived, from the articulation's joint velocities** — not from
the physics engine's ground-truth pose, which is what it used to be. That matters more
than it sounds: ground-truth odometry has no slip at all, so an EKF or scan matcher
tested against it passes for the wrong reason. Measured after the fix: odometry claimed
1.134 m while ground truth moved 0.003 m against a wall — **99.8% slip**, the same
wheels-versus-world disagreement the real robot shows on its stand (92%). Reverse also
reads negative now; `hypot()` had made every direction positive. Check both with
`tools/check_odom_properties.py`.

Isaac also publishes **`/sim/ground_truth`**, as the 2D sim does. It is not part of the
firmware contract and nothing in the stack subscribes — it exists so a test can score
odometry against truth. It doubles as the marker that identifies the Isaac backend as a
simulator at all, because **the Isaac backend advertises no ROS nodes**:
`isaacsim.ros2.bridge`'s OmniGraph publishes without creating discoverable named nodes,
so a `get_node_names()` hardware guard cannot see it.

```bash
./tools/simctl start --backend isaac              # a window opens, ~90 s
./tools/simctl start --backend isaac --no-isaac-gui
```

`--backend` defaults to **`2d`**, so plain `simctl start` has never launched Isaac — the
2D robot starts in ~40 s, needs no GPU and is what the stack was developed against.

⚠️ **`/scan`'s rate is CALIBRATED, not derived.** `ROS2RtxLidarHelper` emits a measured
**72 messages per second of RENDER time** and ignores the `scanRateBaseHz = 12` authored
on the prim and confirmed by readback. Both measurements fit
`messages/s = 72 × renders/s × rendering_dt` exactly — 14.4 Hz at `rendering_dt` 1/60,
72.0 Hz at 1/12 — so `sim_runner.py` renders `SCAN_HZ / (72 × rendering_dt)` = 10 times a
second to land on 12. Measured result: `/scan` 12.9, `/odom_raw` 11.1, `/imu` 25.1,
`/battery` 1.0 Hz. **The rate is right for a reason nobody has explained, and it will
drift if anything changes render timing** — run `./tools/check_isaac_contract.py` before
trusting a timing result from an Isaac session.

Two hypotheses were tested and **eliminated**: `fullScan=True` changed the rate by nothing
(its "point cloud type only" note is accurate, and each message carries 286/360 finite
returns, so these are full revolutions rather than partials), and pinning `rendering_dt`
made it six times worse.

⚠️ **Every `ROS2Publish*` node defaults `inputs:timeStamp` to 0.0.** Unset, `/imu` and
`/odom_raw` carry a zero stamp, `imu_filter_madgwick` refuses to update orientation at all
("The IMU message time stamp is zero"), and the EKF gets no fused attitude — `/odom` never
appears. `sim_runner.py` stamps them with wall clock, since nothing here sets
`use_sim_time`.

**The RTX lidar has four traps, each of which looks like success.** All are handled in
[`tools/build_arena.py`](tools/build_arena.py), and `--break-lidar` is the negative control:

- **`IsaacSensorCreateRtxLidar` returns `ok=True` for a config name it cannot find**, then
  hands back a generic **128-channel 3D** lidar. It only `carb.log_warn`s, and Isaac's
  logger swallows that. Never trust the config name — author every parameter and read it back.
- **The JSON profiles under `profileBaseFolder` are ignored.** That is the deprecated
  camera-based path; Isaac 5.1 drives RTX lidars from `omni:sensor:Core:*` **prim
  attributes**. A JSON config was written, confirmed inert, and deleted.
- **`channelId` is 1-based.** A `0` gives *"Malformed model parameter update"* and the
  plugin then **keeps the previous profile**, so the sensor silently stays 3D.
- **`IsaacComputeRTXLidarFlatScan` refuses to run unless every elevation is zero**
  (*"Lidar prim is not a 2D Lidar"*), so a 3D default publishes nothing and presents as a
  dead topic rather than an error.

Four more things cost real time here:

- **`rclpy` cannot be imported into Isaac's Python.** Isaac runs 3.11, Jazzy builds rclpy
  for 3.12 — an ABI mismatch, not a path problem. Everything ROS-side must go through
  `isaacsim.ros2.bridge` (C++, carries its own ROS 2, and *does* share a DDS graph with
  system ROS 2 — a clock published from Isaac shows up in `ros2 topic list`). Test
  fixtures therefore run as separate system-python processes.
- **`ROS2SubscribeTransformTree` does not work for this robot.** Five configurations were
  tried and the chassis moved in none. The URDF produces no `base_footprint` prim — only
  `base_link`, which is itself the articulation root — so the published
  `odom → base_footprint` frame has nothing to bind to. Use the **generic
  `ROS2Subscriber`** with `nav_msgs/msg/Odometry` instead: it exposes every message field
  as a readable output attribute, so Python reads the pose and authors the transform.
- **`kinematicEnabled` and `SingleArticulation` are mutually exclusive.** A kinematic body
  leaves the dynamic set, and the articulation view then fails with *"Pattern
  /World/Robot/base_link did not match any rigid bodies"*. To freeze the twin, set scene
  gravity to 0 via `sim.get_physics_context().set_gravity(0.0)`.
- **Do not apply `PhysxRigidBodyAPI` at runtime.** It is a schema change that invalidates
  the physics tensor view, and the next `get_world_pose()` dies inside
  `get_root_transforms()`.

Settle under gravity *before* freezing, or the robot floats at its import height (0.307 m
instead of the correct 0.045 m ride height) while tracking poses perfectly.

Measured geometry (not guessed): wheel radius **0.024 m** from `zq_Link.STL`,
`ly=0.0675` from the URDF joint origins.

A validation dataset lives at `MicroROS-assets/bags/twin_dataset` (git-ignored, 52 s,
regenerate with `tools/twin_motion_sequence.py`). Its odometry is **not** physically
meaningful — wheels off the ground means no traction — so use it for twin work, never for
odometry accuracy or mapping.

## Repo layout

```
01.–17. *                     vendor course PDFs (upstream, unmodified)
CLAUDE.md                     this file
docs/porting-notes.md         running Humble→Jazzy changelog — the real output
tools/provision_board.py      safe board provisioning (NOT config_robot.py)
tools/urdf_to_usd.py          headless URDF→USD for Isaac Sim
MicroROS-assets/              git-ignored vendor drop; see its README
yahboomcar_ws/src/            the ported workspace (13 packages)
  yahboomcar_twin/            digital-twin bridge + generated USD
```

Work on the `jazzy-port` branch. Keep the vendor PDFs unmodified so upstream stays
diffable, and record every port fix in `docs/porting-notes.md` as you go — that
changelog is the part of this project worth keeping.
