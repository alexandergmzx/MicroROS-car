# Humble → Jazzy porting notes

Running changelog for getting Yahboom's workspace onto ROS 2 Jazzy (Ubuntu 24.04 noble).
Vendor baseline is the pristine drop in
`MicroROS-assets/ROS_Source_Code/yahboomcar_ws/function_package_without_WiFi_module/`;
the tracked copy under `yahboomcar_ws/` was committed unmodified first, so every fix is
a reviewable diff against it.

---

## Status

| Phase | State |
|---|---|
| 0 · Fork hygiene, CLAUDE.md | ✅ done |
| A · Remove orphaned `/opt/ros/humble` | ✅ done — `/opt/ros` is jazzy-only |
| A · Install Jazzy dependencies | ✅ done (except `transforms3d`, see below) |
| A · Agent image + UDP smoke test | ✅ done |
| A · Workspace import, build, offline validation | ✅ done |
| A · ESP-IDF cleanup + firmware toolchain | ✅ done |
| B · **Agent compatibility gate** | ✅ **PASSED** (over serial) |
| B · Board provisioning for WiFi-UDP | ✅ done — `IZZI_5052.5`, agent `192.168.1.123:8090` |
| B · Full bringup (imu_filter + EKF + TF) | ✅ working — after fixing a vendor bug |
| B · Nav2 params ported to Jazzy | ✅ all nodes configure (4 breakages fixed) |
| C · Isaac Sim 6.0.1 + URDF→USD | ✅ 6 movable joints imported |
| C · Twin joint_state bridge | ✅ built, IK unit tested |
| B · Motion test + bag capture | ✅ done — `twin_dataset`, 52 s, 6708 msgs |
| C · Twin bridge verified on real data | ✅ wheels + gimbal track correctly |
| C · Twin rendered in Isaac Sim | ✅ articulates and tracks from ROS |
| B · Floor tests (UMBmark, mapping, nav) | ⏸ protocol ready, needs the floor |
| B · Cartographer mapping | ⏸ needs the car |

## ✅ The agent compatibility gate: PASSED

**A Humble-era binary firmware client talks to a Jazzy agent and appears correctly in a
Jazzy ROS 2 graph.** The risk that dominated this whole plan is retired.

Tested with firmware **v2.1.0** (Micro XRCE-DDS **v2.x**, built from the June-2023 humble
component) against **`microros/micro-ros-agent:jazzy`** (**v3.x**). Session established —
`client_key: 0x1BAFFD03` — and `/YB_Car_Node` appeared in the graph with the full topic
set: `/battery /beep /cmd_vel /imu /odom_raw /scan /servo_s1 /servo_s2`.

Measured rates match the vendor contract essentially exactly:

| Topic | Spec | Measured | frame_id |
|---|---|---|---|
| `/scan` | 12 Hz | **12.478** | `laser_frame`, −π..π, 1° increments (360 pts) |
| `/imu` | 25 Hz | **24.598** | `imu_frame` |
| `/odom_raw` | 11 Hz | **10.735** | — |
| `/battery` | 1 Hz | **1.007** | `data: 79` → **7.9 V** |

Downstream verified too: `/beep` published and relayed by the agent.

This first ran over **serial** (`--dev /dev/ttyUSB0 -b 921600`), because the board ships
as `CAR_TYPE_RPI5` — which is what made the gate testable before any WiFi credentials
existed. WiFi-UDP was confirmed separately afterwards (below). Neither fallback — a
source-built agent with a pinned 2.x XRCE layer, nor the Humble container — is needed.

`/imu` orientation reads identity `(0,0,0,1)`: expected, since the firmware publishes raw
IMU only. Fused orientation comes from `imu_filter_madgwick` (now installed), which the
bringup launch starts.

### Board as received — factory defaults

```
firmware version : 2.1.0          <- matches Factory-Firmware/microROS_Robot_V2.1.0.bin exactly
       wifi ssid : WIFI_SSID      <- placeholder, never configured
        agent ip : 192.168.1.100  <- placeholder, neither NIC on this PC
      agent port : 8090
        car type : CAR_TYPE_RPI5  <- serial mode, NOT the WiFi/computer variant
   ros domain id : 20
 serial baudrate : 921600
   servo offsets : 0, 0   |  motor pid: 1.00, 0.20, 0.20  |  imu yaw pid: 1.00, 0.00, 0.20
```

⚠️ **Never run `config_robot.py` as shipped.** Its `__main__` block immediately *writes*
placeholder config — `set_wifi_config("ssid123","passwd123")`,
`set_udp_config([192,168,2,116], 8090)` — and resets the servo offsets and both PID sets.
Reading the board must be done by importing `MicroROS_Robot` and calling only `read_*`
methods; see `reboot_device()` (a DTR/RTS toggle into the 5 s config window).

