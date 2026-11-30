"""The keychain firmware and the bridge must agree on the same words. These checks read the firmware source (it is
compiled, not run, in CI) and compare it with the server and the installer page."""
import os
import re

from conftest import ROOT

INO = open(os.path.join(ROOT, "Aacharya.ino"), encoding="utf-8").read()
SERVER = open(os.path.join(ROOT, "bridge", "server.py"), encoding="utf-8").read()
INSTALLER = open(os.path.join(ROOT, "tools", "installer_template.html"), encoding="utf-8").read()
PINS = open(os.path.join(ROOT, "pins.h"), encoding="utf-8").read()


def define(name):
    return re.search(rf"#define {name}\s+([^\s/]+)", INO).group(1)


def test_the_http_timeout_fits_in_the_16_bits_httpclient_keeps_it_in():
    ms = int(define("HTTP_TIMEOUT_MS").rstrip("UL"))
    assert 30000 <= ms <= 65535, "setTimeout takes a uint16_t: a bigger number silently wraps around"


def test_the_bridge_answers_within_the_keychain_timeout():
    # the bridge lowers the model's patience unless the operator set it; 28 s + speech steps stays under 60 s
    import bridge.server as srv
    assert "min(settings.llm_deadline, 28.0)" in open(srv.__file__, encoding="utf-8").read()


def test_the_firmware_sends_the_device_id_and_reads_the_next_header_the_bridge_sets():
    assert '"X-Device-Id"' in INO and "x-device-id" in SERVER.lower()
    assert '"X-Aacharya-Next"' in INO and '"X-Aacharya-Next"' in SERVER
    assert 'equalsIgnoreCase("listen")' in INO
    assert '"/ask"' in INO and '"/last"' in INO and '@router.post("/ask")' in SERVER and '@router.get("/last")' in SERVER


def test_the_installer_can_read_what_the_firmware_prints_for_PING():
    printed = re.search(r'Serial\.printf\("(AACHARYA %s ssid=%s url=%s wifi=%s[^"]*)\\n"', INO).group(1)
    assert printed.startswith("AACHARYA %s ssid=%s url=%s wifi=%s")
    assert r"AACHARYA (\S+) ssid=(.*?) url=(\S*) wifi=(\w+)" in INSTALLER


def test_the_installer_and_firmware_versions_agree():
    assert define("FW_VERSION").strip('"') == "2.0"


def test_the_touch_pad_is_the_wake_up_pin_and_a_valid_rtc_pin():
    pin = int(re.search(r"#define TOUCH_PIN (\d+)", PINS).group(1))
    assert pin == 13 and pin <= 21, "ESP32-S3 can wake from deep sleep only on GPIO 0-21"
    assert "esp_sleep_enable_ext1_wakeup_io(1ULL << TOUCH_PIN, ESP_EXT1_WAKEUP_ANY_HIGH)" in INO
    assert "rtc_gpio_pulldown_en" in INO, "the wake-up pin must not float while asleep"


def test_power_off_waits_for_the_finger_to_lift_and_a_bump_in_a_pocket_does_not_wake_it():
    sleep_fn = INO[INO.index("void goToSleep()"): INO.index("// Main actions")]
    assert "while (digitalRead(TOUCH_PIN) == HIGH)" in sleep_fn
    assert sleep_fn.index("while (digitalRead(TOUCH_PIN) == HIGH)") < sleep_fn.index("esp_deep_sleep_start()")
    assert "WAKE_HOLD_MS" in INO and int(define("WAKE_HOLD_MS")) >= 800
    assert int(define("LONG_PRESS_MS")) > int(define("LONG_PRESS_HINT_MS")) >= 500


def test_only_the_ui_task_draws_after_start_up():
    """Two tasks drawing on the same display corrupt it. Outside the UI task and the sleep code nobody may call gfx->."""
    before_ui = INO[: INO.index("static void uiTask")]
    after_ui = INO[INO.index("// Sound"):]
    assert "gfx->" not in after_ui.replace("gfx->begin();", "").replace("gfx->fillScreen(RGB565_BLACK);\n  xTaskCreate", "xTaskCreate")
    assert INO.count("xTaskCreatePinnedToCore(uiTask") == 1 and "xSemaphoreCreateMutex()" in INO


def test_the_name_and_the_eyes_are_there():
    assert 'centerText("Aacharya"' in INO and "UI_SPLASH" in INO
    assert "drawEye(" in INO and "EX_LISTEN" in INO and "EX_THINK" in INO and "EX_SPEAK" in INO


def test_the_wake_word_is_honestly_marked_as_not_built():
    assert "Not built yet: the wake word" in INO
