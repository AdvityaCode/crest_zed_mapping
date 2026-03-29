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

    # Config files: common + zed2i + perception_plus (RGBD)
    config_common = os.path.join(pkg_dir, 'config', 'common.yaml')
    config_camera = os.path.join(pkg_dir, 'config', 'zed2i.yaml')
    config_mode = os.path.join(pkg_dir, 'config', 'perception_plus.yaml')

    node_parameters = [
        config_common,
        config_camera,
        config_mode,
        {
            'general.camera_name': camera_name,
            'general.camera_model': camera_model,
            'pos_tracking.pos_tracking_enabled': True,
            'pos_tracking.publish_tf': True,
            'pos_tracking.publish_map_tf': False,
        }
    ]

    zed_component = ComposableNode(
        package='zed_components',
        namespace=camera_name,
        plugin='stereolabs::ZedCamera',
        name='zed_node',
        parameters=node_parameters,
        extra_arguments=[{'use_intra_process_comms': False}]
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

    # ZED ROS2 Wrapper v5 requires the camera geometry TF chain from the URDF
    # (normally provided by robot_state_publisher) before starting positional tracking.
    # We publish the two missing static links for ZED2i directly:
    #   zed_camera_link → zed_camera_center  (xyz: 0 0 0.015, height/2 of ZED2i body)
    #   zed_camera_center → zed_left_camera_frame  (xyz: -0.01 0.06 0, optical+baseline offset)
    # ZED itself then publishes zed_odom → zed_camera_link (dynamic, publish_tf=True).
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

    return [
        LogInfo(msg=TextSubstitution(text='[crest_zed_mapping] Launching perception+ mode (RGBD)')),
        static_tf_link_to_center,
        static_tf_center_to_left,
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