Also confirmed: the in-kernel `cp210x` driver bound the board to `/dev/ttyUSB0` with no
intervention, so the Windows CP2102 driver in the vendor bundle is irrelevant here.

### Where `/odom` actually comes from — corrects an earlier note

`yahboomcar_base_node base_node_X3` was run against live board data. It starts fine on
Jazzy and broadcasts `/tf`, but **publishes no `/odom` topic** — reading the source, it
has a `TransformBroadcaster` and no publisher of any kind. An earlier note in this file
and in `CLAUDE.md` claimed it produced `/odom` + TF; that was wrong.

The real chain, from `yahboomcar_bringup_launch.py`:

```
firmware  ──/odom_raw──┐
          ──/imu (raw)─┴─▶ imu_filter_madgwick ──▶ fused orientation
                                    └──▶ robot_localization EKF ──▶ /odom  + odom→base_footprint TF
                                                                     └──▶ Nav2 (odom_topic: "odom")
```

`base_node_X3` is **not in that launch**. It is a standalone alternative for running
without the EKF; using both would have two nodes broadcasting the same
`odom`→`base_footprint` transform. Its `pub_odom_tf` parameter is dead code — declared
and read into a member that is never tested, so `sendTransform` is unconditional.

## ✅ WiFi-UDP transport works — and a vendor bug in bringup, now fixed

The board was switched to `CAR_TYPE_COMPUTER` / `192.168.1.123:8090` and connects over
WiFi. Rates over UDP match the contract as closely as they did over serial:
`/scan` 12.508, `/imu` 25.026, `/odom_raw` 11.074, `/battery` 1.002.

**Provisioning gotcha:** the SSID was first written without its underscore
(`IZZI5052.5` vs the real `IZZI_5052.5`) — one missing `0x5f` byte, and the car retries
forever with nothing but a slow-flashing LED to show for it. Verify the stored SSID
byte-for-byte, not by eye. The ESP32-S3 is also **2.4 GHz only**; `IZZI_5052.5` is
2.4-only, and `IZZI_5053.5` is dual-band, so either works, but a 5 GHz-only SSID never
would.

### The bringup bug

`yahboomcar_bringup_launch.py` as shipped **applied none of Yahboom's own param files**,
so the robot could not produce `/odom` at all — on Humble or Jazzy:

| | shipped | after fix |
|---|---|---|
| `ekf odom0` | `example/odom` — robot_localization's *demo* topic, unpublished | `/odom_raw` |
| `ekf imu0` | demo default | `/imu/data` |
| `imu use_mag` | `true` — on a 6-axis IMU with **no magnetometer** | `false` |
| imu input | `imu/data_raw` — unpublished; firmware gives `/imu` | remapped to `/imu` |
| ekf output | `odometry/filtered` | remapped to `/odom` |
| `/odom` | **never appeared** | **10.000 Hz**, matching configured `frequency` |

Root cause: it included `imu_filter_madgwick`'s and `robot_localization`'s **stock**
launch files. The variable `imu_filter_config` was computed and then never used.

Yahboom had written a correct EKF config all along — `odom0: /odom_raw`,
`imu0: /imu/data`, `two_d_mode`, proper frames — but left it unused in
`yahboomcar_multi/param/ekf_yahboom.yaml`. It is now copied to
`yahboomcar_bringup/param/ekf.yaml`.

**The fix matches Yahboom's own intent**, which is the reassuring part: their
multi-machine `yahboomcar_bringup_multi_ctrl.launch.xml` declares both nodes explicitly
with `use_mag: false` and `<remap from="odometry/filtered" to="odom"/>` — exactly what
the single-robot launch now does. They got it right in one place and wrong in the other.

**Node names matter:** ROS 2 binds parameters by node name. The YAML keys are
`imu_filter_madgwick` and `ekf_filter_node`, so the stock launch's node name of
`imu_filter` would not have bound the vendor params *even if* it had loaded them.

Not verified: the multi-machine launches, which need two robots.

## ⚠️ The car is differential, NOT mecanum — corrects the twin design

Measured from a scripted motion run with the car elevated (`tools/twin_motion_sequence.py`,
recorded to `MicroROS-assets/bags/twin_dataset`):

| commanded (vx, vy, wz) | `/odom_raw` vx | vy | wz |
|---|---|---|---|
| (0.15, 0, 0) | **0.170** | 0.000 | 0.126 |
| (−0.15, 0, 0) | **0.167** | 0.000 | 0.095 |
| **(0, ±0.15, 0)** | **0.000** | **0.000** | **0.000** |
| (0, 0, ±0.8) | ~0.01 | 0.000 | **1.04 / 1.01** |
| (0.105, 0.105, 0.4) | 0.123 | 0.000 | 0.473 |

**A pure strafe produces exactly zero on every axis — the motors never run.** Forward and
yaw track their commands closely. The firmware ignores `linear.y`.

