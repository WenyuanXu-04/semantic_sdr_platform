#!/usr/bin/env bash
# 以太网连接 E310 时，将本机网口 enP8p1s0 设置为 192.168.1.100/24。
# E310 设备地址保持为 192.168.1.10；此配置仅在当前系统运行期间生效。
set -euo pipefail

sudo ip link set enP8p1s0 up
sudo ip addr add 192.168.1.100/24 dev enP8p1s0
