#include "board.h"

#include <stdio.h>
#include <string.h>

#ifndef PORTABLE_BENCH
#define PORTABLE_BENCH 0
#endif

static const uint8_t font[][10] = {
#include "font.inc"
};
static uint8_t image[1024], last[1024];
static unsigned offset;
static uint8_t brightness, applied;
static bool online, redraw;
static uint32_t retry;

bool screen_online(void) { return online; }

static void pixel(int x, int y)
{
    if (x >= 0 && x < 128 && y >= 0 && y < 64)
        image[x + (y / 8) * 128] |= 1u << (y % 8);
}

static void box(int x, int y, int width, int height)
{
    for (int dy = 0; dy < height; ++dy)
        for (int dx = 0; dx < width; ++dx)
            pixel(x + dx, y + dy);
}

static void logo(int x, int y)
{
    // Monochrome rendition of the Portable OS "P." mark.
    static const uint16_t rows[] = {
        0x3ffc, 0x6006, 0x4002, 0x43f2, 0x47f2, 0x4612, 0x4612, 0x47f2,
        0x43f2, 0x4032, 0x5032, 0x5032, 0x4002, 0x6006, 0x3ffc,
    };
    for (unsigned row = 0; row < sizeof(rows) / sizeof(*rows); ++row)
        for (int col = 0; col < 16; ++col)
            if (rows[row] & (1u << col))
                pixel(x + col, y + row);
}

static unsigned codepoint(const unsigned char **next)
{
    const unsigned char *p = *next;
    unsigned code = *p++;
    if (code >= 0xc2 && code <= 0xc3 && (*p & 0xc0) == 0x80)
        code = ((code & 3) << 6) | (*p++ & 63);
    else if (code >= 128) {
        int extra = code >= 0xf0 ? 3 : code >= 0xe0 ? 2 : 1;
        while (extra-- && (*p & 0xc0) == 0x80)
            ++p;
        code = '?';
    }
    *next = p;
    return code < 32 ? '?' : code;
}

static void text(int x, int y, const char *value)
{
    const unsigned char *p = (const unsigned char *)value;
    while (*p && x <= 122) {
        unsigned code = codepoint(&p);
        for (int row = 0; row < 10; ++row)
            for (int col = 0; col < 6; ++col)
                if (font[code - 32][row] & (1u << col))
                    pixel(x + col, y + row);
        x += 6;
    }
}

static void heading(const char *title, const Settings *s, uint32_t now)
{
    text(2, 1, title);
    box(0, 13, 128, s->profile ? 2 : 1);
    box(123 - (now / 180 % 4) * 3, 10, 2, 2);
}

static const char *const pages[] = {"Réseau", "Système", "Batterie", "USB / ISO",
                                    "Ventilation", "Écran OLED", "Alimentation"};
static const char *const modes[] = {"Automatique", "Manuel", "Silencieux", "Pleine vitesse"};

