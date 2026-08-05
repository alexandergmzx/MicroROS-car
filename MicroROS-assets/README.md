# MicroROS-assets — vendor asset drop (not tracked)

Everything in this directory except this README is **git-ignored**. It is ~721 MB of
Yahboom vendor material, re-downloadable at any time, and not ours to redistribute.
This file exists so the layout is reproducible without the bytes.

## Source

Single Google Drive folder, linked from [`../All_Attachment_DownloadLinks.txt`](../All_Attachment_DownloadLinks.txt):

<https://drive.google.com/drive/folders/1_vEA88XU75dz30HYkkYJdMcxAivYi4nx?usp=drive_link>

The upstream repo ([YahboomTechnology/Mirco-Ros-Car_VM](https://github.com/YahboomTechnology/Mirco-Ros-Car_VM))
ships **documentation only** — 162 PDFs and no source. Every runnable artifact comes
from that Drive folder. There is no GitHub mirror; Yahboom's other repos follow the
same docs-only pattern.

## What to download, and where it lands

| Archive | Extracts to | Why you need it |
|---|---|---|
| `ROS_Source_Code.zip` (107 MB) | `ROS_Source_Code/` | **The workspace we're porting.** |
| `Factory-Firmware.zip` (2.7 MB) | `Factory-Firmware/` | `config_robot.py` + recovery firmware bins |
| `Samples.zip` (145 MB) | `Samples/` | ESP32 / micro-ROS example projects (courses 16–17) |
| `1.Hardware information-*.zip` (26 MB) | `1.Hardware information/` | Datasheets. Mostly Windows tooling — see below. |
| `microROS-VM.STEP` (162 MB) | (as-is) | SolidWorks CAD of the car. **Not a VM image**, despite the name. Optional. |

Once the extracted trees are verified, the `.zip` originals can be deleted.

## Layout after extraction

```
MicroROS-assets/
├── Factory-Firmware/
│   ├── config_robot.py                             board provisioning over serial
│   ├── microROS_Robot_V{1.1.3,2.0.0,2.1.0}.bin     V2.1.0 newest (May 2024)
│   └── ROS node topic information.pdf              the firmware's topic contract
├── ROS_Source_Code/
│   ├── start_agent_computer.sh                     vendor's agent cmd (humble — see CLAUDE.md)
│   ├── yahboomcar_ws/
│   │   ├── function_package_without_WiFi_module/   ← the one we use
│   │   └── function_package_with_WiFi_module/      superset, needs the camera module
│   ├── yahboomcar_ros2_ws/                         course-14 teaching packages only
│   ├── gmapping_ws/src/{openslam_gmapping,slam_gmapping}
│   └── imu_ws/src/imu_tools-humble                 superseded by ros-jazzy-imu-tools
├── Samples/
│   ├── esp32_samples/                              course 16
│   ├── microros_samples/                           course 17
│   └── extra_components.tar.gz                     micro_ros_espidf_component v3.0.1
│                                                   (June 2023, humble) — replace with
│                                                   the jazzy branch, see CLAUDE.md
└── 1.Hardware information/
    ├── IMU attitude sensor/ICM-42670-P.pdf         6-axis IMU, no magnetometer
    ├── 310 motor parameters.pdf                    image-only PDF; courses 08.5 / 08.6
    ├── CP2102-GMR_Specification.PDF
    ├── CP2102-Windows driver file.zip        ✗ irrelevant: cp210x is in-kernel on Linux
    ├── ESP32 firmware burning tool/*.zip     ✗ irrelevant: use esptool.py
    └── UartAssist.exe                        ✗ irrelevant: use idf.py monitor / picocom
```

## Treat as read-only

This is the pristine vendor drop. Port work belongs in the tracked tree, not here —
copy out of it, never edit in place, so there is always a clean reference to diff against.