I had assumed mecanum from the `Mcnamu_driver_X3` executable in `yahboomcar_bringup`
(*McNamu* = Mecanum). That was wrong: the vendor package ships drivers for several
chassis variants (`Mcnamu_driver_X3`, `Ackman_driver_R2`, …) and the executable's
existence says nothing about which one this board runs. **The firmware is the authority.**
`yahboomcar_twin` now uses differential IK by default, with `mecanum: true` retained for
the X3 variant.

### `/odom_raw` vs `/odom` for driving the twin

With the car on a stand, `/odom` (EKF) reports yaw rate ≈ **0.03** while `/odom_raw` says
**1.04**. That is the EKF working *correctly*, not a bug: `/imu` angular velocity is
0.000 throughout, because the elevated body genuinely is not rotating, and the filter
rightly trusts the IMU over free-spinning wheels.

Consequence for the twin: **wheel animation must come from `/odom_raw`**, or the wheels
stand still on the bench while the real ones spin. Base pose still comes from the EKF's
`odom`→`base_footprint` TF, so both remain correct on a stand and when driving. The
bridge defaults to `/odom_raw` for this reason.

### Twin bridge verified end-to-end

Replaying the bag through the bridge: all four wheels rotate (78.7 rad left, 86.5 rad
right — differing because the run includes rotation), same-side wheels agree to **0.000
rad** as the differential model requires, and `jq1_Joint` tracks `/servo_s1` to the exact
radian (−60..60° → −1.047..+1.047 rad).

**Dataset caveat:** with wheels off the ground there is no traction, so `/odom_raw`
reports travel that never happened. Fine for animating a twin — that is its purpose —
but the bag is **not** valid for judging odometry accuracy or for mapping.

## Isaac Sim twin — working, and the trap that cost the most time

`tools/isaac_twin_setup.py` builds the scene (robot referenced, ground, light, ROS
OmniGraph) and `tools/isaac_twin_verify.py` proves it moves. Verified against
`twin_dataset`: wheels 4.62–4.69 rad, `jq1` **1.995 rad** for a commanded 2.094,
`jq2` **1.371** for 1.396 — the shortfall is ordinary drive lag.

**The trap: `OnPlaybackTick`, and so the entire ROS graph, is driven by the application
update loop — not by physics stepping.** A `sim.step(render=False)` loop advances physics
while the graph never ticks, the subscriber receives nothing, and every joint reads
exactly `0.000`. That is indistinguishable from a wrong topic name, a domain-id mismatch
or bad wiring, which is why it was worth isolating rather than guessing at. `app.update()`
in the loop is the fix.

Ruled out along the way, in order: USD serialization (an in-process build failed
identically), a missing ROS environment (sourcing Jazzy changed nothing), and absent
publishers (`/joint_states` confirmed at 24.5 Hz throughout). The decisive diagnostic was
reading the subscriber's *own output attribute* — 0 joint names placed the break upstream
of the articulation.

Two secondary findings:

- **The importer applies `PhysicsDriveAPI` to all six joints but writes no gain values**,
  so stiffness defaults to zero and a position drive exerts no force. Gains are set in the
  scene layer so the regenerable import stays untouched.
- **A "did it move at all" check is too weak.** The first verification passed while the
  joints were merely settling under gravity. It now compares against what the recording
  actually commands.

## Nav2 on Jazzy — five breaking changes (corrects an earlier claim)

An earlier entry here said the Nav2 params "load without rejection". That was
**too strong, and wrong in the part that matters**: parameter *declaration* succeeded,
but plugin loading and lifecycle configuration did not. Running the vendor's
`navigation_dwb_launch.py` against Jazzy's Nav2 1.3.12 surfaced four separate breakages:

| # | Symptom | Cause | Fix |
|---|---|---|---|
| 1 | `class nav2_navfn_planner/NavfnPlanner does not exist` | Humble's `pkg/Class` plugin naming; Jazzy uses C++ `::` | 32 names across 6 files, incl. `nav2_recoveries`→`nav2_behaviors` |
| 2 | `ID [ComputePathToPose] already registered`, container died (exit -6) | Jazzy auto-loads standard BT nodes; re-declaring double-registers | removed 47 `plugin_lib_names` entries across 4 files |
| 3 | `parameter 'observation_sources' is not initialized` | `collision_monitor` is new in Jazzy's bringup | added a block; `min_height` 0.05 not the reference 0.15 |
| 4 | `Charging dock plugins not given!` | `docking_server` also new, aborts without `dock_plugins` | minimal block, never exercised |
| 5 | `Aborting bringup` — see below | AMCL will not publish `map→odom` without an initial pose | `set_initial_pose: true` in `dwb_nav_params.yaml` |

