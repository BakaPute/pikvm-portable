#include "board.h"

#include <string.h>

#include "hardware/uart.h"
#include "pico/rand.h"
#include "pico/stdlib.h"

#ifndef PORTABLE_BENCH
#define PORTABLE_BENCH 0
#endif

typedef struct {
    Display view;
    Settings settings;
    Input input;
    PowerSignal power;
    Serial serial;
    Fan fan;
    BatteryGuard battery_guard;
    Message reply;
    uint32_t session, peer, seen, telemetry, last_system;
    uint32_t request_id, request_at, notice_at, save_at, changed_at;
    uint32_t applied_id;
    uint8_t applied_result, request, retries;
    bool reply_pending, dirty, request_pending;
} Controller;

static void notice(Controller *c, const char *text, uint32_t now)
{
    c->view.notice = text;
    c->notice_at = now;
}

static void request(Controller *c, uint8_t action, uint32_t now)
{
    if (c->view.shutting_down || c->request_pending)
        return;
    if (!c->view.connected || !(c->view.system[16] & (1u << (action - 1)))) {
        notice(c, "Action indisponible", now);
        return;
    }
    c->request = action;
    c->request_pending = true;
    c->request_at = now - 650;
    c->retries = 0;
    if (!++c->request_id)
        ++c->request_id;
}

static void changed(Controller *c, uint32_t now)
{
    c->dirty = true;
    c->changed_at = now;
}

static void use_input(Controller *c, int turn, int gesture, uint32_t now)
{
    Display *v = &c->view;
    if (v->shutting_down || (!v->connected && !PORTABLE_BENCH))
        return;
    if (turn) {
        if (v->page == MENU)
            v->selection = (v->selection + turn + 7) % 7;
        else if (v->page == FAN_PAGE) {
            if (v->edit_duty) {
                int duty = v->choice + turn * 5;
                v->choice = duty < 0 ? 0 : duty > 100 ? 100 : duty;
            } else {
                v->choice = (v->choice + turn + 4) % 4;
            }
        }
        else if (v->page == OLED_PAGE) {
            int level = v->choice + turn * 12;
            v->choice = level < 1 ? 1 : level > 255 ? 255 : level;
        } else if (v->page == POWER_PAGE)
            v->choice ^= 1;
        else
            v->page = (v->page + turn + 5) % 5;
    }
    if (gesture == MULTI_PRESS) {
        v->page = HOME;
    } else if (gesture == LONG_PRESS) {
        if (v->page == POWER_PAGE)
            request(c, v->choice ? REBOOT : POWER_OFF, now);
        else {
            v->page = POWER_PAGE;
            v->choice = 0;
        }
    } else if (gesture == DOUBLE_PRESS && v->page == FAN_PAGE) {
        v->edit_duty = !v->edit_duty;
        v->choice = v->edit_duty ? c->settings.duty : c->settings.mode;
    } else if (gesture == DOUBLE_PRESS && v->page == OLED_PAGE) {
        c->settings.profile ^= 1;
        changed(c, now);
    } else if (gesture == DOUBLE_PRESS) {
        v->page = v->page == MENU ? HOME : MENU;
    } else if (gesture == SHORT_PRESS) {
        if (v->page == MENU) {
            static const int entries[] = {NETWORK_PAGE, SYSTEM_PAGE, BATTERY_PAGE, STORAGE_PAGE,
                                          FAN_PAGE, OLED_PAGE, POWER_PAGE};
            v->page = entries[v->selection];
            v->edit_duty = false;
            v->choice = v->page == FAN_PAGE ? c->settings.mode :
                        v->page == OLED_PAGE ? c->settings.brightness : 0;
        } else if (v->page == FAN_PAGE || v->page == OLED_PAGE) {
            if (v->page == FAN_PAGE) {
                if (v->edit_duty) {
                    c->settings.mode = FAN_MANUAL;
                    c->settings.duty = v->choice;
                } else {
                    c->settings.mode = v->choice;
                }
            } else {
                c->settings.brightness = v->choice;
            }
            changed(c, now);
            v->page = MENU;
        } else {
            v->page = MENU;
        }
    }
}

