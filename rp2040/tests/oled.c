#include "board.h"

#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include <string.h>

static bool attached;
static unsigned offset, contrast;
static uint8_t frame[1024];

bool oled_write(const uint8_t *bytes, size_t count)
{
    if (!attached)
        return false;
    if (bytes[0] == 0x40) {
        assert(offset <= sizeof(frame) - 16 && count == 17);
        memcpy(frame + offset, bytes + 1, 16);
    } else if (count == 4) {
        offset = (bytes[1] & 15) * 128 + (bytes[2] & 15) + (bytes[3] & 15) * 16;
    } else if (count == 3 && bytes[1] == 0x81) {
        contrast = bytes[2];
    }
    return true;
}

static void render(const Display *view, const Settings *settings, uint32_t start)
{
    screen_render(view, settings, start);
    for (uint32_t t = start; t < start + 64; ++t)
        screen_step(t);
}

int main(void)
{
    Display view = {0};
    screen_step(0);
    assert(!screen_online());
    attached = true;
    screen_step(500);
    assert(!screen_online());
    screen_render(&view, &defaults, 1000);
    screen_step(1000);
    screen_step(1001);
    assert(screen_online() && contrast == defaults.brightness);
    render(&view, &defaults, 1100);
    uint16_t startup = wire_crc(frame, sizeof(frame));

    view.connected = view.ever_connected = true;
    view.page = NETWORK_PAGE;
    strcpy(view.network[0], "Reseau a Noel");
    render(&view, &defaults, 1200);
    uint8_t plain[sizeof(frame)];
    memcpy(plain, frame, sizeof(plain));
    strcpy(view.network[0], "Réseau à Noël");
    render(&view, &defaults, 1200);
    assert(memcmp(plain, frame, sizeof(frame)) != 0);

    uint16_t previous = startup;
    for (int page = HOME; page <= POWER_PAGE; ++page) {
        view.page = page;
        render(&view, &defaults, 1200);
        uint16_t crc = wire_crc(frame, sizeof(frame));
        assert(crc != previous && crc != startup);
        previous = crc;
    }
    view.page = BATTERY_PAGE;
    view.battery = (Battery){3610, 620, true};
    Settings settings = defaults;
    settings.brightness = 202;
    screen_render(&view, &settings, 2400);
    screen_step(2400);
    assert(contrast == 202);
    for (uint32_t t = 2401; t < 2465; ++t)
        screen_step(t);
    uint16_t battery = wire_crc(frame, sizeof(frame));
    view.battery.centipercent = 8800;
    render(&view, &settings, 2400);
    assert(wire_crc(frame, sizeof(frame)) != battery);
    puts("OLED: startup, I2C recovery, French accents, all pages, contrast and battery: OK");
}