**Breakage 5 was only found once Nav2 was actually RUN**, which happened for the first
time against the simulator. The first four were found by launching and reading errors;
this one needs a robot, because AMCL cannot fail to localise until something asks it to.

It reports itself four messages downstream of its cause, which is why it is worth writing
out in full:

```
amcl:              AMCL cannot publish a pose or update the transform. Please set the initial pose...
global_costmap:    Invalid frame ID "map" passed to canTransform ... frame does not exist
global_costmap:    Failed to activate global_costmap because transform from base_link to map
                   did not become available before timeout
lifecycle_manager: Failed to change state for node: planner_server
lifecycle_manager: Failed to bring up all requested nodes. Aborting bringup.
```

Nav2 then sits half-activated — `amcl`, `map_server`, `controller_server` active;
`planner_server`, `bt_navigator`, `global_costmap` not — and nothing works. The costmap
error is the loudest and the least useful.

**Also on Jazzy: `slam_toolbox` is a lifecycle node** and comes up `unconfigured`. It
reads its parameters, logs its stack size, then never subscribes to `/scan` or publishes
`/map`, with no error anywhere. `ros2 topic info /scan` showing zero subscribers is the
tell. `slam_toolbox_launch.py` runs `nav2_lifecycle_manager` with `autostart` to drive it.
(That gets the node running at all; whether its tuning actually produces a clean map is
tracked separately — see [`slam-research/findings.md`](slam-research/findings.md).)

**And the vendor's `map_gmapping_launch.py` cannot work at all**: it includes the
`slam_gmapping` package, which was never ported past Humble. Left unmodified with a header
comment pointing at `slam_toolbox_launch.py`.

> **RETRACTED** — see "Gmapping is likely a write-off" below. `slam_gmapping` *was* ported,
> in seven `.h`→`.hpp` include lines, and `map_gmapping_launch.py` launches on Jazzy. This
> paragraph is left in place because it is what the log said at the time, and the mistake
> — declaring something impossible before trying it — is the point of keeping a log.

After these, **Nav2 navigated for the first time**: (0.05, −0.05) → (0.62, 0.00) against a
goal of (0.80, 0.00), peak 0.26 m/s. The 177 mm "final error" originally recorded here
is **RETRACTED**: the position came from `/odom` (frame `odom`) and the goal was in `map`,
which differ by SLAM's live correction, and the action status was never checked, so an
ABORTED goal would have counted as a pass. Nav2 did navigate; the accuracy is unmeasured
until nav2_smoke.py is re-run. See
[`simulation-guide.md`](simulation-guide.md).

On #3, the reference `min_height: 0.15` would have **discarded this robot's entire scan** —
`laser_frame` sits only ~0.129 m above `base_footprint` (`radar_Joint` z=0.0789 above
`base_link`, itself 0.05 above `base_footprint`). A default copied without checking the
robot's geometry would have produced a collision monitor that silently saw nothing.

Also fixed: `navigation_dwb_launch.py` hardcoded the default map to
`/home/yahboom/yahboomcar_ws/...` — the path inside Yahboom's own VM image, so it
resolved to nothing on any other machine.

**Result:** all eleven nodes now reach `inactive` (configured). Activation stops at
`transform from base_link to odom did not become available`, which needs the robot
running — the expected hardware limit, not a port bug.

## Isaac Sim digital twin

**Isaac Sim 6.0.1** installed (binary workstation build, 13.0 GB download, MD5 verified,
~27 GB installed). It runs on the **RTX 5070 Ti** — detected as `sm_120` Blackwell with
CUDA 12.9 — which needed ≥5.1.0, so 6.0.1 was the right pick.

Two install notes:

- Extraction hits ext4's 255-character filename limit on a file under `tests/doc_snippets/`.
  Re-run with `-x 'tests/*'`; nothing in the runtime depends on it.
- `isaac-sim.compatibility_check.sh` is an interactive GUI tool and simply hangs when run
  headless. It is not a validity check in that context — use a headless `SimulationApp`
  instead.

### URDF → USD

[`tools/urdf_to_usd.py`](../tools/urdf_to_usd.py) converts headless. Three things cost
real time and are worth knowing:

- **The API changed in 6.0.1.** The old `from isaacsim.asset.importer.urdf import _urdf`
  plus the `URDFParseAndImportFile` kit command are gone, replaced by a class-based
  `URDFImporter` / `URDFImporterConfig`. Note `usd_path` is a **directory**, not a file.
- **The importer extension is not enabled** in the default headless experience;
  `enable_extension('isaacsim.asset.importer.urdf')` is required or the import silently
  does nothing.
- **Isaac's carb logger swallows `print()`** once `SimulationApp` starts. A failed run
  therefore looks like a silent success: exit 0, no output, no USD. The tool writes its
  report to a file for exactly this reason — that is what finally surfaced the real
  `ImportError`.

