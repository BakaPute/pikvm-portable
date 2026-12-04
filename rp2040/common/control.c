#include "control.h"

const Settings defaults = {FAN_AUTO, 65, 160, 0, 45, 70, 40, 3, 15, 5};

void settings_encode(const Settings *s, uint8_t b[CONFIG_SIZE])
{
    b[0] = s->mode; b[1] = s->duty; b[2] = s->brightness; b[3] = s->profile;
    b[4] = s->low_temp; b[5] = s->high_temp; b[6] = s->min_duty; b[7] = s->hysteresis;
    b[8] = s->warning; b[9] = s->critical;
}

bool settings_decode(Settings *s, const uint8_t b[CONFIG_SIZE])
{
    if (b[0] > FAN_FULL || b[1] > 100 || !b[2] || b[3] > 1 ||
        b[4] < 30 || b[5] > 80 || b[5] < b[4] + 5 ||
        b[6] < 30 || b[6] > 100 || b[7] < 1 || b[7] > 10 ||
        b[8] < 5 || b[8] > 50 || b[9] < 2 || b[9] >= b[8])
        return false;
    *s = (Settings){b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7], b[8], b[9]};
    return true;
}

void power_sample(PowerSignal *s, bool high, uint32_t now)
{
    uint32_t elapsed = now - s->since;
    if (s->confirmed) {
        // A later falling edge cancels any pending cut while the button is held.
        if (!high)
            *s = (PowerSignal){.since = now};
        return;
    }
    switch (s->phase) {
    case 0:
        if (high)
            s->since = now;
        else if (elapsed >= 250)
            s->phase = 1;
        break;
    case 1:
        if (high)
            *s = (PowerSignal){.since = now, .phase = 2};
        break;
    case 2:
        if (!high)
            *s = (PowerSignal){.since = now, .phase = elapsed >= 75 && elapsed <= 145 ? 3 : 0};
        else if (elapsed > 145)
            *s = (PowerSignal){.since = now};
        break;
    case 3:
        if (high)
            *s = (PowerSignal){.since = now, .phase = elapsed >= 75 && elapsed <= 145 ? 4 : 0};
        else if (elapsed > 145)
            *s = (PowerSignal){.since = now};
        break;
    case 4:
        if (!high)
            *s = (PowerSignal){.since = now};
        else if (elapsed >= 160)
            s->confirmed = true;
        break;
    }
}

bool power_cut(const PowerSignal *s, bool button_released)
{
    return s->confirmed && button_released;
}

int input_rotate(Input *input, uint8_t ab)
{
    static const int8_t step[16] = {0, 1, -1, 0, -1, 0, 0, 1, 1, 0, 0, -1, 0, -1, 1, 0};
    uint8_t previous = input->previous_ab;
    input->previous_ab = ab;
    if ((previous ^ ab) == 3)
        input->quadrature = 0;
    else
        input->quadrature += step[previous * 4 + ab];
    if (input->quadrature > -4 && input->quadrature < 4)
        return 0;
    int direction = input->quadrature > 0 ? 1 : -1;
    input->quadrature = 0;
    ++input->turns;
    return direction;
}

int input_button(Input *input, bool raw, uint32_t now)
{
    if (raw != input->raw) {
        input->raw = raw;
        input->transition = now;
    }
    if (now - input->transition >= 30 && (raw != input->stable || !input->armed)) {
        input->stable = raw;
        if (!input->armed) {
            input->armed = !raw;
            return NO_GESTURE;
        }
        if (raw) {
            input->pressed = now;
            input->long_sent = false;
            ++input->pushes;
        } else if (!input->long_sent) {
            input->released = now;
            if (input->clicks < 3)
                ++input->clicks;
        }
    }
    if (input->armed && input->stable && !input->long_sent && now - input->pressed >= 900) {
        input->long_sent = true;
        input->clicks = 0;
        return LONG_PRESS;
    }
    if (!input->stable && !input->raw && input->clicks && now - input->released >= 280) {
        int event = input->clicks == 1 ? SHORT_PRESS : input->clicks == 2 ? DOUBLE_PRESS : MULTI_PRESS;
        input->clicks = 0;
        return event;
    }
    return NO_GESTURE;
}

unsigned fan_update(Fan *f, const Settings *s, int temp, uint32_t now)
{
    if (s->mode != f->mode || !f->demand || temp > f->reference ||
        temp <= f->reference - s->hysteresis)
        f->reference = temp;
    unsigned demand = 100;
    if (temp >= 0 && temp < s->high_temp && s->mode != FAN_FULL) {
        if (s->mode == FAN_MANUAL)
            demand = s->duty;
        else if (f->reference >= s->high_temp)
            demand = 100;
        else if (f->reference <= s->low_temp)
            demand = s->mode == FAN_QUIET ? 0 : s->min_duty;
        else {
            unsigned maximum = s->mode == FAN_QUIET ? (s->min_duty > 60 ? s->min_duty : 60) : 100;
            demand = s->min_duty + (maximum - s->min_duty) *
                (unsigned)(f->reference - s->low_temp) / (s->high_temp - s->low_temp);
        }
        if (demand && demand < s->min_duty)
            demand = s->min_duty;
    }
    if (demand && !f->demand)
        f->start = now;
    f->demand = demand;
    f->mode = s->mode;
    return demand && now - f->start < 650 ? 100 : demand;
}

bool battery_shutdown_due(BatteryGuard *g, bool valid, unsigned centipercent,
                          unsigned critical, bool available, uint32_t now)
{
    if (!valid || centipercent > critical * 100) {
        *g = (BatteryGuard){0};
        return false;
    }
    if (!g->critical) {
        g->critical = true;
        g->since = now;
    }
    if (!available || now - g->since < 10000 || (g->requested && now - g->last_request < 60000))
        return false;
    g->requested = true;
    g->last_request = now;
    return true;
}
