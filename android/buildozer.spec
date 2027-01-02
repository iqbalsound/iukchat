[app]
title = IUKChat
package.name = iukchat
package.domain = com.iqbalsound
source.dir = .
source.include_exts = py,png
version = 1.0.5
icon.filename = icon.png
requirements = python3,kivy==2.3.0,libffi,cffi,libsodium,pynacl,openssl,paho-mqtt==2.1.0,certifi
orientation = portrait
fullscreen = 0
android.permissions = INTERNET
android.api = 34
android.minapi = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.allow_backup = False
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
