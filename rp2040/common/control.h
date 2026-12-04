#ifndef PORTABLE_CONTROL_H
#define PORTABLE_CONTROL_H

#include "wire.h"

enum { FAN_AUTO, FAN_MANUAL, FAN_QUIET, FAN_FULL };
enum { CONFIG_SIZE = 10, CONFIG_CHANGE_SIZE = 2 * CONFIG_SIZE, HARDWARE_SIZE = 29, SYSTEM_SIZE = 17 };

typedef struct {
    uint8_t mode, duty, brightness, profile;
    uint8_t low_temp, high_temp, min_duty, hysteresis;
    uint8_t warning, critical;
} Settings;

extern const Settings defaults;
bool settings_decode(Settings *settings, const uint8_t bytes[CONFIG_SIZE]);
void settings_encode(const Settings *settings, uint8_t bytes[CONFIG_SIZE]);

typedef struct {
    uint32_t since;
    uint8_t phase;
    bool confirmed;
} PowerSignal;

void power_sample(PowerSignal *signal, bool level, uint32_t now);
bool power_cut(const PowerSignal *signal, bool button_released);

typedef struct {
    uint32_t transition, pressed, released;
    uint32_t pushes, turns;
    uint8_t previous_ab, clicks;
    int8_t quadrature;
    bool raw, stable, armed, long_sent;
} Input;

enum { NO_GESTURE, SHORT_PRESS, DOUBLE_PRESS, MULTI_PRESS, LONG_PRESS };
int input_rotate(Input *input, uint8_t ab);
int input_button(Input *input, bool raw, uint32_t now);

typedef struct {
    uint32_t start;
    int reference;
    unsigned demand;
    uint8_t mode;
} Fan;

unsigned fan_update(Fan *fan, const Settings *settings, int temperature, uint32_t now);

typedef struct {
    uint32_t since, last_request;
    bool critical, requested;
} BatteryGuard;

bool battery_shutdown_due(BatteryGuard *guard, bool valid, unsigned centipercent,
                          unsigned critical, bool action_available, uint32_t now);

#endif
