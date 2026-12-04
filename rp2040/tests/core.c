#include "control.h"

#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void protocol(void)
{
    assert(wire_crc("123456789", 9) == 0x29b1);
    Message m = {.kind = HARDWARE, .session = 0x70304011, .id = 123, .size = WIRE_BODY};
    for (unsigned i = 0; i < WIRE_BODY; ++i)
        m.data[i] = i ^ 0x3c;
    char line[WIRE_LINE];
    size_t size = wire_encode(&m, line);
    assert(size == WIRE_LINE);
    Decoder d = {0};
    Message result;
    for (unsigned i = 0; i < size; ++i)
        assert(wire_feed(&d, line[i], &result) == (i == size - 1));
    assert(m.kind == result.kind && m.session == result.session && m.id == result.id && m.size == result.size);
    assert(memcmp(m.data, result.data, m.size) == 0);
    char stored = line[24];
    line[24] = stored == '0' ? '1' : '0';
    for (unsigned i = 0; i < size; ++i)
        assert(!wire_feed(&d, line[i], &result));
    line[24] = stored;
    for (unsigned i = 0; i < size / 2; ++i)
        assert(!wire_feed(&d, line[i], &result));
    assert(!wire_feed(&d, '\n', &result));
    for (unsigned i = 0; i <= 2 * WIRE_LINE; ++i)
        assert(!wire_feed(&d, 'A', &result));
    assert(!wire_feed(&d, '\n', &result));
    assert(d.errors == 3);
    for (unsigned i = 0; i < size; ++i)
        assert(wire_feed(&d, line[i], &result) == (i == size - 1));
    assert(newer(1, UINT32_MAX) && !newer(UINT32_MAX, 1) && !newer(33, 33));
}

static void power(void)
{
    PowerSignal s = {0};
    for (uint32_t ms = 0; ms < 30000; ++ms) {
        power_sample(&s, ms < 700 || (ms > 2000 && ms < 2050) ||
                     (ms > 7000 && ms < 9000), ms);
        assert(!power_cut(&s, true));
    }
    // Power-off without a UART, with the button held past the kernel sequence.
    for (uint32_t ms = 30000; ms < 30500; ++ms)
        power_sample(&s, ms < 30100 || ms >= 30200, ms);
    assert(s.confirmed && !power_cut(&s, false) && power_cut(&s, true));
    power_sample(&s, false, 30500);
    assert(!power_cut(&s, true));
    for (uint32_t ms = 30501; ms < 30600; ++ms)
        power_sample(&s, true, ms);
    assert(!power_cut(&s, true));
}

static void input(void)
{
    Input i = {.previous_ab = 3};
    for (uint32_t ms = 0; ms < 1500; ++ms)
        assert(input_button(&i, true, ms) == NO_GESTURE);
    for (uint32_t ms = 1500; ms < 1550; ++ms)
        assert(input_button(&i, false, ms) == NO_GESTURE);
    for (uint32_t ms = 1550; ms < 2800; ++ms)
        assert(input_button(&i, true, ms) == (ms == 2480 ? LONG_PRESS : NO_GESTURE));
    for (uint32_t ms = 2800; ms < 3320; ++ms) {
        bool pressed = (ms >= 2850 && ms < 2900) || (ms >= 2950 && ms < 3000);
        assert(input_button(&i, pressed, ms) == (ms == 3310 ? DOUBLE_PRESS : NO_GESTURE));
    }
    assert(input_rotate(&i, 1) == 0);
    assert(input_rotate(&i, 0) == 0);
    assert(input_rotate(&i, 2) == 0);
    assert(input_rotate(&i, 3) == -1 && i.turns == 1 && i.pushes == 3);
    assert(input_rotate(&i, 2) == 0);
    assert(input_rotate(&i, 0) == 0);
    assert(input_rotate(&i, 1) == 0);
    assert(input_rotate(&i, 3) == 1 && i.turns == 2);
    assert(input_rotate(&i, 0) == 0 && input_rotate(&i, 3) == 0);
}

static void cooling(void)
{
    Fan f = {0};
    Settings s = defaults;
    uint8_t bytes[CONFIG_SIZE];
    settings_encode(&s, bytes);
    assert(settings_decode(&s, bytes));
    bytes[9] = bytes[8];
    assert(!settings_decode(&s, bytes));
    s.mode = FAN_QUIET;
    assert(fan_update(&f, &s, -1, 0) == 100);
    assert(fan_update(&f, &s, 30, 2000) == 0);
    assert(fan_update(&f, &s, 60, 3000) == 100);
    unsigned demand = fan_update(&f, &s, 60, 4000);
    assert(demand > 40 && demand < 60);
    assert(fan_update(&f, &s, 59, 4050) == demand);
    assert(fan_update(&f, &s, 55, 4100) < demand);
    assert(fan_update(&f, &s, 70, 4200) == 100);
    assert(fan_update(&f, &s, -1, 4300) == 100);
    s.min_duty = 60;
    assert(fan_update(&f, &s, 65, 5000) == 60);
}

static void battery(void)
{
    BatteryGuard guard = {0};
    assert(!battery_shutdown_due(&guard, true, 490, 5, true, 1000));
    assert(!battery_shutdown_due(&guard, false, 490, 5, true, 10999));
    assert(!battery_shutdown_due(&guard, true, 490, 5, true, 11000));
    assert(!battery_shutdown_due(&guard, true, 490, 5, false, 21000));
    assert(battery_shutdown_due(&guard, true, 490, 5, true, 22000));
    assert(!battery_shutdown_due(&guard, true, 490, 5, true, 23000));
    assert(battery_shutdown_due(&guard, true, 490, 5, true, 82000));
    assert(!battery_shutdown_due(&guard, true, 510, 5, true, 83000));
}

int main(void)
{
    protocol();
    power();
    input();
    cooling();
    battery();
    puts("CRC/framing, power-off, button/encoder, cooling, battery: OK");
}
