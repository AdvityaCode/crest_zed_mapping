# crest_zed_mapping Dockerfile
# Multi-stage build for ZED2i camera + RTAB-Map SLAM on NVIDIA Jetson Orin
#
# Stage 1 delivery: base + ros-deps + workspace (ZED camera streaming)
# Stage 2 delivery: adds rtabmap stage (RTAB-Map SLAM with CUDA)

# ── Build arguments ──────────────────────────────────────────────────
ARG L4T_VERSION=r36.4.0
ARG IMAGE_NAME=dustynv/ros:humble-desktop-l4t-r36.4.0

# =====================================================================
# Stage: base — System deps + ZED SDK
# =====================================================================
FROM ${IMAGE_NAME} AS base

ARG ZED_SDK_MAJOR=5
ARG ZED_SDK_MINOR=2
ARG ZED_SDK_PATCH=0
ARG L4T_MAJOR=36
ARG L4T_MINOR=4

ARG ROS2_DIST=humble
ENV ROS_DISTRO=${ROS2_DIST}
ENV DEBIAN_FRONTEND=noninteractive
ENV TZ=UTC

# FIX GPG: download fresh ROS key
RUN curl -fsSL https://raw.githubusercontent.com/ros/rosdistro/master/ros.key \
        -o /usr/share/keyrings/ros-archive-keyring.gpg

