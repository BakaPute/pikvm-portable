#include "wire.h"

uint16_t wire_crc(const void *data, size_t size)
{
    const uint8_t *bytes = data;
    uint16_t crc = 0xffff;
    while (size--) {
        crc ^= (uint16_t)*bytes++ << 8;
        for (int bit = 0; bit < 8; ++bit)
            crc = (uint16_t)((crc << 1) ^ ((crc & 0x8000) ? 0x1021 : 0));
    }
    return crc;
}

void put16(uint8_t *p, uint16_t n) { p[0] = n; p[1] = n >> 8; }
void put32(uint8_t *p, uint32_t n) { put16(p, n); put16(p + 2, n >> 16); }
uint16_t get16(const uint8_t *p) { return p[0] | (uint16_t)p[1] << 8; }
uint32_t get32(const uint8_t *p) { return get16(p) | (uint32_t)get16(p + 2) << 16; }

bool newer(uint32_t sequence, uint32_t previous)
{
    uint32_t delta = sequence - previous;
    return delta && delta < 0x80000000u;
}

size_t wire_encode(const Message *msg, char output[WIRE_LINE])
{
    static const char hex[] = "0123456789ABCDEF";
    if (msg->size > WIRE_BODY || !msg->session)
        return 0;
    uint8_t raw[WIRE_BODY + 12] = {WIRE_VERSION, msg->kind};
    put32(raw + 2, msg->session);
    put32(raw + 6, msg->id);
    for (unsigned i = 0; i < msg->size; ++i)
        raw[10 + i] = msg->data[i];
    put16(raw + 10 + msg->size, wire_crc(raw, 10 + msg->size));
    size_t size = 0;
    for (unsigned i = 0; i < 12u + msg->size; ++i) {
        output[size++] = hex[raw[i] >> 4];
        output[size++] = hex[raw[i] & 15];
    }
    output[size++] = '\n';
    return size;
}

static int digit(char c)
{
    if (c >= '0' && c <= '9')
        return c - '0';
    if (c >= 'A' && c <= 'F')
        return c - 'A' + 10;
    return -1;
}

static bool decode(const char *line, size_t size, Message *msg)
{
    uint8_t raw[WIRE_BODY + 12];
    if (size % 2 || size < 24 || size / 2 > sizeof(raw))
        return false;
    for (size_t i = 0; i < size / 2; ++i)
        raw[i] = (uint8_t)(digit(line[i * 2]) * 16 + digit(line[i * 2 + 1]));
    size_t body = size / 2 - 12;
    if (raw[0] != WIRE_VERSION || !get32(raw + 2) ||
        wire_crc(raw, body + 10) != get16(raw + 10 + body))
        return false;
    msg->kind = raw[1];
    msg->session = get32(raw + 2);
    msg->id = get32(raw + 6);
    msg->size = (uint8_t)body;
    for (size_t i = 0; i < body; ++i)
        msg->data[i] = raw[10 + i];
    return true;
}

bool wire_feed(Decoder *decoder, uint8_t byte, Message *msg)
{
    if (byte == '\n') {
        bool valid = !decoder->discard && decode(decoder->line, decoder->used, msg);
        decoder->errors += !valid && (decoder->discard || decoder->used);
        decoder->used = 0;
        decoder->discard = false;
        return valid;
    }
    if (!decoder->discard) {
        if (digit((char)byte) < 0 || decoder->used == sizeof(decoder->line))
            decoder->discard = true;
        else
            decoder->line[decoder->used++] = (char)byte;
    }
    return false;
}