static bool read_strings(unsigned width, unsigned count, char dest[count][width], const Message *m)
{
    unsigned offset = 0;
    for (unsigned i = 0; i < count; ++i) {
        if (offset >= m->size)
            return false;
        unsigned size = m->data[offset++];
        if (size >= width || offset + size > m->size || memchr(m->data + offset, 0, size))
            return false;
        offset += size;
    }
    if (offset != m->size)
        return false;
    offset = 0;
    for (unsigned i = 0; i < count; ++i) {
        unsigned size = m->data[offset++];
        memcpy(dest[i], m->data + offset, size);
        dest[i][size] = 0;
        offset += size;
    }
    return true;
}

static void receive(Controller *c, const Message *m, uint32_t now)
{
    if (m->kind == PI_HELLO && m->size >= 5 && get32(m->data) == c->session) {
        if (c->peer != m->session) {
            c->peer = m->session;
            c->applied_id = 0;
            c->request_pending = false;
            c->last_system = now - 10000;
            memset(c->view.network, 0, sizeof(c->view.network));
            memset(c->view.storage, 0, sizeof(c->view.storage));
            c->view.system[16] = 0;
        }
        c->seen = now;
        return;
    }
    if (!c->peer || m->session != c->peer || now - c->seen >= 3500)
        return;
    if (m->kind == SYSTEM && m->size == SYSTEM_SIZE) {
        memcpy(c->view.system, m->data, SYSTEM_SIZE);
        c->last_system = now;
    } else if (m->kind == NETWORK) {
        read_strings(sizeof(c->view.network[0]), 3, c->view.network, m);
    } else if (m->kind == STORAGE) {
        read_strings(sizeof(c->view.storage[0]), 2, c->view.storage, m);
    } else if (m->kind == ACK && m->size == 6 && get32(m->data) == c->session &&
               c->request_pending && m->id == c->request_id && m->data[4] == c->request) {
        c->request_pending = false;
        if (m->data[5] == ACCEPTED) {
            if (c->request == POWER_OFF)
                c->view.shutting_down = true;
            else
                notice(c, "Redémarrage demandé", now);
        } else {
            notice(c, "Action refusée", now);
        }
    } else if (m->kind == SETTINGS && m->size == 4 + CONFIG_CHANGE_SIZE && get32(m->data) == c->session && m->id) {
        uint8_t result = STALE;
        if (m->id == c->applied_id) {
            result = c->applied_result;
        } else if (!c->applied_id || newer(m->id, c->applied_id)) {
            Settings next;
            uint8_t current[CONFIG_SIZE];
            settings_encode(&c->settings, current);
            if (memcmp(current, m->data + 4, CONFIG_SIZE))
                result = STALE;
            else if (!settings_decode(&next, m->data + 4 + CONFIG_SIZE))
                result = INVALID;
            else {
                c->settings = next;
                changed(c, now);
                result = ACCEPTED;
            }
            c->applied_id = m->id;
            c->applied_result = result;
        }
        c->reply = (Message){.kind = ACK, .session = c->session, .id = m->id, .size = 6};
        put32(c->reply.data, m->session);
        c->reply.data[4] = APPLY_SETTINGS;
        c->reply.data[5] = result;
        c->reply_pending = true;
    }
}

