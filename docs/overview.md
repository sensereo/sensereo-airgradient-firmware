# Sensereo AirGradient firmware overview

Verified: 2026-12-04. This fork maintains the MQTT TLS adaptation of AirGradient 3.7.1 for ESP32-C3 OneOpenAir. Sensor acquisition and measurement averaging feed both the existing official-cloud HTTPS path and the optional user-configured MQTT path.

`examples/OneOpenAir/OneOpenAir.ino` coordinates scheduling. `src/AgValue.cpp` manages measurements; `src/MqttClient.cpp` configures MQTT; `src/MqttTlsClock.cpp` gates TLS startup on synchronized time; `src/MqttTrustedCa.h` contains a public trust anchor. `platformio.ini`, `CMakeLists.txt` and `sdkconfig.defaults` define the pinned build.

The maintained source is separate from the upstream reference checkout and from local historical binaries. See the [build guide](guides/sensereo-build.md) for verification and release procedures. A merged change, a build and a deployed device version are separate states; the source-import work does not deploy firmware.