Result: all 8 joints imported, **all 6 movable joints present** (`zq/yq/yh/zh_Joint` as
`PhysicsRevoluteJoint`, `jq1/jq2_Joint` for the gimbal), with `imu_Joint` and
`radar_Joint` correctly preserved as `PhysicsFixedJoint` (`merge_fixed_joints=False`),
and **9 meshes — one per link**. 18.3 MB of STL compresses to a 4.0 MB USD crate.

**A false negative worth knowing about.** Verifying the geometry first reported
`meshes: 0`, which looks identical to a failed import. Two separate things caused it:
payloads are not loaded unless you pass `Usd.Stage.LoadAll`, *and* the importer emits
**instanced** geometry, which `stage.Traverse()` silently skips. Only
`stage.Traverse(Usd.TraverseInstanceProxies())` sees it. The 9 meshes live behind
instance proxies under `/tn__micro40_XB/Geometry/base_link/...` (the mangled prim name
is USD's TinyName encoding of the URDF's `micro4.0`, whose `.` is not a legal
identifier). `tools/urdf_to_usd.py` now traverses correctly, so its report no longer
lies about a good asset.

### The bridge

[`yahboomcar_twin`](../yahboomcar_ws/src/yahboomcar_twin/) publishes `/joint_states` for
the twin. The gap it closes: **the firmware exposes no wheel encoders**, so wheel angles
are derived from body twist by mecanum IK and integrated. They are **visual only** and
must never re-enter state estimation; the node says so on startup. The gimbal is real —
`/servo_s1` and `/servo_s2` are commanded angles onto `jq1`/`jq2_Joint`.

Geometry is measured, not guessed: **wheel radius 0.024 m** from the bounding box of
`zq_Link.STL` (48 mm diameter; matching X and Z extents confirm rotation about Y), and
`lx=0.0475`, `ly=0.0675` from the URDF joint origins.

IK verified by direct unit test (no ROS timing): `+vx` rolls all four forward, rotation
gives all four a shared joint sign, and strafe gives the LF+RR against RF+LR diagonal.
Every sign is a parameter, since direction cannot be confirmed until the sim renders.

`description_launch.py` gained `use_joint_state_publisher`; its placeholder publisher
emits zeros and would otherwise interleave with the bridge on `/joint_states`.

## Headline result

**Yahboom's 11 workspace packages _compile_ on Jazzy with zero source changes.** Building
is not the same as working: `yahboomcar_bringup` built fine and was still functionally
broken (see the bringup bug above). Compilation was never the hard part.
`colcon build --symlink-install` finished **11/11, 0 failures, first attempt** — including
the C++ packages (`yahboomcar_base_node`, `robot_pose_publisher_ros2`) and the rosidl
interfaces (`yahboom_web_savmap_interfaces`). The only stderr was a benign setuptools
`Unbuilt egg for pytest-repeat` warning, unrelated to the port.

The **one** genuine source change in the entire port is in the third-party
`slam_gmapping`: 7 include lines from `.h` to `.hpp`. Total: **13/13 packages**.

The Humble→Jazzy port is therefore **not a code-migration problem** — and with the
compatibility gate now passed, what remains is purely dependency installation and board
provisioning.

---

## Verified without the car

### Build — 13/13 packages

`laserscan_to_point_publisher`, `robot_pose_publisher_ros2`, `yahboom_app_save_map`,
`yahboom_web_savmap_interfaces`, `yahboomcar_base_node`, `yahboomcar_bringup`,
`yahboomcar_ctrl`, `yahboomcar_description`, `yahboomcar_laser`, `yahboomcar_multi`,
`yahboomcar_nav`, plus `openslam_gmapping` and `slam_gmapping`. All executables the PDFs
invoke are present, including
`yahboomcar_ctrl yahboom_keyboard`, `yahboom_joy`, and `yahboomcar_base_node base_node_X3`.

### Launch files — **37/37 parse clean**

After installing the apt set below and porting `slam_gmapping`, every launch file in the
workspace parses. The history is worth keeping, because it shows where the effort
actually was:

| Stage | Result |
|---|---|
| Bare Jazzy desktop | 27/35 — 8 failures, all missing packages |
| After apt deps | 35/36 — only `slam_gmapping` left |
| After the gmapping port | **37/37** |

### The original 27/35 run — **zero Jazzy API breakage**

Ran `ros2 launch <pkg> <file> --show-args` against every launch file, which executes the
launch description and surfaces API breakage. All 8 failures are **missing packages, not
port bugs** — each resolves once the apt set below is installed:

