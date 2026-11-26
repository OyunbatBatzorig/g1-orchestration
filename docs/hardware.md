# Hardware (fill in at the lab)

## Confirmed by user (2026-11-25)
- **G1 EDU, 29 DOF**, arms with wrist joints (**7 DOF per arm**).
- End effector: **Dex1 gripper** (2-finger), not a 5-finger hand.
- Sim: use the 29-DOF G1 MJCF with Dex1 (e.g. `g1_29dof` variant in `unitree_mujoco` /
  `unitree_ros` description; if no Dex1 model exists, attach a simple 2-finger parallel gripper).
- 7-DOF arms -> top-down grasps should be feasible on most squares; still verify in the week-2 sweep.

## Known from the book (research/books/unitree-g1-book.pdf, Springer 2026)
Base G1 per the book (our robot is **EDU** — values may differ, confirm at the lab):
- ~127 cm, ~35 kg, **23 DOF** (5 per arm, 6 per leg, 1 waist; hands not counted).
- Depth camera + 3D LiDAR (models not given).
- Unitree SDK2 runs on DDS; low-level command `MotorCmd_ {mode, q, dq, tau, kp, kd}`.
- MuJoCo model `Unitree_G1.xml` (PDF pp. 300–301, 337–360).
- **Setup guide:** section 9.2 (PDF pp. 338–360): install MuJoCo, connect SDK2 to the sim. Use this for week-1 task 3.

**Why arm DOF matters:** EDU may be 29 DOF (7-DOF arms with wrists). With 5-DOF arms the
gripper orientation is limited, so a top-down grasp may be impossible on some squares.
The week-2 workspace sweep must use the real arm DOF.


> Research brief week 01: camera model, mounting and resolution are REQUIRED here,
> because perception quality directly drives how well the LLM performs.

## Robot
| Item | Value | How to find out |
|---|---|---|
| G1 variant (EDU) | | label / lab admin |
| DOF (23 or 29) | **29** (confirmed) | user |
| Arm DOF per side (5 or 7) | **7** (confirmed) | user |
| Gripper | **Dex1** 2-finger (confirm version) | user |
| Firmware version | | Unitree app |
| SDK used (`unitree_sdk2` / `unitree_sdk2_python` version) | | `pip show` on lab PC |
| Robot IP / network interface | | lab admin |
| Onboard computer (Jetson Orin?) | | lab admin |

## Camera
| Item | Value |
|---|---|
| Head camera model (D435i? gives depth / point cloud) | Head = plain 2D USB webcam (no depth). Separate RealSense **D435i** (serial 243322072402) at the nominal URDF `d435_link` mount gives the head depth / point cloud (found unplugged, reconnected 2026-11-26) |
| Wrist camera(s): model, count, RGB only or depth? | 2x RealSense **D405** (left + right, depth-capable; teleop uses colour only) |
| Mounting (head / wrist / external tripod) | all on the robot, USB to PC2 (Jetson, 192.168.123.164). External table camera only if head calibration is unstable (decision 2026-11-26) |
| RGB resolution + FPS | |
| Depth resolution + FPS | |
| Driver / SDK (librealsense version) | |
| Intrinsics available? (yes/no, file path) | |

## Workspace
| Item | Value |
|---|---|
| Table height (cm) | **71.9** (user, 2026-11-26). Note: Isaac sim table top is 79.4 cm (TABLE_TOP_Z 0.794) - 7.5 cm higher, must be matched before reach results count |
| Board size / square size (mm) | |
| Distance robot base -> board center (cm) | |
| Piece model + print scale (link to STL) | |
| Lighting notes | |

## Questions to ask the lab
1. Which G1 variant / DOF and which Dex1 version do we have?
2. Which camera is installed and where? Can we add an external camera?
3. Is there a fixed table/stand so the robot can stay stationary?
4. How do I book a 2-3 h session in week 2 (Dec 1-7)? Who supervises?
5. Which SDK / firmware versions are on the robot? Any safety rules (e-stop, operator)?