static void communicate(Controller *c, uint32_t now)
{
    Message msg;
    for (int i = 0; i < 96 && uart_is_readable(uart0); ++i) {
        if (wire_feed(&c->serial.rx, uart_getc(uart0), &msg))
            receive(c, &msg, now);
    }
    c->view.connected = c->peer && now - c->seen < 3500 && now - c->last_system < 3500;
    c->view.ever_connected |= c->view.connected;
    serial_flush(&c->serial);
    if (c->reply_pending && serial_send(&c->serial, &c->reply))
        c->reply_pending = false;
    if (c->request_pending && now - c->request_at >= 650) {
        if (c->retries == 5) {
            c->request_pending = false;
            notice(c, "Pas de réponse", now);
        } else {
            msg = (Message){.kind = REQUEST, .session = c->session, .id = c->request_id, .size = 5};
            put32(msg.data, c->peer);
            msg.data[4] = c->request;
            if (serial_send(&c->serial, &msg)) {
                c->request_at = now;
                ++c->retries;
            }
        }
    }
    if (now - c->telemetry >= 1000) {
        bool hardware = (now / 1000 % 2) && c->peer;
        msg = (Message){.kind = hardware ? HARDWARE : MCU_HELLO, .session = c->session,
                        .size = hardware ? HARDWARE_SIZE : 6};
        if (hardware) {
            put16(msg.data, c->view.battery.millivolts);
            put16(msg.data + 2, c->view.battery.centipercent);
            msg.data[4] = c->view.pwm;
            msg.data[5] = c->view.battery.valid | (screen_online() << 1) | (c->input.stable << 2) |
                          (c->view.shutting_down << 3) | (c->power.confirmed << 4) | (PORTABLE_BENCH << 5) |
                          (c->dirty << 6);
            msg.data[6] = c->view.page;
            put32(msg.data + 7, c->input.pushes);
            put32(msg.data + 11, c->input.turns);
            put32(msg.data + 15, c->serial.rx.errors);
            settings_encode(&c->settings, msg.data + 19);
        } else {
            msg.data[0] = PORTABLE_BENCH;
            memcpy(msg.data + 1, "0.1.0", 5);
        }
        if (serial_send(&c->serial, &msg))
            c->telemetry = now;
    }
    serial_flush(&c->serial);
}

int main(void)
{
    gpio_init(POWER_HOLD);
    gpio_put(POWER_HOLD, true);
    if (!PORTABLE_BENCH)
        gpio_set_dir(POWER_HOLD, GPIO_OUT);
    gpio_init(PI_LIVE);
    gpio_init(BUTTON);
    gpio_init(ENCODER_A);
    gpio_init(ENCODER_B);
    peripherals_init();

    Controller c = {.settings = flash_load(), .session = get_rand_32() | 1,
                    .telemetry = (uint32_t)-1000};
    put16(c.view.system, 0xffff);
    c.view.system[2] = 255;
    c.input.previous_ab = gpio_get(ENCODER_A) * 2 + gpio_get(ENCODER_B);
    uint32_t rendered = (uint32_t)-1000, measured = (uint32_t)-1000;
    unsigned last_pwm = 100;
    for (;;) {
        uint32_t now = to_ms_since_boot(get_absolute_time());
        bool button = gpio_get(BUTTON);
        power_sample(&c.power, gpio_get(PI_LIVE), now);
        int gesture = input_button(&c.input, button, now);
        if (power_cut(&c.power, c.input.armed && !button && !c.input.stable &&
                       now - c.input.transition >= 30)) {
            c.view.shutting_down = true;
            if (!PORTABLE_BENCH)
                gpio_put(POWER_HOLD, false);
        }
        use_input(&c, input_rotate(&c.input, gpio_get(ENCODER_A) * 2 + gpio_get(ENCODER_B)), gesture, now);
        communicate(&c, now);
        if (now - measured >= 1000) {
            measured = now;
            c.view.battery = battery_read();
            bool ready = c.view.connected && (c.view.system[16] & 1) && !c.request_pending && !c.view.shutting_down;
            if (battery_shutdown_due(&c.battery_guard, c.view.battery.valid, c.view.battery.centipercent,
                                     c.settings.critical, ready, now))
                request(&c, POWER_OFF, now);
        }
        uint16_t temperature = get16(c.view.system);
        c.view.pwm = fan_update(&c.fan, &c.settings,
                                c.view.connected && temperature != 0xffff ? temperature / 10 : -1, now);
        if (last_pwm != c.view.pwm) {
            last_pwm = c.view.pwm;
            fan_pwm(last_pwm);
        }
        if (c.view.notice && now - c.notice_at >= 3500)
            c.view.notice = NULL;
        if (now - rendered >= 130) {
            rendered = now;
            screen_render(&c.view, &c.settings, now);
        }
        screen_step(now);
        if (c.dirty && !c.view.shutting_down && !c.request_pending && c.power.phase < 2 &&
            now - c.changed_at >= 2000 && now - c.save_at >= 10000) {
            c.save_at = now;
            c.dirty = !flash_save(&c.settings);
            if (c.dirty)
                notice(&c, "Erreur mémoire", now);
        }
        sleep_ms(1);
    }
}