# System dependencies
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        apt-utils lsb-release wget less udev sudo file \
        build-essential cmake git jq zstd usbutils curl gnupg2 \
        python3 python3-dev python3-pip python3-wheel python3-setuptools \
        libusb-1.0-0-dev libgeographic-dev libdraco-dev zlib1g-dev && \
    rm -rf /var/lib/apt/lists/*

# FIX pip: use explicit PyPI index to avoid unreachable dustynv index
RUN pip install protobuf --index-url https://pypi.org/simple

# ZED SDK installation
# FIX CUDA: use skip_cuda flag — base image already has CUDA 12.6
ENV ZED_SDK_URL="https://download.stereolabs.com/zedsdk/${ZED_SDK_MAJOR}.${ZED_SDK_MINOR}.${ZED_SDK_PATCH}/l4t${L4T_MAJOR}.${L4T_MINOR}/jetsons"

RUN echo "# R${L4T_MAJOR} (release), REVISION: ${L4T_MINOR}" > /etc/nv_tegra_release && \
    wget -q --no-check-certificate -O ZED_SDK_Linux_JP.run ${ZED_SDK_URL} && \
    chmod +x ZED_SDK_Linux_JP.run && \
    ./ZED_SDK_Linux_JP.run silent skip_cuda skip_tools && \
    rm -rf /usr/local/zed/resources/* ZED_SDK_Linux_JP.run && \
    rm -rf /var/lib/apt/lists/*

# =====================================================================
# Stage: ros-deps — ZED ROS2 wrapper + cv_bridge from source
# =====================================================================
FROM base AS ros-deps

ARG ROS2_DIST=humble
ENV ROS_DISTRO=${ROS2_DIST}

# FIX rcutils: ensure LD_LIBRARY_PATH includes ROS install lib
ENV LD_LIBRARY_PATH="/opt/ros/${ROS2_DIST}/install/lib:${LD_LIBRARY_PATH}"

# Install cython (needed by some ROS deps)
RUN python3 -m pip install --upgrade cython --index-url https://pypi.org/simple

# Clone ZED ROS2 wrapper and required deps
# nmea_msgs cloned from source: apt-installed ROS packages are not visible to the
# colcon-built ROS overlay in dustynv images (different CMAKE_PREFIX_PATH).
# geometry2, message_filters, perception_pcl cloned from source: the dustynv image
# ships their libraries/headers but ament cmake configs are missing or broken.
# tf2_ros + message_filters: cmake silently skips include dirs → compile fails on
#   unconditional #includes (tf2_ros/buffer.hpp, message_filters/subscriber.hpp).
# pcl_ros: cmake config completely absent → hard cmake configure error in rtabmap_util.
WORKDIR /root/ros2_ws/src
RUN git clone --branch master https://github.com/stereolabs/zed-ros2-wrapper.git && \
    git clone --branch humble https://github.com/stereolabs/zed-ros2-interfaces.git && \
    git clone --branch humble https://github.com/ros-perception/vision_opencv.git && \
    git clone --branch ros2   https://github.com/ros-drivers/nmea_msgs.git && \
    git clone --branch ros2   https://github.com/ros-geographic-info/geographic_info.git && \
    git clone --branch humble-devel https://github.com/cra-ros-pkg/robot_localization.git && \
    git clone --branch foxy-devel   https://github.com/pal-robotics/backward_ros.git && \
    git clone --branch ros2         https://github.com/ros/angles.git && \
    git clone --branch ros2-humble  https://github.com/ros/diagnostics.git && \
    git clone --branch humble        https://github.com/ros2/geometry2.git && \
    git clone --branch humble        https://github.com/ros2/message_filters.git && \
    git clone --branch humble         https://github.com/ros-perception/perception_pcl.git

# Build ZED ROS2 packages
# FIX OpenCV: building cv_bridge from source links against NVIDIA's system OpenCV
WORKDIR /root/ros2_ws
RUN /bin/bash -c "source /opt/ros/${ROS_DISTRO}/install/setup.bash && \
    colcon build --parallel-workers $(nproc) \
    --packages-up-to angles diagnostic_updater nmea_msgs geographic_msgs geodesy robot_localization backward_ros zed_components zed_wrapper cv_bridge tf2_ros message_filters pcl_ros \
    --event-handlers console_direct+ \
    --cmake-args \
        '-DCMAKE_BUILD_TYPE=Release' \
        '-DCMAKE_LIBRARY_PATH=/usr/local/cuda/lib64/stubs' \
        '-DCMAKE_CXX_FLAGS=-Wl,--allow-shlib-undefined' \
        '--no-warn-unused-cli' \
        '-Wno-dev'"

# =====================================================================
# Stage: rtabmap — RTAB-Map core + ROS2 packages with CUDA acceleration
# =====================================================================
FROM ros-deps AS rtabmap

ARG ROS2_DIST=humble
ENV ROS_DISTRO=${ROS2_DIST}

# FIX rcutils: LD_LIBRARY_PATH for runtime linking
ENV LD_LIBRARY_PATH="/opt/ros/${ROS2_DIST}/install/lib:${LD_LIBRARY_PATH}"

# Install RTAB-Map build dependencies
# Note: libg2o-dev and libgtsam-dev have no arm64 packages on Ubuntu 22.04 jammy.
#       RTAB-Map ships a bundled g2o — cmake uses it automatically when the system
#       package is absent. GTSAM is skipped entirely (g2o is the primary optimizer).
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        liboctomap-dev \
        libsqlite3-dev \
        libpcl-dev \
        libnlopt-dev && \
    rm -rf /var/lib/apt/lists/*

# Clone rtabmap core (master) and rtabmap_ros (ros2 branch)
WORKDIR /root/ros2_ws/src
RUN git clone --branch master --depth 1 https://github.com/introlab/rtabmap.git rtabmap && \
    git clone --branch ros2 --depth 1 https://github.com/introlab/rtabmap_ros.git rtabmap_ros

# FIX rtabmap_msgs: patch CMakeLists.txt which uses raw find_library(rcutils_LIB rcutils REQUIRED).
# find_library() bypasses ament cmake's package config infrastructure entirely — it only searches
# OS system paths (/usr/lib, /usr/local/lib) and never finds rcutils in a colcon workspace.
# find_package(rcutils REQUIRED) uses cmake config files via CMAKE_PREFIX_PATH (set by setup.bash).
# sed -z: null-delimited mode treats the file as one string, matching across line boundaries
# so this handles both single-line and multi-line cmake call forms. [^)]+ matches any
# chars (including newlines) up to the closing paren.
# Fails loudly (exit 1) if the pattern is not found, so we catch regressions immediately.
RUN echo "=== rtabmap_msgs CMakeLists.txt BEFORE patch ===" && \
    head -30 /root/ros2_ws/src/rtabmap_ros/rtabmap_msgs/CMakeLists.txt && \
    sed -z -E \
        's/find_library\([^)]*rcutils_LIB[^)]*\)/find_package(rcutils REQUIRED)\nset(rcutils_LIB rcutils::rcutils)/' \
        -i /root/ros2_ws/src/rtabmap_ros/rtabmap_msgs/CMakeLists.txt && \
    grep -q 'find_package(rcutils' /root/ros2_ws/src/rtabmap_ros/rtabmap_msgs/CMakeLists.txt || \
    { echo "ERROR: patch failed — find_package(rcutils) not found after sed" >&2; exit 1; } && \
    echo "=== rtabmap_msgs CMakeLists.txt AFTER patch ===" && \
    head -30 /root/ros2_ws/src/rtabmap_ros/rtabmap_msgs/CMakeLists.txt

# FIX find_library with PATHS "/opt/ros/$ENV{ROS_DISTRO}/lib" NO_DEFAULT_PATH:
# Multiple rtabmap_ros packages (rtabmap_msgs, rtabmap_conversions, etc.) use this
# aarch64 workaround (issues #1285 #1288). They look in /opt/ros/humble/lib but
# dustynv uses a merged colcon install — all libs are in /opt/ros/humble/install/lib.
# Symlinking lib→install/lib makes every such find_library call resolve at once,
# without having to patch each CMakeLists.txt individually.
RUN if [ ! -e /opt/ros/humble/lib ]; then \
        ln -sf /opt/ros/humble/install/lib /opt/ros/humble/lib && \
        echo "Created: /opt/ros/humble/lib -> /opt/ros/humble/install/lib"; \
    else \
        echo "NOTE: /opt/ros/humble/lib already exists, not symlinking"; \
    fi

# Build rtabmap core + rtabmap_slam (and their deps) via colcon.
# --packages-up-to rtabmap_slam: builds only what SLAM needs
#   (rtabmap core, rtabmap_msgs, rtabmap_sync, rtabmap_util, rtabmap_conversions,
#   rtabmap_slam). Excludes rviz plugins, costmap plugins, etc. which may fail.
# -DWITH_ZED=OFF:              get ZED data via ROS topics, not direct SDK link.
#                               Without this, rtabmap links libsl_zed.so which
#                               pulls in Jetson-only hardware libs unavailable
#                               in the Docker build environment.
# -DBUILD_APP/TOOLS/EXAMPLES=OFF: skip standalone binaries for the same reason.
# -DCMAKE_LIBRARY_PATH=...:    expose CUDA stubs so cuda-dependent link tests pass.
# -DCMAKE_CXX_FLAGS=...:       allow rtabmap_ros pkgs to link even if ZED/CUDA
#                               symbols are unresolved at build time (runtime only).
WORKDIR /root/ros2_ws
RUN /bin/bash -c "source /opt/ros/${ROS_DISTRO}/install/setup.bash && \
    source /root/ros2_ws/install/local_setup.bash && \
    colcon build --parallel-workers $(nproc) \
    --packages-up-to rtabmap_slam \
    --event-handlers console_direct+ \
    --cmake-args \
        '-DCMAKE_BUILD_TYPE=Release' \
        '-DWITH_CUDA=ON' \
        '-DCUDA_TOOLKIT_ROOT_DIR=/usr/local/cuda' \
        '-DWITH_ZED=OFF' \
        '-DWITH_GTSAM=OFF' \
        '-DWITH_OCTOMAP=ON' \
        '-DBUILD_APP=OFF' \
        '-DBUILD_TOOLS=OFF' \
        '-DBUILD_EXAMPLES=OFF' \
        '-DCMAKE_LIBRARY_PATH=/usr/local/cuda/lib64/stubs' \
        '-DCMAKE_CXX_FLAGS=-Wl,--allow-shlib-undefined' \
        '--no-warn-unused-cli' \
        '-Wno-dev'"

# Stage: workspace — Install crest_zed_mapping configs and launch files
# =====================================================================
FROM rtabmap AS workspace

# Copy the crest_zed_mapping package
COPY . /root/ros2_ws/src/crest_zed_mapping/

# Build the workspace package (config + launch install only)
WORKDIR /root/ros2_ws
RUN /bin/bash -c "source /opt/ros/${ROS_DISTRO}/install/setup.bash && \
    source /root/ros2_ws/install/local_setup.bash && \
    colcon build --packages-select crest_zed_mapping \
    --event-handlers console_direct+ \
    --cmake-args \
        '-DCMAKE_BUILD_TYPE=Release' \
        '--no-warn-unused-cli' \
        '-Wno-dev'"

# Setup entrypoint
COPY docker/ros_entrypoint.sh /sbin/ros_entrypoint.sh
RUN chmod 755 /sbin/ros_entrypoint.sh

ENTRYPOINT ["/sbin/ros_entrypoint.sh"]
CMD ["bash"]
