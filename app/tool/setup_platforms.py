#!/usr/bin/env python3
"""
Chạy MỘT LẦN sau `flutter create .` để chỉnh cấu hình nền tảng:
  - Android: quyền INTERNET, hiện app trên launcher của Android TV, banner TV
  - macOS: cho phép app truy cập mạng

    cd app
    flutter create --platforms=android,ios,windows,macos,linux .
    python tool/setup_platforms.py
"""
import re
import shutil
from pathlib import Path

APP = Path(__file__).resolve().parent.parent


def patch_android():
    manifest = APP / "android/app/src/main/AndroidManifest.xml"
    if not manifest.exists():
        print("Bỏ qua Android (chưa có thư mục android/)")
        return
    xml = manifest.read_text(encoding="utf-8")

    head = []
    if "android.permission.INTERNET" not in xml:
        head.append('<uses-permission android:name="android.permission.INTERNET"/>')
    if "android.software.leanback" not in xml:
        head.append('<uses-feature android:name="android.software.leanback" android:required="false"/>')
    if "android.hardware.touchscreen" not in xml:
        head.append('<uses-feature android:name="android.hardware.touchscreen" android:required="false"/>')
    if head:
        xml = re.sub(r"(<manifest[^>]*>)", r"\1\n    " + "\n    ".join(head), xml, count=1)

    if "android:banner" not in xml:
        xml = re.sub(r"<application\b", '<application\n        android:banner="@drawable/tv_banner"', xml, count=1)

    if "LEANBACK_LAUNCHER" not in xml:
        xml = xml.replace(
            '<category android:name="android.intent.category.LAUNCHER"/>',
            '<category android:name="android.intent.category.LAUNCHER"/>\n'
            '                <category android:name="android.intent.category.LEANBACK_LAUNCHER"/>',
            1,
        )
    manifest.write_text(xml, encoding="utf-8")

    drawable = APP / "android/app/src/main/res/drawable"
    drawable.mkdir(parents=True, exist_ok=True)
    banner_src = APP / "tool/tv_banner.png"
    if banner_src.exists():
        shutil.copy(banner_src, drawable / "tv_banner.png")
    print("Android: đã thêm INTERNET, Android TV launcher, banner")


def patch_android_debug():
    """Bản debug được phép dùng http:// để xem thử bằng tools/serve_local.py."""
    f = APP / "android/app/src/debug/AndroidManifest.xml"
    if not f.exists():
        return
    xml = f.read_text(encoding="utf-8")
    if "usesCleartextTraffic" not in xml:
        xml = xml.replace(
            "</manifest>",
            '    <application android:usesCleartextTraffic="true"/>\n</manifest>', 1)
        f.write_text(xml, encoding="utf-8")
        print("Android debug: cho phép http:// (server local)")


def patch_macos():
    for name in ("DebugProfile.entitlements", "Release.entitlements"):
        f = APP / "macos/Runner" / name
        if not f.exists():
            continue
        xml = f.read_text(encoding="utf-8")
        if "com.apple.security.network.client" not in xml:
            xml = xml.replace(
                "<dict>",
                "<dict>\n\t<key>com.apple.security.network.client</key>\n\t<true/>",
                1,
            )
            f.write_text(xml, encoding="utf-8")
    if (APP / "macos").exists():
        print("macOS: đã bật quyền truy cập mạng")


if __name__ == "__main__":
    patch_android()
    patch_android_debug()
    patch_macos()