| Failing launch | Wants |
|---|---|
| `yahboomcar_bringup/yahboomcar_bringup_launch.py` | `imu_filter_madgwick` → `ros-jazzy-imu-tools` |
| `yahboomcar_nav/navigation_dwb_launch.py` | `nav2_bringup` |
| `yahboomcar_multi/{robot2_nav,test_tf}_launch.py` | `nav2_bringup` |
| `yahboomcar_multi/{bringup,navigation,robot1_nav}_launch.py` | `nav2_common` |
| `yahboomcar_nav/map_gmapping_launch.py` | `slam_gmapping` — source-only, now ported |

Notably clean: all `.launch.xml` files, both cartographer launches, all four
`yahboomcar_description` launches, and both `robot{1,2}_navigation_dwb_launch.py`.

### URDF — valid, one dead file removed

The three URDFs actually referenced by launch files parse clean and resolve all mesh
references: `MicroROS.urdf` (9 links, 8 joints, 18 meshes) and the two multi-robot
variants.

**Removed `yahboomcar_robot2.urdf`** — referenced by nothing, and 16 of its 18 mesh refs
point at STLs that were never shipped (`left_front_wheel.STL`, `left_back_wheel.STL`, …).
Leftover from a different Yahboom chassis.

### micro-ROS agent — plumbing proven

`microros/micro-ros-agent:jazzy` pulled and run with `--net=host`; it binds
`0.0.0.0:8090` (confirmed via `ss -lunp`) and logs `UDPv4AgentLinux | init | running...`.
So when the car is connected, a failure is unambiguously a **client/agent version**
problem, not Docker or networking.

### ESP32 firmware toolchain — validated end to end

Yahboom's own `microros_samples/publisher` **built clean, unmodified**, against
**ESP-IDF v5.4.1 + `micro_ros_espidf_component` branch `jazzy`** (commit `16cf0d5`),
producing `main.bin` at 0xc7c50 bytes (22% of the app partition free).

**This empirically disproves the PDFs' ESP-IDF v5.1.2 requirement.** That figure belongs
to the component's obsolete humble branch (the v3.0.1/June-2023 snapshot vendored in
`Samples/extra_components.tar.gz`). The jazzy branch README confirms support for
IDF v5.2, v5.3, v5.4, v5.5 and v6.0.

Recipe:

```bash
source ~/esp/v5.4.1/esp-idf/export.sh
pip3 install catkin_pkg colcon-common-extensions lark   # into the IDF venv
# layout the samples expect: <root>/extra_components/micro_ros_espidf_component
#                            <root>/microros_samples/<sample>
git clone -b jazzy https://github.com/micro-ROS/micro_ros_espidf_component.git
idf.py set-target esp32s3    # rebuilds libmicroros, ~90 s configure
idf.py build
```

---

## Predictions that were wrong

Recorded honestly, since the earlier plan budgeted real time against them:

- **"Nav2 params will need significant rework."** Overstated. `dwb_nav_params.yaml`
  (349 lines) already uses the modern layout — `behavior_server`, `smoother_server`,
  `velocity_smoother`, `robot_model_type: "nav2_amcl::DifferentialMotionModel"` — i.e.
  late-Humble, close to Jazzy. `default_nav_to_pose_bt_xml` is already commented out.
  The predicted delta was `plugin_lib_names` (line 55). **That prediction was right and
  my later "disproved" note was wrong** — see the Nav2 section above. Nodes *starting*
  is not the same as plugins *loading*; `plugin_lib_names` did break, along with three
  other things.
- **"Launch files are the largest risk surface."** Wrong. 111 `launch` / 42 `launch_ros`
  imports, and not one Jazzy API break among them.
- **"`declare_parameter` without a default will bite."** No bare calls exist.
- **"Gmapping is likely a write-off."** Wrong — it was the *easiest* real fix.
  `openslam_gmapping` built unmodified; `slam_gmapping` needed only 7 include lines
  changed from `.h` to `.hpp`. See the change log.
- **"The IMU config will need fixing for the 6-axis part."** Already correct:
  `yahboomcar_bringup/param/imu_filter_param.yaml` sets `use_mag: false`. Yaw drift on
  the ICM-42670-P is inherent, not a misconfiguration.

## Dependency substitutions

Found by inspection and runtime failure, not `rosdep` — Yahboom's `package.xml` files
declare only linters.

| Vendor artifact | Jazzy replacement | Status |
|---|---|---|
| vendored `robot_localization` (empty dir) | `ros-jazzy-robot-localization` 3.8.3 | ✅ already installed |
| `imu_ws/src/imu_tools-humble` | `ros-jazzy-imu-tools` 2.1.5 | ❌ to install |
| `import PyKDL` (6 files) | `python3-pykdl` 1.5.1 — **`ros-jazzy-python-orocos-kdl` does not exist** | ✅ already installed |

Already present: `joint-state-publisher-gui`, `xacro`, `robot-localization`,
`tf-transformations`, `python3-pykdl`.

All installed. One item outstanding:

