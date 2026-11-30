#pragma once
// Optional. The installer page can set these on the device instead.
// To build them in, copy this file to config.h and fill in your details.
// config.h is in .gitignore, so your Wi-Fi password never goes to GitHub.

#define WIFI_SSID "your-wifi-name"
#define WIFI_PASS "your-wifi-password"

// Address of the bridge server (no slash at the end).
// Laptop on the same Wi-Fi:  "http://192.168.1.10:8000"
// Deployed on Render:        "https://your-app.onrender.com"
#define BRIDGE_URL "http://192.168.1.10:8000"
