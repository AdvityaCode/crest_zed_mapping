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

    # Config files: common + zed2i + perception (RGB-only)
    config_common = os.path.join(pkg_dir, 'config', 'common.yaml')
    config_camera = os.path.join(pkg_dir, 'config', 'zed2i.yaml')
    config_mode = os.path.join(pkg_dir, 'config', 'perception.yaml')

    node_parameters = [
        config_common,
        config_camera,
        config_mode,
        {
            'general.camera_name': camera_name,
            'general.camera_model': camera_model,
        }
    ]

    zed_component = ComposableNode(
        package='zed_components',
        namespace=camera_name,
        plugin='stereolabs::ZedCamera',
        name='zed_node',
        parameters=node_parameters,
        extra_arguments=[{'use_intra_process_comms': True}]
    )

    container = ComposableNodeContainer(
        name='zed_container',
        namespace=camera_name,
        package='rclcpp_components',
        executable='component_container_isolated',
        arguments=['--use_multi_threaded_executor', '--ros-args', '--log-level', 'info'],
        output='both',
        composable_node_descriptions=[zed_component]
    )

    # Static TF: base_link -> zed_camera_link (identity — standalone camera, no robot URDF)
    static_tf = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        name='zed_base_link_tf',
        arguments=[
            '--x', '0', '--y', '0', '--z', '0',
            '--qx', '0', '--qy', '0', '--qz', '0', '--qw', '1',
            '--frame-id', 'base_link',
            '--child-frame-id', f'{camera_name}_camera_link',
        ],
    )

    return [
        LogInfo(msg=TextSubstitution(text='[crest_zed_mapping] Launching perception mode (RGB-only)')),
        static_tf,
        container,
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
        OpaqueFunction(function=launch_setup),
    ])
