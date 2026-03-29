#!/bin/bash
set -e

# Source ROS2 environment
source "/opt/ros/$ROS_DISTRO/install/setup.bash"
source "/root/ros2_ws/install/local_setup.bash"

# Set NVIDIA library paths
export LD_LIBRARY_PATH="/usr/local/cuda/lib64:${LD_LIBRARY_PATH}"

# ROS domain ID (override via docker run -e ROS_DOMAIN_ID=X)
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-0}"

# Welcome information
echo "============================================"
echo "  crest_zed_mapping Docker Container"
echo "============================================"
echo "ROS distro:      $ROS_DISTRO"
echo "DDS middleware:   ${RMW_IMPLEMENTATION:-default}"
echo "ROS Domain ID:   $ROS_DOMAIN_ID"
echo "Local IPs:       $(hostname -I)"
echo "--------------------------------------------"
echo "Launch modes:"
echo "  LAUNCH_MODE=perception       ZED RGB-only"
echo "  LAUNCH_MODE=perception_plus  ZED RGBD"
echo "  LAUNCH_MODE=slam             ZED + RTAB-Map (Stage 2)"
echo "============================================"

exec "$@"
