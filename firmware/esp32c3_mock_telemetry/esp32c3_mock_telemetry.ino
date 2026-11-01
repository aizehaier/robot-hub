/*
 * Robot Hub — ESP32-C3 SuperMini mock telemetry firmware (READ-ONLY).
 *
 * Emits one JSON telemetry line every 20 ms (50 Hz target) over USB serial.
 * This is a PURE SIMULATION: it never drives servos or motors and never sends
 * motion control commands. Device identity is clearly marked as simulated.
 *
 * Board : "ESP32C3 Dev Module" (fqbn: esp32:esp32:esp32c3)
 * Serial: 460800 8N1. If the board uses native USB, enable "USB CDC On Boot"
 *         so `Serial` maps to the USB-CDC port.
 */

#include <Arduino.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

// --- configuration -----------------------------------------------------------
#define SERIAL_BAUD 460800   // 460800 to reach ~50 Hz with the ~780-byte JSON frame
#define INTERVAL_MS 20       // 50 Hz target, non-blocking millis() scheduling
#define NUM_JOINTS 8
#define JSON_BUF_SIZE 1024   // fixed buffer; no dynamic allocation

// MOCK joint limits (rad) — TEST data, NOT real mechanical limits.
#define MOCK_LIMIT_MIN (-0.8f)
#define MOCK_LIMIT_MAX (0.8f)

// Per-joint smooth sine parameters. Positions stay inside the mock limits.
static const float JOINT_AMP[NUM_JOINTS]   = {0.50f, 0.40f, 0.60f, 0.45f, 0.35f, 0.50f, 0.40f, 0.55f};
static const float JOINT_OMEGA[NUM_JOINTS] = {1.00f, 1.30f, 0.70f, 1.10f, 1.50f, 0.90f, 1.20f, 0.80f};
static const float JOINT_PHASE[NUM_JOINTS] = {0.00f, 1.57f, 3.14f, 4.71f, 0.78f, 2.35f, 3.92f, 5.49f};

static unsigned long last_send_ms = 0;
static uint32_t seq = 0;
static char json_buf[JSON_BUF_SIZE];
static size_t json_len = 0;

// Append to the fixed JSON buffer (printf-style, no dynamic allocation).
static void append(const char* fmt, ...) {
    if (json_len >= JSON_BUF_SIZE - 1) return;  // buffer full: stop (defensive)
    va_list args;
    va_start(args, fmt);
    int n = vsnprintf(json_buf + json_len, JSON_BUF_SIZE - json_len, fmt, args);
    va_end(args);
    if (n > 0) {
        json_len += (size_t)n;
        if (json_len >= JSON_BUF_SIZE) json_len = JSON_BUF_SIZE - 1;
    }
}

void setup() {
    // Enlarge the TX buffer so Serial.println of one ~780-byte frame becomes a
    // fast buffer write and the UART drains in the background (less blocking).
    // (Primarily relevant for the USB-UART bridge; USB CDC buffers separately.)
    Serial.setTxBufferSize(1024);
    Serial.begin(SERIAL_BAUD);
    // On native-USB boards, wait briefly for the host to enumerate.
    while (!Serial && millis() < 1500) { /* spin */ }
    last_send_ms = millis();
}

void loop() {
    unsigned long now = millis();
    if (now - last_send_ms < INTERVAL_MS) return;  // non-blocking: not due yet
    // Skip missed slots instead of backfilling expired frames.
    last_send_ms = now;
    // On native USB with no host attached, skip instead of blocking forever.
    if (!Serial) return;

    float t = now / 1000.0f;
    json_len = 0;
    json_buf[0] = '\0';

    append(
        "{\"protocol_version\":\"1.0\","
        "\"device_id\":\"c3_mock_001\","
        "\"device_type\":\"simulated_biped\","
        "\"hardware\":\"ESP32-C3 SuperMini\","
        "\"simulated\":true,"
        "\"seq\":%lu,\"timestamp_ms\":%lu,\"joints\":[",
        (unsigned long)seq, (unsigned long)now);

    for (int i = 0; i < NUM_JOINTS; i++) {
        float pos = JOINT_AMP[i] * sinf(JOINT_OMEGA[i] * t + JOINT_PHASE[i]);
        float vel = JOINT_AMP[i] * JOINT_OMEGA[i] * cosf(JOINT_OMEGA[i] * t + JOINT_PHASE[i]);
        if (pos < MOCK_LIMIT_MIN) pos = MOCK_LIMIT_MIN;  // defensive clamp
        if (pos > MOCK_LIMIT_MAX) pos = MOCK_LIMIT_MAX;
        append("%s{\"joint_id\":\"joint_%d\",\"position\":%.3f,\"velocity\":%.3f}",
               (i == 0) ? "" : ",", i + 1, pos, vel);
    }

    // Static IMU. Assumed coordinate frame (right-handed): x=forward, y=left,
    // z=up. Acceleration INCLUDES gravity (+z ~= 9.81 m/s^2). orientation is
    // null because no sensor fusion is performed.
    append(
        "],\"imu\":{"
        "\"acceleration\":{\"x\":0.000,\"y\":0.000,\"z\":9.810,\"unit\":\"m/s^2\"},"
        "\"angular_velocity\":{\"x\":0.000,\"y\":0.000,\"z\":0.000,\"unit\":\"rad/s\"},"
        "\"orientation\":null}}");

    Serial.println(json_buf);
    seq++;
}
