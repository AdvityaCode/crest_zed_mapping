# crest_zed_mapping Package Development Plan

## Context

The `crest_zed_mapping` package needs to be built from scratch to provide a Dockerised SLAM and localisation solution for NVIDIA Jetson Orin using a ZED2i camera. It currently only has a README and .gitignore. Previous attempts in `zed_ros2_wrapper` hit major dependency issues (unreachable pip index, CUDA version mismatches, rcutils not found, OpenCV conflicts). This package will replace `zed_ros2_wrapper` as the canonical perception deployment.

**Two independent SLAM containers will be developed for comparison:**


1. **crest_zed_mapping** — ZED2i stereo camera + RTAB-Map (this package)
2. **crest_lidar_mapping** — Livox Mid-360 LiDAR + GLIM (separate package/repo, outlined below)

Both run as separate Docker containers on the Jetson, communicating over `--network=host` ROS2 DDS. This enables head-to-head benchmarking of CPU/GPU/memory usage, accuracy, and environmental robustness.

**crest_zed_mapping delivery stages:**


1. ZED camera streaming (3 launch modes: `perception` RGB-only, `perception+` RGBD, `slam` RTAB-Map)
2. RTAB-Map SLAM with CUDA acceleration
3. Localisation-only mode with map server


---

## Stage 1 Delivery: ZED Camera in Docker

### Package Structure

```
crest_zed_mapping/
├── docker/
│   ├── Dockerfile
│   ├── ros_entrypoint.sh
│   └── .dockerignore
├── scripts/
│   ├── build.sh          # Build docker image (env var driven, non-interactive)
│   ├── rebuild.sh         # Clean rebuild (--no-cache)
│   └── launch.sh          # Create/attach/start container with mode selection
├── config/
│   ├── zed2i.yaml         # Camera-specific params (resolution, fps, depth range)
│   ├── perception.yaml    # RGB-only mode — depth_mode: NONE, lightweight
│   ├── perception_plus.yaml # RGBD mode — depth_mode: NEURAL_PLUS, publishes depth + point cloud
│   └── common.yaml        # Shared params (pos_tracking, sensors, region_of_interest, etc.)
├── launch/
│   ├── zed_perception.launch.py      # ZED RGB-only (perception mode)
│   ├── zed_perception_plus.launch.py # ZED RGBD (perception+ mode)
│   └── zed_slam.launch.py           # ZED + RTAB-Map (stage 2)
├── package.xml
├── CMakeLists.txt
└── README.md
```

### Files to Create (14 files)


 1. **docker/Dockerfile** — Multi-stage Dockerfile solving all dependency issues
 2. **docker/ros_entrypoint.sh** — Sources ROS + workspace, sets NVIDIA lib paths
 3. **docker/.dockerignore** — Exclude .git, build/, etc
 4. **scripts/build.sh** — Non-interactive build with env var defaults
 5. **scripts/rebuild.sh** — Delegates to build.sh with --no-cache
 6. **scripts/launch.sh** — Container lifecycle with `LAUNCH_MODE` env var (perception/perception_plus/slam)
 7. **config/zed2i.yaml** — ZED2i camera params (HD720@30fps, depth 0.3-10m)
 8. **config/common.yaml** — Shared params (pos_tracking, sensors, ROI, video settings)
 9. **config/perception.yaml** — RGB-only: `depth_mode: NONE`, images enabled, no depth/pointcloud publishing
10. **config/perception_plus.yaml** — RGBD: `depth_mode: NEURAL_PLUS`, depth + pointcloud enabled, `depth_stabilization: 0`
11. **launch/zed_perception.launch.py** — ZED composable node, RGB-only config
12. **launch/zed_perception_plus.launch.py** — ZED composable node, RGBD config
13. **package.xml** — Minimal ament_cmake package
14. **CMakeLists.txt** — Install config/ and launch/ dirs only

Plus update **README.md** with usage instructions.

### Launch Modes

The `scripts/launch.sh` accepts a `LAUNCH_MODE` env var:

| Mode | Config Loaded | What Runs | Use Case |
|----|----|----|----|
| `perception` | `common.yaml` + `zed2i.yaml` + `perception.yaml` | ZED RGB streams only, no depth | Lightweight — when using external odometry (e.g. GLIM LiDAR container) |
| `perception+` | `common.yaml` + `zed2i.yaml` + `perception_plus.yaml` | ZED RGBD streams with depth + pointcloud | Full stereo perception without SLAM |
| `slam` | `common.yaml` + `zed2i.yaml` + `perception_plus.yaml` + `slam.yaml` | ZED RGBD + RTAB-Map | Full visual SLAM (Stage 2) |

