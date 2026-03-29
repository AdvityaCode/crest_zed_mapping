cmake_minimum_required(VERSION 3.8)
project(crest_zed_mapping)

find_package(ament_cmake REQUIRED)

# Install config files
install(DIRECTORY
  config
  DESTINATION share/${PROJECT_NAME}
)

# Install launch files
install(DIRECTORY
  launch
  DESTINATION share/${PROJECT_NAME}
)

ament_package()
