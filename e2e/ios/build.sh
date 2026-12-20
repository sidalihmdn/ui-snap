#!/bin/sh
# Builds build/Demo.app for the simulator, without an Xcode project.
set -e
cd "$(dirname "$0")"
export DEVELOPER_DIR="${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}"
rm -rf build/Demo.app
mkdir -p build/Demo.app
cp Info.plist build/Demo.app/
xcrun -sdk iphonesimulator swiftc -parse-as-library -O -target "$(uname -m)-apple-ios17.0-simulator" Demo.swift -o build/Demo.app/Demo
codesign --force --sign - build/Demo.app
echo "build/Demo.app"