### Dockerfile Strategy (Solving Dependency Nightmares)

Base image: `dustynv/ros:humble-ros-base-l4t-r36.4.0` (not desktop — avoids OpenCV conflicts, smaller image, no RViz needed on Jetson)

**3-stage build (Stage 1), expanding to 4 stages in Stage 2:**

| Stage | Purpose | Key Fixes |
|----|----|----|
| `base` | System deps + ZED SDK 5.2 | FIX pip protobuf: `--index-url https://pypi.org/simple`. FIX CUDA: use `skip_cuda` flag (base image already has CUDA 12.6). FIX GPG: download fresh ROS key. |
| `ros-deps` | ZED ROS2 wrapper + cv_bridge | FIX OpenCV: build cv_bridge from source via `vision_opencv` (links against NVIDIA's system OpenCV). FIX rcutils: set `LD_LIBRARY_PATH` to include `/opt/ros/humble/install/lib`. Use `--packages-up-to` to avoid building unnecessary packages. |
| `rtabmap` *(Stage 2)* | RTAB-Map with CUDA acceleration | Build with `-DWITH_CUDA=ON`. Install `libg2o-dev`, `libgtsam-dev`, `liboctomap-dev`. FIX rcutils for rtabmap_msgs: extend `CMAKE_LIBRARY_PATH`. |
| `workspace` | Install crest_zed_mapping configs/launch | `COPY . /root/ros2_ws/src/crest_zed_mapping/` then colcon build. |

**CMake flags for all builds:** `-DCMAKE_BUILD_TYPE=Release -DCMAKE_LIBRARY_PATH=/usr/local/cuda/lib64/stubs -DCMAKE_CXX_FLAGS="-Wl,--allow-shlib-undefined" --no-warn-unused-cli -Wno-dev`

### Scripts Design

**build.sh** — Env-var driven (not interactive `read -p`):

* `IMAGE_NAME` (default: `crest_zed_mapping`), `L4T_VERSION` (default: `r36.4.0`), `ZED_SDK_MAJOR/MINOR/PATCH` (default: `5.2.0`)
* Auto-parses L4T major/minor from version string
* Passes `"$@"` through to `docker build` for extra flags

**launch.sh** — Based on existing `docker_launch.sh` pattern:

* `LAUNCH_MODE` env var selects which launch file to run (perception/perception+/slam)
* Persistent ZED data at `$HOME/.crest_zed_mapping/{resources,settings}`
* Mounts: `/dev`, `/dev/shm`, X11, ZED resources/settings
* `--runtime=nvidia --privileged --network=host --ipc=host`
* Passes `ROS_DOMAIN_ID` env var for multi-robot comms

### Config Architecture

**common.yaml** — Shared across all modes. Carries the bulk of the existing `custom_stereo.yaml`:

* `pos_tracking` settings (enabled, IMU fusion, frame IDs)
* `sensors` settings (IMU publish rate, sync)
* `region_of_interest` settings
* `video` settings (saturation, sharpness, auto exposure)
* `advanced` and `debug` settings
* All features disabled by default: `mapping_enabled: false`, `od_enabled: false`, `bt_enabled: false`, `gnss_fusion_enabled: false`

**perception.yaml** — Overrides for RGB-only mode:

* `depth.depth_mode: 'NONE'` — disables stereo depth entirely (saves GPU)
* `general.camera_disable_image: false`
* `video.pub_left: true`, all depth/pointcloud publishing disabled

**perception_plus.yaml** — Overrides for RGBD mode:

* `depth.depth_mode: 'NEURAL_PLUS'` with `depth_confidence: 95`
* `depth.depth_stabilization: 0` (disabled for RTAB-Map compatibility)
* `general.pub_downscale_factor: 2.0` (bandwidth optimisation)
* Depth + pointcloud publishing enabled

### Launch Files

Simplified composable node pattern:

* `ComposableNodeContainer` with `zed_components::ZedCamera`
* Launch args: `camera_name` (default: `zed`), `camera_model` (default: `zed2i`)
* Each launch file loads `common.yaml` + `zed2i.yaml` + its mode-specific yaml
* No GNSS, SVO, URDF, or TF broadcaster


---

## Map Serving Architecture

Both SLAM containers (crest_zed_mapping and crest_lidar_mapping) follow the same map serving contract. Maps are stored internally in each backend's native format (RTAB-Map `.db`, GLIM native) for full-fidelity loop closure and localisation. Externally, both publish standardised ROS2 topics that downstream consumers (nav2, visualisation) subscribe to regardless of which SLAM backend produced them.

### Standardised ROS2 Map Topics

| Topic | Type | Description |
|----|----|----|
| `/map` | `nav2_msgs/OccupancyGrid` | Z-filtered 2D occupancy grid for nav2 |
| `/cloud_map` | `sensor_msgs/PointCloud2` | 3D point cloud map for visualisation/monitoring |
| `/odom` | `nav_msgs/Odometry` | Localisation output |
| TF: `map` -> `odom` | `tf2_msgs/TFMessage` | Map-to-odom transform |

### 2D Nav Map: Z-Height Filtering

The 2D occupancy grid published on `/map` is generated by slicing the 3D map at a configurable height band. This ensures overhead structures (ceiling beams, signage, overhead pipes) that the robot will never contact are excluded from the nav2 costmap.

**Configuration** (in `slam.yaml` / `localisation.yaml`):

```yaml
map_2d:
  z_min: 0.05    # Ignore ground noise below this height (metres, relative to ground plane)
  z_max: 0.80    # Ignore obstacles above this height (metres)
  resolution: 0.05  # Grid cell size (metres)
```

* `z_min` filters out ground-level noise (floor reflections, small debris)
* `z_max` sets the ceiling — only obstacles between `z_min` and `z_max` appear in the 2D grid
* These values are robot-specific and should be tuned to the platform height

**Implementation approach per backend:**

* **RTAB-Map**: Uses `rtabmap_util/point_cloud_to_grid_map` or RTAB-Map's built-in `Grid/MaxGroundHeight` and `Grid/MaxObstacleHeight` parameters to filter the 3D cloud before projecting to 2D. Key params: `Grid/MinGroundHeight`, `Grid/MaxGroundHeight`, `Grid/MaxObstacleHeight`, `Grid/CellSize`.
* **GLIM**: Post-process the published point cloud map with a `pcl_ros` passthrough filter on Z, then project to OccupancyGrid via a custom node or `pointcloud_to_laserscan` + `slam_toolbox` static map. Alternatively use `octomap_server` with Z bounds.

### Operating Modes (Updated)

| `LAUNCH_MODE` | What Runs | Map Behaviour |
|----|----|----|
| `perception` | ZED RGB only | No map serving |
| `perception+` | ZED RGBD | No map serving |
| `slam` | ZED RGBD + RTAB-Map | Builds map (new or extends existing). Publishes `/map` (Z-filtered 2D) + `/cloud_map` (3D PCL). Saves to native `.db` on shutdown. |
| `slam_from_map` | ZED RGBD + RTAB-Map | Loads existing `.db`, continues SLAM (adds new data, performs loop closure against existing map). Publishes `/map` + `/cloud_map`. |
| `localise` | ZED RGBD + RTAB-Map (read-only) | Loads existing `.db` in read-only mode (`Mem/IncrementalMemory: false`). Publishes `/map` + `/cloud_map` + localisation pose. No new map data saved. |

### Map Storage

Maps are stored in a persistent volume mounted at `/maps` inside the container:

* `launch.sh` mounts `$HOME/.crest_zed_mapping/maps:/maps`
* SLAM mode saves to `/maps/rtabmap.db` (configurable via `database_path` param)
* `slam_from_map` and `localise` modes load from the same path
* For GLIM: equivalent mount at `$HOME/.crest_lidar_mapping/maps:/maps`


---

## Stage 2: RTAB-Map SLAM with CUDA (outline)

* Add `rtabmap` Dockerfile stage between `ros-deps` and `workspace`
* Clone rtabmap + rtabmap_ros from source (pinned tags)
* **Build RTAB-Map with CUDA**: `-DWITH_CUDA=ON -DCUDA_TOOLKIT_ROOT_DIR=/usr/local/cuda` for GPU-accelerated feature extraction and registration
* Install `libg2o-dev`, `libgtsam-dev` for graph optimisation solvers
* Install `liboctomap-dev` for 3D occupancy mapping and Z-filtered 2D grid generation
* **FIX rcutils for rtabmap_msgs**: `-DCMAKE_LIBRARY_PATH=/usr/local/cuda/lib64/stubs;/opt/ros/humble/install/lib`
* Add `config/slam.yaml`:
  * RTAB-Map core params (incremental memory, visual inliers, CUDA feature type)
  * Z-height filter params (`Grid/MinGroundHeight`, `Grid/MaxGroundHeight`, `Grid/MaxObstacleHeight`)
  * 2D grid resolution and publishing rate
  * `database_path: /maps/rtabmap.db`
* Add `config/localisation.yaml`:
  * `Mem/IncrementalMemory: false`, `Mem/InitWMWithAllNodes: true`
  * Same Z-height filter and grid params as SLAM mode
  * `database_path: /maps/rtabmap.db`
* Add `launch/zed_slam.launch.py` (includes ZED perception+ launch + rtabmap nodes with topic remappings for rgb, depth, camera_info, imu, odom)
* Add `launch/zed_localise.launch.py` (RTAB-Map in read-only mode, loads existing map)
* Update `package.xml` with `rtabmap_ros` exec_depend
* Add map volume mount to `launch.sh` (`-v $HOME/.crest_zed_mapping/maps:/maps`)
* Add `LAUNCH_MODE=slam_from_map` and `LAUNCH_MODE=localise` support in launch script


---

## crest_lidar_mapping: GLIM + Livox Mid-360 (separate package, outline)

A separate repo/submodule (`crest_lidar_mapping`) providing LiDAR SLAM via GLIM in its own Docker container. Follows the same map serving contract as crest_zed_mapping.

### Why GLIM

* Factor graph optimisation with direct multi-scan registration
* Native CUDA GPU acceleration (tested on Jetson Orin with JetPack 6.1)
* Explicit Livox Mid-360 support (non-repetitive scan pattern)
* Pre-built Docker images available (`koide3/glim_ros2`) as a starting point
* Tested with CUDA 12.2/12.6/13.1 on Ubuntu 22.04/24.04

### Package Structure (outline)

```
crest_lidar_mapping/
├── docker/
│   ├── Dockerfile          # Based on koide3/glim_ros2 or build from source
│   ├── ros_entrypoint.sh
│   └── .dockerignore
├── scripts/
│   ├── build.sh
│   ├── rebuild.sh
│   └── launch.sh           # Same LAUNCH_MODE pattern: slam/slam_from_map/localise
├── config/
│   ├── livox_mid360.yaml   # Livox driver config
│   ├── glim_slam.yaml      # GLIM SLAM params
│   ├── glim_localise.yaml  # GLIM localisation params
│   └── map_2d.yaml         # Z-height filter params for 2D grid generation
├── launch/
│   ├── lidar_slam.launch.py
│   └── lidar_localise.launch.py
├── package.xml
└── CMakeLists.txt
```

### Dependencies

* GLIM core + glim_ros2 (from `koide3/glim` and `koide3/glim_ros2`)
* GTSAM + gtsam_points (required by GLIM)
* Livox ROS2 driver (`livox_ros_driver2`)
* CUDA toolkit (for GPU-accelerated registration)
* `octomap_server` or custom node for Z-filtered 2D grid generation from GLIM's point cloud

### Map Serving

Same contract as crest_zed_mapping:

* Publishes `/map` (Z-filtered 2D OccupancyGrid) + `/cloud_map` (3D PointCloud2)
* Uses same `z_min`/`z_max` filtering approach
* Maps stored at `$HOME/.crest_lidar_mapping/maps/`
* Same `LAUNCH_MODE` options: `slam`, `slam_from_map`, `localise`

### Benchmarking Plan

With both containers built, compare on the same Jetson Orin hardware:

* **Resource usage**: CPU %, GPU %, memory, network bandwidth (via `tegrastats` + `ros2 topic bw`)
* **Accuracy**: Loop closure quality, drift over distance, map consistency
* **Edge cases**: Feature-poor environments (corridors, open spaces), dynamic objects, lighting changes
* **Environmental conditions**: Indoor vs outdoor, dust/rain (LiDAR advantage), textureless surfaces
* **Map quality**: Compare 2D nav grids and 3D point clouds from both backends on the same environment


---

## Verification (Stage 1)


1. Build image on Jetson: `./scripts/build.sh`
2. Launch container: `LAUNCH_MODE=perception_plus ./scripts/launch.sh`
3. Inside container: auto-launches `ros2 launch crest_zed_mapping zed_perception_plus.launch.py`
4. Verify topics: `ros2 topic list` should show `/zed/zed_node/rgb/image_rect_color`, `/zed/zed_node/depth/depth_registered`, `/zed/zed_node/imu/data`
5. From desktop (same network): `ros2 topic hz /zed/zed_node/rgb/image_rect_color` should show \~15Hz
6. Test perception mode: `LAUNCH_MODE=perception ./scripts/launch.sh` — verify no depth topics published


