#!/usr/bin/env bash
set -euo pipefail

# crest_zed_mapping Docker image builder
# All configuration via environment variables (non-interactive)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTEXT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

# ── Configurable env vars ────────────────────────────────────────────
IMAGE_NAME="${IMAGE_NAME:-crest_zed_mapping}"
L4T_VERSION="${L4T_VERSION:-r36.4.0}"
ZED_SDK_MAJOR="${ZED_SDK_MAJOR:-5}"
ZED_SDK_MINOR="${ZED_SDK_MINOR:-2}"
ZED_SDK_PATCH="${ZED_SDK_PATCH:-0}"

# Parse L4T major/minor from version string (e.g. r36.4.0 -> 36, 4)
L4T_MAJOR="${L4T_VERSION#r}"        # strip leading 'r'
L4T_MAJOR="${L4T_MAJOR%%.*}"        # take before first dot
L4T_MINOR="${L4T_VERSION#*.}"       # strip up to first dot
L4T_MINOR="${L4T_MINOR%%.*}"        # take before next dot

BASE_IMAGE="dustynv/ros:humble-desktop-l4t-${L4T_VERSION}"

echo "============================================"
echo "  Building crest_zed_mapping Docker image"
echo "============================================"
echo "Image name:    ${IMAGE_NAME}"
echo "Base image:    ${BASE_IMAGE}"
echo "L4T version:   ${L4T_VERSION} (major=${L4T_MAJOR}, minor=${L4T_MINOR})"
echo "ZED SDK:       ${ZED_SDK_MAJOR}.${ZED_SDK_MINOR}.${ZED_SDK_PATCH}"
echo "Context dir:   ${CONTEXT_DIR}"
echo "============================================"

docker build \
    -t "${IMAGE_NAME}:latest" \
    -f "${CONTEXT_DIR}/docker/Dockerfile" \
    --build-arg "IMAGE_NAME=${BASE_IMAGE}" \
    --build-arg "L4T_VERSION=${L4T_VERSION}" \
    --build-arg "L4T_MAJOR=${L4T_MAJOR}" \
    --build-arg "L4T_MINOR=${L4T_MINOR}" \
    --build-arg "ZED_SDK_MAJOR=${ZED_SDK_MAJOR}" \
    --build-arg "ZED_SDK_MINOR=${ZED_SDK_MINOR}" \
    --build-arg "ZED_SDK_PATCH=${ZED_SDK_PATCH}" \
    "$@" \
    "${CONTEXT_DIR}"