void screen_render(const Display *v, const Settings *s, uint32_t now)
{
    char line[64];
    if (offset)
        return;
    brightness = s->brightness;
    memset(image, 0, sizeof(image));
    if (v->shutting_down || (!v->connected && (!PORTABLE_BENCH || now < 2000))) {
        heading("PiKVM Portable", s, now);
        logo(10, 23);
        text(32, 25, v->shutting_down ? "Arrêt en cours" : v->ever_connected ? "Liaison perdue" : "Démarrage Linux");
        text(8, 49, v->shutting_down ? "Attente du signal" : "Attente UART");
        return;
    }
    if (v->notice) {
        heading("PiKVM Portable", s, now);
        text(2, 29, v->notice);
        return;
    }
    switch (v->page) {
    case HOME:
        heading("PiKVM Portable", s, now);
        text(2, 18, v->network[0][0] ? v->network[0] :
             PORTABLE_BENCH && !v->connected ? "Banc / UART absent" : "Adresse indisponible");
        if (v->battery.valid)
            snprintf(line, sizeof(line), "%s %u %%", v->battery.centipercent <= s->warning * 100 ?
                     "Batterie faible" : "Batterie", v->battery.centipercent / 100);
        else
            snprintf(line, sizeof(line), "Batterie --");
        text(2, 33, line);
        snprintf(line, sizeof(line), "Allumé %lu s", (unsigned long)(now / 1000));
        text(2, 48, line);
        break;
    case NETWORK_PAGE:
        heading("Réseau", s, now);
        for (int i = 0; i < 3; ++i)
            text(2, 18 + i * 14, v->network[i][0] ? v->network[i] : "--");
        break;
    case SYSTEM_PAGE:
        heading("Système", s, now);
        if (v->system[2] == 255)
            snprintf(line, sizeof(line), "CPU --");
        else
            snprintf(line, sizeof(line), "CPU %u %%", v->system[2]);
        text(2, 18, line);
        if (get16(v->system) == 0xffff)
            text(72, 18, "T. --");
        else {
            snprintf(line, sizeof(line), "T. %u C", get16(v->system) / 10);
            text(72, 18, line);
        }
        snprintf(line, sizeof(line), "RAM %lu/%lu Mio", (unsigned long)(get32(v->system + 3) / 1024),
                 (unsigned long)(get32(v->system + 7) / 1024));
        text(2, 33, line);
        snprintf(line, sizeof(line), "Linux %lu s", (unsigned long)get32(v->system + 11));
        text(2, 48, line);
        break;
    case BATTERY_PAGE:
        heading("Batterie", s, now);
        if (v->battery.valid) {
            snprintf(line, sizeof(line), "%u mV   %u %%", v->battery.millivolts, v->battery.centipercent / 100);
            text(2, 20, line);
            box(2, 35, v->battery.centipercent / 100, 4);
            text(2, 48, v->battery.centipercent <= s->warning * 100 ? "Batterie faible" : "Jauge MAX17048");
        } else {
            text(2, 24, "Jauge indisponible");
        }
        break;
    case STORAGE_PAGE:
        heading("USB / ISO", s, now);
        text(2, 18, v->storage[0]);
        text(2, 33, v->storage[1]);
        text(2, 48, v->system[15] & 8 ? "HDMI actif" : v->system[15] & 16 ? "HDMI sans signal" : "HDMI inconnu");
        break;
    case MENU:
        heading("Menu", s, now);
        for (int i = 0; i < 3; ++i) {
            int entry = (v->selection + i + 6) % 7;
            text(2, 18 + i * 14, i == 1 ? ">" : " ");
            text(12, 18 + i * 14, pages[entry]);
        }
        break;
    case FAN_PAGE:
        heading("Ventilation", s, now);
        if (v->edit_duty) {
            snprintf(line, sizeof(line), "Manuel : %d %%", v->choice);
            text(2, 20, line);
        } else {
            text(2, 20, modes[v->choice]);
        }
        snprintf(line, sizeof(line), "PWM actuel %u %%", v->pwm);
        text(2, 34, line);
        text(2, 48, v->edit_duty ? "Appui pour valider" : "Double : PWM manuel");
        break;
    case OLED_PAGE:
        heading("Écran OLED", s, now);
        snprintf(line, sizeof(line), "Luminosité %d", v->choice);
        text(2, 20, line);
        text(2, 34, s->profile ? "Profil lisible" : "Profil compact");
        text(2, 48, "Double : profil");
        break;
    case POWER_PAGE:
        heading("Alimentation", s, now);
        text(2, 20, v->choice ? "Redémarrer Linux" : "Éteindre le Pi");
        text(2, 34, v->system[16] & (1u << v->choice) ? "Maintenir pour agir" : "Action indisponible");
        text(2, 48, "Appui court : retour");
        break;
    }
}

void screen_step(uint32_t now)
{
    if (!online) {
        if ((int32_t)(now - retry) < 0)
            return;
        const uint8_t init[] = {0, 0xae, 0xd5, 0x80, 0xa8, 63, 0xd3, 0, 0x40, 0x8d,
                                0x14, 0x20, 0x02, 0xa1, 0xc8, 0xda, 0x12, 0xa4, 0xa6, 0xaf};
        online = oled_write(init, sizeof(init));
        retry = now + 1000;
        offset = 0;
        redraw = true;
        applied = 0;
        return;
    }
    if (applied != brightness) {
        uint8_t contrast[] = {0, 0x81, brightness};
        online = oled_write(contrast, sizeof(contrast));
        applied = brightness;
        return;
    }
    unsigned column = offset % 128;
    if (redraw || memcmp(last + offset, image + offset, 16)) {
        uint8_t address[] = {0, 0xb0 | offset / 128, column & 15, 0x10 | column / 16};
        uint8_t data[17] = {0x40};
        memcpy(data + 1, image + offset, 16);
        online = oled_write(address, sizeof(address)) && oled_write(data, sizeof(data));
        if (online)
            memcpy(last + offset, image + offset, 16);
    }
    offset += 16;
    if (offset == sizeof(image)) {
        offset = 0;
        redraw = false;
    }
}
