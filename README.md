# Yahboom ESP32 MicroROS car — ROS 2 Jazzy port, safety layer, and simulator

A fork of [YahboomTechnology/Mirco-Ros-Car_VM](https://github.com/YahboomTechnology/Mirco-Ros-Car_VM),
which ships 162 course PDFs and no source. This repo carries the vendor workspace ported
from **Humble to Jazzy**, a lidar safety governor, lidar odometry, and a simulator faithful
enough to develop the whole stack against without touching the robot.

**Every command below that can be executed without the car is executed by
[`tools/test_readme.py`](tools/test_readme.py)**, which exits nonzero if any of them
fails — and which fails on a command that carries no tag at all, because silence is how
untested commands get into documentation. The ones that genuinely need hardware are
labelled in place and not run. The count is at the [bottom](#coverage).

Yahboom's original README is at [`docs/vendor-readme.md`](docs/vendor-readme.md), byte-identical
below a four-line header, so the upstream diff still works.

---

## ⚠️ Before you touch the robot

**The firmware has no command watchdog. A commanded speed is retained indefinitely.**

Measured three ways, and reconfirmed after a full power cycle: the car held 0.15 m/s for
45 s with nothing publishing, and stopped only on an explicit zero. `config_robot.py`
exposes no timeout, and Yahboom ships no firmware source, so this is not configurable.

- **Any crash of any component leaves the car driving.** A `SIGKILL`ed node cannot publish
  a stop.
- **Wi-Fi loss is unmitigable from this PC.** When the link goes, nothing here can reach
  the board.
- `cmd_vel_deadman` covers a publisher dying — measured 693 ms and 762 ms. It covers
  nothing else.
- **Keep a hand on the power switch.** It is the only stop that always works.

Read [`docs/safety-case.md`](docs/safety-case.md) before driving on a floor, and
[`docs/first-floor-procedure.md`](docs/first-floor-procedure.md) for the staged procedure.
Real stopping distance has **never been measured**.

---

## Run the simulation

No hardware, no GPU. One command brings up a simulated robot, the **real** bringup stack,
the safety governor, lidar odometry, SLAM, RViz, and a patrol driving it:

```bash test:lifecycle
./tools/simctl start
```

It waits on evidence — topics actually publishing, `slam_toolbox` actually reaching
`active` — never on a fixed sleep. A sleep is why SLAM once appeared to start and then
silently did nothing. Expect about 40 s.

Stop it. **This zeroes the robots before killing anything.** The reverse order leaves a
latched command running on a robot with no watchdog, which is exactly how a runaway ended
up 12 m outside a 4 m room:

```bash test:lifecycle
./tools/simctl stop
```

Check what is running and where — process list, domain, robot pose, SLAM state, and the
count of stale `/dev/shm/fastrtps*` segments that silently block new DDS participants:

```bash test:auto
./tools/simctl status
```

Drive it yourself, with the same keys the Yahboom course PDFs teach —
`u i o / j k l / m , .`, `q/z` for speed. This runs the **vendor's own**
`yahboom_keyboard` node, unmodified; if the governor is up the keys are automatically
routed through it (`/cmd_vel_raw`), exactly as `safe_teleop_launch.py` does on the real
robot. Before starting, it **silences any competing command source** (the patrol, Nav2)
— two controllers interleave and the firmware model latches whichever command lands
last, which reads as "the car keeps driving no matter what I press".

Speed: the keyboard starts at 0.2 m/s and `q` raises it 10 % per press. **The governor
then caps at 0.35 m/s** (the floor-safety value) — that is why a governed session feels
slow. For a fast one: `simctl start --no-patrol --max-speed 1.0`, or bypass with
`teleop --direct`. The simulated firmware accepts up to 1.0 m/s — the vendor keyboard's
own limit, an **assumption**; the real top speed is unmeasured.

Interactive — it reads your terminal — so the test suite cannot press its keys;
verified instead by driving keys through a pty: `i` moved ground truth 0.798 m forward,
`,` 0.297 m back, with the governor in the loop:

```bash test:skip
./tools/simctl teleop
```

Or let it drive itself, or stop one domain explicitly:

```bash test:longrunning
./tools/simctl patrol
```

```bash test:sim
./tools/simctl estop --domain 66
```

`estop` only publishes zeros — it never kills the micro-ROS agent or any hardware node, so
it is safe to point at the car's domain (`--domain 20`). It stops a robot that is
listening; it cannot stop one whose link is down.

`start` takes `--slip N` to make the wheels lie, and `--no-rviz`, `--no-slam`,
`--no-safety`, `--no-patrol`, `--domain N` to leave pieces out. It refuses to start on a
domain where `YB_Car_Node` is answering.

### Which simulator is which

| | 2D sim (`yahboomcar_sim`) | Isaac | the floor |
|---|---|---|---|
| Publishes the firmware contract | yes | yes (`/scan` rate is calibrated) | — |
| Physics and collisions | **none** | yes | yes |
| Startup | ~40 s | ~90 s | — |
| Good for | developing the stack | physics, appearance, the twin | **measuring the robot** |

```bash test:skip
./tools/simctl start --backend isaac              # a window opens; ~90 s
./tools/simctl start --backend isaac --no-isaac-gui
```

Isaac replaces only the **firmware**, exactly as the 2D robot does, so the real bringup,
the governor, SLAM and Nav2 all sit on top of it unchanged.

**Driving feel**: linear tracks to ~105 % up to 0.5 m/s (66 % at 1.0 — front-drive
traction limit); yaw tracks ~98 % up to 1.0 rad/s and saturates near 1.2. The wheels are
analytic cylinders with a low-friction rear pair (a stated modelling choice — PhysX has
no anisotropic friction), and yaw commands carry measured slip-compensation feedforward,
as real skid-steer firmware does. Full investigation trail in
[`docs/handoff-audit.md`](docs/handoff-audit.md).

⚠️ **`/scan`'s rate is CALIBRATED, not derived — treat it as approximate until verified.**
The RTX lidar emits a measured 72 messages per second of *render* time and ignores the
`scanRateBaseHz = 12` authored on its prim — nobody has explained that number. The runner
paces renders closed-loop against wall time to target 12 Hz, but an audit measured
**14.1 Hz** under the earlier open-loop pacing while the runner's own log looked exact,
so: the internal log prints an *estimate*, and only
`./tools/check_isaac_contract.py` — an external subscriber — measures the real rate. Run
it before trusting any timing (including SLAM behaviour) from an Isaac session.
`--slip` is a 2D-simulator knob and is ignored here: Isaac has real contact physics.

**Neither simulator can measure the robot.** No stopping distance, no odometry accuracy,
no real latency — deadman timings in simulation are ~200 ms optimistic because there is no
Wi-Fi hop. The 2D sim has *no collisions at all*. See
[`docs/simulation-guide.md`](docs/simulation-guide.md).

What makes any of this worth doing: the simulator replaces the **firmware**, not the
stack. `yahboomcar_bringup`, the EKF, the governor, SLAM, Nav2 and RViz all run against it
unmodified, so anything made to work in simulation is the real stack working.

---

## Run the real robot

Start the micro-ROS agent and leave it running. **This one needs the real robot** — there
is no board to bridge to otherwise, so the suite does not execute it. Stop it with Ctrl+C,
never by closing the terminal, or the container lingers and the next start fails:

```bash test:hardware
docker run -it --rm -v /dev:/dev -v /dev/shm:/dev/shm --privileged --net=host \
  microros/micro-ros-agent:jazzy udp4 --port 8090 -v4
```

Then check the sensors are alive — **not merely publishing**. This runs against anything
that satisfies the firmware contract, so the suite executes it against the simulator:

```bash test:sim
./tools/sensor_health.py
```

On the **real robot** add a rotate window, which the suite cannot execute because nobody
is there to turn the car:

```bash test:hardware
./tools/sensor_health.py --rotate-window 75
```

The rotate test is not optional here. **The gyro is intermittently faulty** (confirmed in
3 of 5 informative runs), and at rest a working gyro and a broken one both read exactly
`0.000000` — a stationary check cannot tell them apart. Turn the car by hand during the
window; the lidar independently witnesses whether it really rotated.

Then bring it up and drive it under the governor. `yahboomcar_bringup_launch.py` is
already executed by the suite — `simctl start` includes it **unmodified** on top of the
simulated firmware — but the pair below is what you run on the **real robot**, and
`safe_teleop_launch.py` needs a terminal to read keys from, so neither is executed here:

```bash test:hardware
ros2 launch yahboomcar_bringup yahboomcar_bringup_launch.py
ros2 launch yahboomcar_safety safe_teleop_launch.py
```

The board can be reset over USB serial without reaching for the power switch. Needs the
**physical robot** on `/dev/ttyUSB0`; it restarts the processor only, so it cannot clear a
fault held in a peripheral:

```bash test:hardware
./tools/board_reset.py
```

---

## Mapping and navigation

`simctl start` already runs SLAM. To run it by itself, against the simulator or the real
robot — the launch is the same either way:

```bash test:longrunning
ros2 launch yahboomcar_nav slam_toolbox_launch.py
```

`slam_toolbox` is a **lifecycle node on Jazzy** and comes up `unconfigured`, where it
publishes nothing and reports no error. The launch configures and activates it; if you
start the node by hand, you have to do that yourself.

Save a map, then navigate against it. **The suite does not execute these three** — they
need a map that does not exist yet, and `navigation_dwb_launch.py` never exits. This
sequence was run by hand against the simulator. **The 177 mm result previously quoted
here is retracted**: it compared an `odom`-frame pose against a `map`-frame goal and never
checked the action status. Nav2 did navigate; how closely is unmeasured until re-run:

```bash test:skip
ros2 run nav2_map_server map_saver_cli -f my_map
ros2 launch yahboomcar_nav navigation_dwb_launch.py maps:=/abs/path/my_map.yaml
./tools/nav2_smoke.py --x 0.8 --y 0.0
```

⚠️ **Nav2 bypasses the safety governor** and the navigation launch starts no deadman, so
on the real robot it drives with nothing between it and the motors. `nav2_smoke.py`
refuses hardware unless explicitly overridden.

`map_gmapping_launch.py` **works**, contrary to what three files in this repo used to say.
`slam_gmapping` was written off as unportable without anyone trying it, then ported in
seven lines — tf2 headers moved from `.h` to `.hpp`:

```bash test:longrunning
ros2 launch yahboomcar_nav map_gmapping_launch.py
```

Verified beyond "it starts": against the simulator it scan-matched through 31 map updates
with a particle filter `neff` of 29.4/30, and published an occupancy grid with **604
occupied and 5859 free cells** at 0.05 m. `slam_toolbox` is still the better choice —
lifecycle-managed, actively maintained, and what `simctl` starts — but gmapping is a real
second opinion, not a broken file.

---

## Tools

Run any of them with `--help`.

**Simulation**

| tool | what it does |
|---|---|
| `simctl` | start/stop/status a simulation; `stop` zeroes robots before teardown |
| `sim_patrol.py` | drive a simulation in a square; refuses hardware |
| `arena_observability.py` | where in a room the lidar can tell that the robot moved |

**Isaac and the digital twin**

| tool | what it does |
|---|---|
| `urdf_to_usd.py` | headless URDF→USD, working around three importer changes in 6.0.1 |
| `build_arena.py` | build the Isaac arena, with a parameter-verified 2D RTX lidar |
| `sim_runner.py` | drive Isaac physics; `--ros` publishes the firmware contract |
| `isaac_twin_setup.py` | the OmniGraph that drives the twin's joints |
| `isaac_twin_verify.py`, `verify_twin.py` | does the twin follow a real pose? Nonzero when not |
| `twin_motion_sequence.py` | regenerate the twin validation bag |
| `check_isaac_contract.py` | does a backend really publish the firmware contract? |
| `check_odom_properties.py` | does `/odom_raw` behave like encoders — signed, and showing slip? |

**Safety and measurement**

| tool | what it does |
|---|---|
| `sensor_health.py` | are the sensors alive, or just publishing? Catches a stuck channel |
| `test_failsafe.py` | does the car stop when its command path dies? It does not |
| `measure_braking.py` | stopping distance, with validity gates that refuse impossible data |
| `measure_latency.py` | system response time, elevated |
| `test_launch_preflight.py` | can the floor launch pass its own preflight? |
| `car_selftest.py` | end-to-end hardware check with a bag recording |
| `board_reset.py` | reset the ESP32 over USB serial |
| `provision_board.py` | safe board provisioning — **not** the vendor's `config_robot.py` |

**Estimation and analysis**

| tool | what it does |
|---|---|
| `sensor_agreement.py` | cross-check encoders, IMU and lidar against each other |
| `ekf_ab_test.py` | A/B the two EKF configurations under pure slip |
| `umbmark.py`, `check_odom_vs_imu.py`, `check_body_moved.py` | odometry calibration and cross-checks |
| `lidar_view.py` | quick lidar visualisation |
| `nav2_smoke.py` | send Nav2 a goal, assert it is reached |
| `test_readme.py` | executes every command in this file |
| `_cmd_vel_safety.py` | shared guards: refuse hardware, always zero on exit (imported, not run) |

---

## Tests

170 of them, none needing hardware — 84 safety, 48 localization, 22 simulator,
16 twin, plus the braking-provenance regressions. `colcon test` additionally reports
**125 failures out of 315** (`colcon test-result --all`; the count drifts a few between
runs) — **all** vendor lint, copyright and style in upstream packages, with zero
functional failures. The invariant to check is not the number but the category: every
failing pytest case is `test_copyright`/`test_flake8`/`test_pep257`, and the rest is
cpplint/uncrustify/xmllint. Breakdown in [`docs/porting-notes.md`](docs/porting-notes.md).

```bash test:auto
python3 -m pytest yahboomcar_ws/src/yahboomcar_safety/test/ -q
```

```bash test:auto
python3 -m pytest yahboomcar_ws/src/yahboomcar_localization/test/ -q
```

```bash test:auto
python3 -m pytest yahboomcar_ws/src/yahboomcar_sim/test/ -q
```

```bash test:auto
python3 -m pytest yahboomcar_ws/src/yahboomcar_twin/test/ -q
```

And the suite that checks this file — `skip`, because a suite that ran itself would
recurse forever:

```bash test:skip
./tools/test_readme.py
```

It tags every fenced command with what it needs (`auto`, `lifecycle`, `sim`,
`longrunning`, `hardware`, `skip`), runs everything it can, and **fails on an untagged
command** — silence is how untested commands get into documentation. A `hardware` command
whose surrounding prose does not admit that it needs hardware is also a failure. All three
of those failure modes were confirmed against deliberately broken copies of this file
before the suite was trusted.

---

## Status — what is actually true

| | state |
|---|---|
| Humble→Jazzy port | **builds**, 17/17 packages, all launch files parse |
| Safety governor + deadman | **measured on hardware** — stops a dead publisher in 693–762 ms |
| Firmware command watchdog | **does not exist**, measured three ways |
| SLAM (`slam_toolbox` and gmapping) | **both map in simulation**; gmapping was wrongly written off |
| Nav2, RViz | **run in simulation**; goal accuracy RETRACTED, awaiting re-measurement |
| Lidar odometry | works on bags and on the elevated car; **never run on a moving robot** |
| Corrected EKF config | **bench-validated under pure slip** (6 mm vs the vendor's 2239 mm); untested in motion |
| Isaac twin | pose tracking verified against **generated fixtures only** (0 mm / 0.0°); no live-robot run exists, and `isaac_twin_setup.py` is KNOWN BROKEN |
| **Stopping distance** | **NOT MEASURED** — the gate on all speed work |
| Odometry accuracy | linear scale ~0.4%; angular unresolved |
| Gyro | **intermittently faulty**; check before every session |

---

## Documentation

| file | what is in it |
|---|---|
| [`safety-case.md`](docs/safety-case.md) | what is protected, what is not, and every measurement behind it |
| [`first-floor-procedure.md`](docs/first-floor-procedure.md) | the staged procedure for driving on a floor |
| [`simulation-guide.md`](docs/simulation-guide.md) | what simulation can and cannot tell you |
| [`rviz-guide.md`](docs/rviz-guide.md) | which display answers which question, and three failure signatures |
| [`porting-notes.md`](docs/porting-notes.md) | the Humble→Jazzy changelog, including five Nav2 breakages |
| [`sensor-fusion-research.md`](docs/sensor-fusion-research.md) | what each sensor can witness, and what an EKF actually is |
| [`odometry-calibration.md`](docs/odometry-calibration.md) | the UMBmark field protocol |
| [`handoff-audit.md`](docs/handoff-audit.md) | written for a reviewer hunting errors, including my retracted claims |
| [`research-log.md`](docs/research-log.md) | external sources consulted and what each changed |
| [`vendor-readme.md`](docs/vendor-readme.md) | Yahboom's original README, verbatim |

`CLAUDE.md` holds the hard constraints — read it before changing anything.

---

## Roadmap (owner: Alex)

The behaviour layer is being developed by hand from here — these are deliberately **not**
built yet:

- **Patrol development** — current state: shared hardware guard (the old private check
  could not see the Isaac backend), stuck detection on ground truth, scan-aware recovery,
  1.0 m default legs. Stuck detection and recovery were verified live against Isaac; the
  1.0 m leg is **unverified**.
- **Calibration test** — exercising `measure_braking.py --calibrate` end to end.
- **Un-stucker** — detect wheels turning while the body is not, then get out. Two
  measured facts to build on: the governor passes reverse at −0.10 m/s even when
  forward is blocked, and a wedged robot escaped 688 mm in 8 s of commanded reverse.
- **Obstacle avoider** — beyond the governor's stop/slow: actually going around.
- **SLAM quality on Isaac sessions** — field report: the RViz view of SLAM against the
  Isaac backend is "the worst semi-functional thing I have seen on RViz". Untriaged:
  could be map quality (the calibrated 12 Hz scan pacing, odometry drift under the new
  mass), display config, or slam_toolbox tuning. Deferred by Alex's call.

`./tools/simctl teleop` is the supported way to drive the simulator by hand meanwhile.

Two five-minute hardware measurements would retire two assumptions the simulator
currently makes: **weigh the car** (sim assumes 1.0 kg total; the URDF says 0.355) and
**measure the elevated top speed** (sim assumes the vendor keyboard's 1.0 m/s).

---

## Coverage

<!-- These numbers come from `./tools/test_readme.py`. If you edit a command block above,
     re-run it and update them; the suite itself will catch an untagged or broken command
     either way. -->

```text
24 commands: 12 executed by this suite, 5 hardware-only, 7 skipped
every command in the README ran and succeeded.
```

The **12 executed** include the whole simulator lifecycle — `simctl start`, a patrol
driving the robot, `sensor_health.py`, `estop`, both SLAM launches, and `simctl stop` —
plus the unit-test suites (170 tests).

The **5 hardware-only** are the micro-ROS agent, the rotate-window sensor check, the two
real-robot launches, and the serial board reset. Each is labelled where it appears, and
the suite fails if one of them is *not* labelled.

The **7 skipped** are the three map-save-and-navigate commands (they need a map that does
not exist yet and a launch that never returns), the two `--backend isaac` forms (~90 s of
GPU startup each, verified by hand instead — see the Isaac note above), `simctl teleop`
(interactive — the suite has no terminal to press its keys; verified through a pty
instead), and this suite itself, which would recurse.

What this proves is that the commands run — not that their output is right. The
behavioural claims are the 170 unit tests and the measurements written up in
[`docs/`](docs/). A green suite means the README is not lying about what executes.
