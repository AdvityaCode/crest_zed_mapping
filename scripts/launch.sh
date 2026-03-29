#!/usr/bin/env bash
set -euo pipefail

# crest_zed_mapping container launcher
# Creates, attaches to, or starts a container with mode selection
#
# Environment variables:
#   LAUNCH_MODE     - perception | perception_plus | slam (default: perception_plus)
#   CONTAINER_NAME  - Docker container name (default: crest_zed_mapping)
#   IMAGE_NAME      - Docker image name (default: crest_zed_mapping:latest)
#   ROS_DOMAIN_ID   - ROS2 domain ID (default: 0)

LAUNCH_MODE="${LAUNCH_MODE:-perception_plus}"
CONTAINER_NAME="${CONTAINER_NAME:-crest_zed_mapping}"
IMAGE_NAME="${IMAGE_NAME:-crest_zed_mapping:latest}"
ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-0}"

# Persistent ZED data directories
ZED_DATA_DIR="${HOME}/.crest_zed_mapping"
mkdir -p "${ZED_DATA_DIR}/resources"
mkdir -p "${ZED_DATA_DIR}/settings"
mkdir -p "${ZED_DATA_DIR}/maps"

# Map launch mode to launch file
case "${LAUNCH_MODE}" in
    perception)
        LAUNCH_CMD="ros2 launch crest_zed_mapping zed_perception.launch.py"
        ;;
    perception_plus|perception+)
        LAUNCH_CMD="ros2 launch crest_zed_mapping zed_perception_plus.launch.py"
        ;;
    slam)
        LAUNCH_CMD="ros2 launch crest_zed_mapping zed_slam.launch.py"
        ;;
    slam_from_map)
        # Same launch file as slam — RTAB-Map continues from existing /maps/rtabmap.db
        LAUNCH_CMD="ros2 launch crest_zed_mapping zed_slam.launch.py"
        ;;
    localise)
        LAUNCH_CMD="ros2 launch crest_zed_mapping zed_localise.launch.py"
        ;;
    *)
        echo "Error: Unknown LAUNCH_MODE '${LAUNCH_MODE}'"
        echo "Valid modes: perception, perception_plus, slam, slam_from_map, localise"
        exit 1
        ;;
esac

echo "============================================"
echo "  crest_zed_mapping Launcher"
echo "============================================"
echo "Container:   ${CONTAINER_NAME}"
echo "Image:       ${IMAGE_NAME}"
echo "Launch mode: ${LAUNCH_MODE}"
echo "ROS Domain:  ${ROS_DOMAIN_ID}"
echo "Launch cmd:  ${LAUNCH_CMD}"
echo "============================================"

# Check if the container is already running
if docker ps --format '{{.Names}}' | grep -q "^${CONTAINER_NAME}$"; then
    echo "Attaching to running container: ${CONTAINER_NAME}"
    docker exec -it "${CONTAINER_NAME}" /bin/bash

# Check if it exists but is stopped
elif docker ps -a --format '{{.Names}}' | grep -q "^${CONTAINER_NAME}$"; then
    echo "Starting stopped container: ${CONTAINER_NAME}"
    docker start "${CONTAINER_NAME}"
    docker exec -it "${CONTAINER_NAME}" /bin/bash

# Create new container
else
    echo "Creating new container: ${CONTAINER_NAME}"
    docker run --runtime=nvidia -it --privileged \
        --network=host --ipc=host \
        --name "${CONTAINER_NAME}" \
        -e NVIDIA_DRIVER_CAPABILITIES=all \
        -e DISPLAY="${DISPLAY:-}" \
        -e ROS_DOMAIN_ID="${ROS_DOMAIN_ID}" \
        -v /tmp/.X11-unix/:/tmp/.X11-unix \
        -v /dev:/dev \
        -v /dev/shm:/dev/shm \
        -v "${ZED_DATA_DIR}/resources:/usr/local/zed/resources" \
        -v "${ZED_DATA_DIR}/settings:/usr/local/zed/settings" \
        -v "${ZED_DATA_DIR}/maps:/maps" \
        "${IMAGE_NAME}" \
        ${LAUNCH_CMD}
fi
