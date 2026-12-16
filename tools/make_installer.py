"""
Builds dist/Aacharya_Installer.html: one file that installs the firmware from Chrome.

Usage:
  python3 tools/make_installer.py <build_dir> <esptool-js bundle.js> [default_bridge_url]

<build_dir> is the folder made by:
  arduino-cli compile -b "esp32:esp32:esp32s3:CDCOnBoot=cdc,PSRAM=enabled,FlashSize=4M,PartitionScheme=huge_app" --export-binaries .
(it contains Aacharya.ino.bin, Aacharya.ino.bootloader.bin, Aacharya.ino.partitions.bin, boot_app0.bin)
<bundle.js> comes from: npm install esptool-js  (node_modules/esptool-js/bundle.js)
"""
import base64
import pathlib
import re
import sys

root = pathlib.Path(__file__).resolve().parent.parent
build = pathlib.Path(sys.argv[1])
bundle = pathlib.Path(sys.argv[2])
bridge = sys.argv[3] if len(sys.argv) > 3 else ""
chip = sys.argv[4] if len(sys.argv) > 4 else "esp32s3"
BOOT_ADDR, CHIP_RE, CHIP_NAME = ("0x1000", "^ESP32(?!-S[23]|-C|-H|-P4)", "ESP32") if chip == "esp32" else ("0x0", "ESP32-S3", "ESP32-S3")

b64 = lambda p: base64.b64encode(pathlib.Path(p).read_bytes()).decode()
version = re.search(r'#define FW_VERSION "([^"]+)"', (root / "Aacharya.ino").read_text()).group(1)

html = (root / "tools" / "installer_template.html").read_text(encoding="utf-8")
for key, value in {
    "__FW_VERSION__": version,
    "__DEFAULT_BRIDGE__": bridge,
    "__BOOT_ADDR__": BOOT_ADDR,
    "__CHIP_RE__": CHIP_RE,
    "__CHIP_NAME__": CHIP_NAME,
    "__ESPTOOL_B64__": b64(bundle),
    "__BIN_BOOTLOADER__": b64(build / "Aacharya.ino.bootloader.bin"),
    "__BIN_PARTITIONS__": b64(build / "Aacharya.ino.partitions.bin"),
    "__BIN_BOOTAPP0__": b64(build / "boot_app0.bin"),
    "__BIN_APP__": b64(build / "Aacharya.ino.bin"),
}.items():
    html = html.replace(key, value)

out = root / "dist" / "Aacharya_Installer.html"
out.parent.mkdir(exist_ok=True)
out.write_text(html, encoding="utf-8")
print(f"Wrote {out} ({out.stat().st_size // 1024} KB)")
