# First floor session — procedure

The car has never driven on the floor under this stack. This document is the procedure
for the first sessions, and it exists because the previous checklist was circular: it
said "measure braking distance before driving on the floor", and that measurement *is* a
floor test.

**Read [`safety-case.md`](safety-case.md) first.** The single most important fact:

> The firmware has no command watchdog. A commanded speed is retained indefinitely —
> measured, three ways. If the Wi-Fi drops, nothing on this PC can stop the car.

`cmd_vel_deadman` covers a publisher dying (measured: 742 ms). It does **not** cover link
loss, agent death, or this PC freezing. For those the only stop is the power switch,
which is why the first sessions run slowly enough to walk the car down.

---

## Before the car touches the floor

- [ ] **Clear area, ≥ 3 × 3 m**, hard flat floor. No cables, no rugs, no chair legs.
- [ ] **Soft perimeter** — cushions, folded cardboard, anything that absorbs a 0.05 m/s
      nudge. Not a wall you care about.
- [ ] **You are standing, not seated**, within one step of the car.
- [ ] **You know where the power switch is** and can reach it without moving furniture.
- [ ] **Battery above 11 V.** `ros2 topic echo /battery --once`, divide by 10. Below that
      the firmware flashes the LED at 100 ms and refuses to drive, which mid-run looks
      exactly like a fault.
- [ ] **Gyro settled** — car on the ground, powered, stationary 5 s before anything moves.
- [ ] **Lidar unobstructed.** The governor stops on *stale* data but trusts *wrong* data;
      a partly blocked scanner is its worst input.
- [ ] **Exactly one agent running.** `docker ps | grep micro-ros-agent`.
- [ ] **Nothing else is publishing `/cmd_vel`.** Check the governor's log for a BYPASSED
      error at startup. Nav2, calibration nodes, the laser behaviours and
      `twin_motion_sequence.py` must all be stopped.

## Bring-up

```bash
source /opt/ros/jazzy/setup.bash
source yahboomcar_ws/install/setup.bash
export ROS_DOMAIN_ID=20

ros2 launch yahboomcar_safety first_floor_launch.py
```

That profile is 0.05 m/s, no yaw, no reverse, deadman mandatory. Confirm in its output:

- `governor up: ... max 0.05 m/s`
- `deadman up: zeroing /cmd_vel after 0.5s of silence`

If you do not see both lines, stop.

## Session 1 — straight-line stopping distance

The only job. Everything else is a way to lose the car under the furniture.

```bash
./tools/measure_braking.py --speed 0.05
```

For each run: mark the start, command the run, command zero at the mark, **tape-measure
where it actually stopped**. Odometry over-reports ~8% against the gyro, so it does not
get to be the only witness.

Repeat until the spread is stable — 5 runs minimum. Then 0.10 m/s.

## Abort immediately if

- the car does not respond to a zero command within about a second
- the governor or deadman logs stop appearing (a dead node is invisible until you need it)
- `/scan` rate drops below ~6 Hz, or the LED goes to 1 s blink (reconnecting)
- the car moves in any direction you did not command
- anything enters the area

Abort means **power switch**, not Ctrl+C. Ctrl+C is a request; the switch is not.

## Raising the cap

Each step is earned by the previous one, and the gate is *prediction*, not survival:

| Step | Cap | Gate to pass before the next |
|---|---|---|
| 1 | 0.05 m/s | tape-measured stopping distance recorded, ≥ 5 runs |
| 2 | 0.10 m/s | `d = v·T_stop + v²/(2a) + C` fitted from steps 1–2 |
| 3 | 0.20 m/s | measured stop within margin of the fit's **prediction** |
| 4 | 0.30 m/s | prediction still holds at 0.20 |

"It stopped" is not the gate. A model that predicts correctly can be trusted at a speed
you have not yet tried; one that merely stopped cannot, and 0.30 m/s is exactly where
extrapolating a wrong model costs the most.

## What this procedure does not make safe

- **Rear and sides.** The sector faces forward. Steps 1–2 forbid reverse and yaw for that
  reason; steps 3–4 re-enable them bounded, still unsensed.
- **Moving obstacles.** The model assumes the obstacle stays put. A person walking toward
  the car adds their closing speed to the requirement.
- **Wrong lidar data.** Stale scans stop the car; confidently wrong ones do not.
- **Link loss.** Unmitigable. This is what the power switch is for.