```bash
sudo apt install python3-transforms3d      # 0.4.1+ds-1
```

`pip3 install transforms3d` fails on noble under PEP 668 (externally-managed
environment). A venv is the wrong fix here — ROS 2 nodes launched by `ros2 run`/`ros2
launch` would not see it. Use the Debian package, which lands in the system path the
nodes actually import from.

## ESP-IDF cleanup — done

The diagnosis was worse than first recorded: **three** registries, not two. `eim` keeps
its own, and it knew only about v6.0.1.

| Registry | Before | After |
|---|---|---|
| `eim` (0.12.3) | only `v6.0.1` | unchanged — correct about what it manages |
| `~/.espressif/esp_idf.json` | `~/esp/esp-idf` mislabelled **"6.0.0"** | corrected to `"5.5-dev-master"` |
| `~/.espressif/idf-env.json` | `~/esp/esp-idf` mislabelled **"6.0"** | **retired** (`.retired`, plus timestamped `.bak`) |

Actual versions: `~/esp/esp-idf` = `v5.5-dev-3951-ga74725a31b` on branch `master` (this
drift is what caused the mislabelling); `~/esp/v5.4.1/esp-idf` = clean checkout at tag
`v5.4.1`; `~/.espressif/v6.0.1/esp-idf` = v6.0.1, eim-managed.

Reclaimed **1.2 GB**: deleted the redundant `~/esp/esp-idf-v5.4.1.zip` (the extracted
tree is a valid git checkout at the tag) and the empty `~/esp/v5.2/`.

**Rules going forward:** one tree per release tag in a version-named directory; never
leave a tree on `master`; activate per-terminal with `export.sh`, never from `~/.bashrc`.
This project pins **v5.4.1 + component branch `jazzy`**.

---

## Still unknown

1. **Nav2 end-to-end behaviour** — params are accepted (see above), but planning and
   control need the robot, a map and live TF.
3. **Runtime Python imports** — the build does not exercise them; `ament_python` packages
   only fail at run time.
4. **Everything behavioural** — odometry, TF correctness, mapping, navigation.

## Change log

| Commit | Change | Reason |
|---|---|---|
| `434ac94` | CLAUDE.md, porting notes, .gitignore | keep 721 MB vendor drop out of git; front-load the Humble/Jazzy mismatch |
| `8201f80` | Import `yahboomcar_ws` unmodified | baseline to diff every later fix against |
| `d3fcd35` | Drop vendor cruft | backup/duplicate nav params, 4 unreferenced stale maps |
| `4abc2ab` | Remove `yahboomcar_robot2.urdf` | unreferenced, 16/18 mesh refs missing |

## Python environment: scipy/numpy ABI mismatch (RESOLVED) and the venv policy

**Symptom, now fixed.** `scipy.spatial`, `scipy.optimize`, `scipy.linalg` and
`scipy.stats` all raised `ValueError: numpy.dtype size changed, may indicate binary
incompatibility. Expected 96 from C header, got 88 from PyObject`. `import scipy`
succeeded (warning only); every compiled submodule failed.

**Cause.** A pip-installed **numpy 2.2.1** in `~/.local/lib/python3.12/site-packages`
shadowed apt's **1.26.4**, while apt's **scipy 1.11.4** is compiled against the numpy 1.x
ABI. Nothing in `~/.local` declared a numpy dependency, so it was effectively orphaned —
`pptx`, `pyfingerprint`, `pyserial` and `xlsxwriter` all live there and none needs numpy.

**Fix applied.** `pip install --user --break-system-packages "scipy>=1.14"`, giving
scipy 1.18.0 next to numpy 2.2.1 in `~/.local`. PEP 668 blocks a plain `--user` install
on Ubuntu 24.04 — the flag only writes to `~/.local` and leaves apt's scipy on disk, so
it reverses with `pip uninstall scipy`.

Verified after: rclpy, ROS messages, `rosbag2_py` and `tf2_ros` all import; 96 tests
across the three packages pass; the car remained reachable.

**Why it mattered.** scipy's `cKDTree` makes scan matching **6.1x faster** — mean 110 to
18 ms, p95 485 to 43 ms on real 355-point scans. That is the difference between needing
decimation plus a time budget to hold 12 Hz, and running full resolution at the sensor's
own rate. Measured live afterwards: `/odom_laser` publishes at **12.503 Hz**, matching
every scan.

`yahboomcar_localization` uses `cKDTree` when it imports and a numpy brute-force
fallback when it does not, with a test asserting the two agree exactly. The fallback is
not decoration: it is what let the package work while scipy was broken.

### Policy: use the venv, do not pip-install into user or system scope

A venv exists at **`~/.venvs/microros`**, created with `--system-site-packages` so rclpy
and ROS messages still resolve:

```bash
source ~/.venvs/microros/bin/activate
```

Two things about it are worth knowing before relying on it:

