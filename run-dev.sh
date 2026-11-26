#!/bin/sh
# Run Driver Center from the source tree (driver changes still need the
# installed helper at /usr/libexec/driver-center/).
cd "$(dirname "$0")"
PYTHONPATH=src exec python3 -m driver_center "$@"
