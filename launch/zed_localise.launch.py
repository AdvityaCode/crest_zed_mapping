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

    # ── ZED camera: perception_plus config (RGBD + positional tracking) ──
    # publish_map_tf disabled — RTAB-Map owns map→zed_odom in localisation mode.
    config_common = os.path.join(pkg_dir, 'config', 'common.yaml')
    config_camera = os.path.join(pkg_dir, 'config', 'zed2i.yaml')
    config_mode = os.path.join(pkg_dir, 'config', 'perception_plus.yaml')

    zed_parameters = [
        config_common,
        config_camera,
        config_mode,
        {
            'general.camera_name': camera_name,
            'general.camera_model': camera_model,
            'pos_tracking.pos_tracking_enabled': True,
            'pos_tracking.publish_tf': True,
            # RTAB-Map publishes map→zed_odom; disable ZED's map TF to avoid conflict
            'pos_tracking.publish_map_tf': False,
        }
    ]

    zed_component = ComposableNode(
        package='zed_components',
        namespace=camera_name,
        plugin='stereolabs::ZedCamera',
        name='zed_node',
        parameters=zed_parameters,
        extra_arguments=[{'use_intra_process_comms': False}]
    )

    zed_container = ComposableNodeContainer(
        name='zed_container',
        namespace=camera_name,
        package='rclcpp_components',
        executable='component_container_isolated',
        arguments=['--use_multi_threaded_executor', '--ros-args', '--log-level', 'info'],
        output='both',
        composable_node_descriptions=[zed_component]
    )

    # ── Static TF: ZED camera geometry ───────────────────────────────────
    static_tf_link_to_center = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        name='zed_link_to_center_tf',
        arguments=['0', '0', '0.015', '0', '0', '0',
                   'zed_camera_link', 'zed_camera_center'],
        output='screen',
    )

    static_tf_center_to_left = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        name='zed_center_to_left_tf',
        arguments=['-0.01', '0.06', '0', '0', '0', '0',
                   'zed_camera_center', 'zed_left_camera_frame'],
        output='screen',
    )

    # ── RTAB-Map localisation node (read-only map) ───────────────────────
    # Mem/IncrementalMemory: false — no new map data saved
    # Mem/InitWMWithAllNodes: true — full map loaded into working memory
    # Publishes:
    #   /map        — 2D OccupancyGrid (loaded from database, static)
    #   /cloud_map  — 3D PointCloud2 (loaded from database, static)
    #   TF: map → zed_odom (localisation pose corrections)
    config_localisation = os.path.join(pkg_dir, 'config', 'localisation.yaml')

    rtabmap_node = Node(
        package='rtabmap_slam',
        executable='rtabmap',
        name='rtabmap',
        parameters=[
            config_localisation,
            {'database_path': database_path},
        ],
        remappings=[
            # ── Inputs from ZED ──────────────────────────────────────────
            # ZED ROS2 Wrapper v5 removed legacy topic /rgb/image_rect_color
            # and /rgb/camera_info. New topic names use the color/rect hierarchy.
            ('rgb/image',       f'/{camera_name}/zed_node/rgb/color/rect/image'),
            ('rgb/camera_info', f'/{camera_name}/zed_node/rgb/color/rect/camera_info'),
            ('depth/image',     f'/{camera_name}/zed_node/depth/depth_registered'),
            ('odom',            f'/{camera_name}/zed_node/odom'),
            # ── Standardised output topics ───────────────────────────────
            ('grid_map',        '/map'),
            ('cloud_map',       '/cloud_map'),
        ],
        output='both',
    )

    return [
        LogInfo(msg=TextSubstitution(text='[crest_zed_mapping] Launching localisation mode (read-only map)')),
        static_tf_link_to_center,
        static_tf_center_to_left,
        zed_container,
        rtabmap_node,
    ]


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument(
            'camera_name',
            default_value='zed',
            description='Camera namespace'),
        DeclareLaunchArgument(
            'camera_model',
            default_value='zed2i',
            description='Camera model'),
        DeclareLaunchArgument(
            'database_path',
            default_value='/maps/rtabmap.db',
            description='Path to existing RTAB-Map database file'),
        OpaqueFunction(function=launch_setup),
    ])