- **Debian's `dist-packages` is not on the venv path by default.** `--system-site-packages`
  adds `/usr/lib/python3.12/site-packages`, but apt's Python packages actually live in
  `/usr/lib/python3/dist-packages`, so `import yaml` — and therefore `import rclpy` —
  failed until a `debian-dist-packages.pth` was added to the venv's site-packages.
- **Adding that path pulls in apt's numpy 1.26.4**, which then shadowed the venv's own
  numpy and broke the venv's scipy 1.18 in exactly the same way as the original bug. The
  venv therefore has its own numpy installed so the pair is self-consistent.

- **`ros2 run` and launch files use the system interpreter**, so a node started that way
  does not see the venv unless it is activated in that shell. The venv protects ad-hoc
  tooling more than it protects ROS nodes, which is why the system-scope scipy install
  was done as well.

**Rule for future work in this repo: no `pip install` into user or system scope.** Use
the venv. The original break came from exactly that, and it silently disabled scipy for
everything on the machine, not just this project.

### Audit: what else numpy 2 had broken

Scanning all 187 ROS 2 Python modules under `/opt/ros/jazzy/lib/python3.12/site-packages`
after the scipy fix — **184 import cleanly, 3 fail**:

| module | cause | status |
|---|---|---|
| `transforms3d` | apt 0.4.1 calls `np.maximum_sctype`, **removed in numpy 2.0** | **FIXED** — 0.4.2 |
| `image_geometry` | imports `cv2`; apt opencv 4.6.0 compiled against the numpy 1.x ABI | open, not blocking |
| `controller`, `vehicle` | `KeyError: 'WEBOTS_HOME'` — Webots not installed | unrelated to numpy |

**`transforms3d` mattered far more than its own name suggests.** It is a dependency of
`tf_transformations`, `tf2_geometry_msgs` and `tf2_sensor_msgs`, so while it was broken,
**any Python code doing pose transforms between frames was broken too** — Nav2 helpers,
the twin, and anything else reaching for TF maths. Fixed with:

```bash
pip install --user --break-system-packages --upgrade transforms3d   # 0.4.1 -> 0.4.2
```

Verified functionally rather than by import alone:
`tf_transformations.quaternion_from_euler(0, 0, π/2)` → `z=0.7071, w=0.7071`.

**`cv2` is left broken deliberately.** This robot has no camera — zero image topics in the
firmware contract and zero live — so `image_geometry` is dead weight here. `pip install
opencv-python` would fix it if a camera is ever added; until then it is a large dependency
bought for nothing. Recorded so the failure is recognised rather than rediscovered.

### Do NOT bulk-update from `pip list --outdated`

Inside a `--system-site-packages` venv, `pip list --outdated` reports **the entire apt
Python inventory** as outdated — `angles`, `apsw`, `breezy`, everything ROS ships.
"Upgrading" them installs pip copies that shadow the apt versions the ROS stack is built
against. That is precisely the failure this whole section documents, at a hundred times
the scale.

Update a package only when something is **demonstrably broken or demonstrably needed**, and
prefer apt. The two pip installs in this project each fixed a specific, verified breakage:
`scipy` (all compiled submodules dead) and `transforms3d` (the TF stack dead).


---

## CI test result, categorised (2026-08-07)

`colcon test` reports **315 tests, ~125 failures, 5 skipped** (the count drifts a few
between runs; an audit measured 125 where an earlier run said 121), which looks alarming and is
not. Every failure is inherited lint or style debt in VENDOR-derived packages. Confirmed
by parsing the xunit output rather than by assertion:

| category | failures | what it is |
|---|---:|---|
| `cpplint` | 68 | `yahboomcar_base_node` C++ style |
| `flake8` | 45 | vendor Python style |
| `copyright` | 26 | vendor files with no copyright header |
| `uncrustify` | 16 | C++ formatting |
| `lint_cmake` | 14 | CMakeLists style |
| `pep257` | 9 | docstring style |
| `xmllint` | 8 | needs a network DTD fetch; fails offline |

**Every failing pytest case is `test_copyright`, `test_flake8` or `test_pep257`.** There
is not one functional test failure anywhere in the workspace.

The four first-party packages are clean:

| package | tests | failures |
|---|---:|---:|
| `yahboomcar_safety` | 84 | 0 |
| `yahboomcar_localization` | 48 | 0 |
| `yahboomcar_sim` | 22 | 0 |
| `yahboomcar_twin` | 16 | 0 |

**Deliberately not fixed.** Reformatting vendor source to satisfy `ament_copyright` would
destroy the upstream diff, which is the thing that makes this port reviewable, and it has
nothing to do with whether the robot is safe to drive. The number is recorded here so
nobody has to re-derive it, and so a NEW functional failure is visible against a known
baseline rather than lost in the noise.
