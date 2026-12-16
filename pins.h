#pragma once
#if CONFIG_IDF_TARGET_ESP32S3
#define TFT_SCL 8
#define TFT_SDA 9
#define TFT_DC 10
#define TFT_CS 11
#define TFT_RST 12
#define TOUCH_PIN 13
#define MIC_SCK 4
#define MIC_WS 2
#define MIC_SD 1
#define SPK_BCLK 7
#define SPK_LRC 6
#define SPK_DIN 5
#else
#define TFT_SCL 18
#define TFT_SDA 23
#define TFT_DC 16
#define TFT_CS 17
#define TFT_RST 4
#define TOUCH_PIN 33
#define MIC_SCK 26
#define MIC_WS 25
#define MIC_SD 32
#define SPK_BCLK 27
#define SPK_LRC 21
#define SPK_DIN 22
#endif
