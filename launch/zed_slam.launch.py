import os

from ament_index_python.packages import get_package_share_directory

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction, LogInfo
from launch.substitutions import LaunchConfiguration, TextSubstitution
from launch_ros.actions import ComposableNodeContainer, Node
from launch_ros.descriptions import ComposableNode

os.environ["RCUTILS_COLORIZED_OUTPUT"] = "1"


def launch_setup(context, *args, **kwargs):
    pkg_dir = get_package_share_directory('crest_zed_mapping')

    camera_name = LaunchConfiguration('camera_name').perform(context)
    camera_model = LaunchConfiguration('camera_model').perform(context)
    database_path = LaunchConfiguration('database_path').perform(context)

    # ── ZED: perception_plus (RGBD + positional tracking) ────────────────
    config_common = os.path.join(pkg_dir, 'config', 'common.yaml')
    config_camera = os.path.join(pkg_dir, 'config', 'zed2i.yaml')
    config_mode   = os.path.join(pkg_dir, 'config', 'perception_plus.yaml')

    zed_component = ComposableNode(
        package='zed_components',
        plugin='stereolabs::ZedCamera',
        name='zed_node',
        namespace=camera_name,
        parameters=[
            config_common,
            config_camera,
            config_mode,
            {
                'general.camera_name': camera_name,
                'general.camera_model': camera_model,
                'pos_tracking.pos_tracking_enabled': True,
                'pos_tracking.publish_tf': True,
                'pos_tracking.publish_map_tf': True,
            }
        ],
        # Required: disabling intra-process comms so TF lookups work correctly
        # across nodes sharing this container.
        extra_arguments=[{'use_intra_process_comms': False}],
    )

    zed_container = ComposableNodeContainer(
        name='zed_container',
        namespace=camera_name,
        package='rclcpp_components',
        executable='component_container_isolated',
        # Required: multi-threaded executor so TF subscription callbacks can
        # fire while ZED's setPose() retry loop is running on another thread.
        # Without this, ZED deadlocks forever at "Waiting for valid static
        # transformations" because the single thread is blocked in the loop.
        arguments=['--use_multi_threaded_executor', '--ros-args', '--log-level', 'info'],
        composable_node_descriptions=[zed_component],
        output='both',
    )

    # ── Static TFs: ZED2i camera body chain ──────────────────────────────
    # ZED v5 (newer master) deadlocks at startup: setPose() calls
    # getSens2BaseTransform() which does lookupTransform(base_frame, sensor_frame)
    # = lookupTransform("zed_camera_link", "zed_left_camera_frame"), but ZED only
    # publishes these calibration TFs AFTER setPose() succeeds. Breaking the
    # deadlock by providing them here from known ZED2i physical dimensions
    # (verified against S/N 35394975 calibration from first successful launch).
    #
    # Values from working launch log:
    #   "Camera Center to Base [zed_camera_center->zed_camera_link] T={0,0,-0.015}"
    #   "CMOS Sensor to Camera Center [zed_left->zed_camera_center] T={0.010,-0.060,0}"
    static_tf_link_to_center = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        name='zed_link_to_center_tf',
        arguments=['0', '0', '-0.015', '0', '0', '0', '1',
                   'zed_camera_link', 'zed_camera_center'],
        output='screen',
    )

    static_tf_center_to_left = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        name='zed_center_to_left_tf',
        arguments=['0.010', '-0.060', '0', '0', '0', '0', '1',
                   'zed_camera_center', 'zed_left_camera_frame'],
        output='screen',
    )

    # ZED v5 no longer publishes zed_left_camera_frame → zed_left_camera_frame_optical.
    # Quaternion (-0.5, 0.5, -0.5, 0.5) rotates from body (x-fwd, y-left, z-up)
    # to ROS optical convention (x-right, y-down, z-fwd).
    static_tf_left_to_optical = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        name='zed_left_to_optical_tf',
        arguments=['0', '0', '0', '-0.5', '0.5', '-0.5', '0.5',
                   'zed_left_camera_frame', 'zed_left_camera_frame_optical'],
        output='screen',
    )

    # ── RTAB-Map SLAM ─────────────────────────────────────────────────────
    config_slam = os.path.join(pkg_dir, 'config', 'slam.yaml')

    rtabmap_node = Node(
        package='rtabmap_slam',
        executable='rtabmap',
        name='rtabmap',
        parameters=[
            config_slam,
            {'database_path': database_path},
        ],
        remappings=[
            # ZED ROS2 Wrapper v5 changed topic path (image_rect_color → color/rect/image).
            # Remap both names so this works regardless of rtabmap build version.
            ('rgb/image_rect_color', f'/{camera_name}/zed_node/rgb/color/rect/image'),
            ('rgb/image',            f'/{camera_name}/zed_node/rgb/color/rect/image'),
            ('rgb/camera_info',      f'/{camera_name}/zed_node/rgb/color/rect/camera_info'),
            ('depth/image',          f'/{camera_name}/zed_node/depth/depth_registered'),
            ('odom',                 f'/{camera_name}/zed_node/odom'),
            ('grid_map',             '/map'),
            ('cloud_map',            '/cloud_map'),
        ],
        output='both',
    )

    return [
        LogInfo(msg=TextSubstitution(text='[crest_zed_mapping] SLAM mode: ZED RGBD + RTAB-Map')),
        static_tf_link_to_center,
        static_tf_center_to_left,
        static_tf_left_to_optical,
        zed_container,
        rtabmap_node,
    ]


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('camera_name',    default_value='zed'),
        DeclareLaunchArgument('camera_model',   default_value='zed2i'),
        DeclareLaunchArgument('database_path',  default_value='/maps/rtabmap.db'),
        OpaqueFunction(function=launch_setup),
    ])
