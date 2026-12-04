#ifndef PORTABLE_WIRE_H
#define PORTABLE_WIRE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { WIRE_VERSION = 1, WIRE_BODY = 224, WIRE_LINE = 2 * (WIRE_BODY + 12) + 1 };
enum { PI_HELLO = 1, MCU_HELLO, SYSTEM, HARDWARE, REQUEST, ACK, SETTINGS, NETWORK, STORAGE };
enum { POWER_OFF = 1, REBOOT, APPLY_SETTINGS };
enum { ACCEPTED, REFUSED, INVALID, STALE };

typedef struct {
    uint8_t kind;
    uint32_t session;
    uint32_t id;
    uint8_t size;
    uint8_t data[WIRE_BODY];
} Message;

typedef struct {
    char line[WIRE_LINE];
    size_t used;
    bool discard;
    unsigned errors;
} Decoder;

uint16_t wire_crc(const void *data, size_t size);
size_t wire_encode(const Message *msg, char output[WIRE_LINE]);
bool wire_feed(Decoder *decoder, uint8_t byte, Message *msg);
void put16(uint8_t *p, uint16_t n);
void put32(uint8_t *p, uint32_t n);
uint16_t get16(const uint8_t *p);
uint32_t get32(const uint8_t *p);
bool newer(uint32_t sequence, uint32_t previous);

#endif
