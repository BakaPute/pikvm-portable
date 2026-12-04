#ifndef PORTABLE_BOARD_H
#define PORTABLE_BOARD_H

#include "control.h"

enum { PI_TX = 0, PI_RX = 1, POWER_HOLD = 2, ENCODER_A = 3, ENCODER_B = 4,
       BUTTON = 5, SDA = 6, SCL = 7, FAN_PWM = 8, PI_LIVE = 9 };

typedef struct {
    uint8_t tx[WIRE_LINE];
    size_t tx_size, tx_offset;
    Decoder rx;
} Serial;

typedef struct {
    uint16_t millivolts, centipercent;
    bool valid;
} Battery;

void peripherals_init(void);
void serial_flush(Serial *serial);
bool serial_send(Serial *serial, const Message *msg);
Battery battery_read(void);
void fan_pwm(unsigned duty);
Settings flash_load(void);
bool flash_save(const Settings *settings);
bool oled_write(const uint8_t *bytes, size_t count);

enum { HOME, NETWORK_PAGE, SYSTEM_PAGE, BATTERY_PAGE, STORAGE_PAGE, MENU, FAN_PAGE, OLED_PAGE, POWER_PAGE };
typedef struct {
    int page, selection, choice;
    uint8_t system[SYSTEM_SIZE];
    char network[3][44];
    char storage[2][48];
    const char *notice;
    bool connected, ever_connected, shutting_down, edit_duty;
    Battery battery;
    unsigned pwm;
} Display;

void screen_render(const Display *view, const Settings *settings, uint32_t now);
void screen_step(uint32_t now);
bool screen_online(void);

#endif
