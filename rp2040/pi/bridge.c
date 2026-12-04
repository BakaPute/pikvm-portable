#include "telemetry.h"

#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

enum { PEER_TIMEOUT = 3500, CONFIG_LINE = 160 };
static volatile sig_atomic_t stopped;
static const char *runtime = "/run/pikvm-rp2040";

typedef struct {
    uint32_t session, peer, seen, hardware_at, sequence, last_request, config_id, config_at;
    uint8_t last_action, last_result, config_result, config_tries;
    char fw_version[17], config_token[33];
    unsigned errors, reconnects;
    bool bench, simulate, queued, config_pending, hardware_valid, responding;
    pid_t action_pid;
    Decoder decoder;
    Message hardware, reply;
    uint8_t config[CONFIG_CHANGE_SIZE];
    uint8_t request_action;
    uint32_t request_id, action_peer;
    char tx[WIRE_LINE * 5];
    size_t tx_size, tx_offset;
} Bridge;

static void stop(int unused)
{
    (void)unused;
    stopped = 1;
}

static uint32_t milliseconds(void)
{
    struct timespec time;
    clock_gettime(CLOCK_MONOTONIC, &time);
    return (uint32_t)(time.tv_sec * 1000ull + time.tv_nsec / 1000000);
}

static int serial_open(const char *device)
{
    int fd = open(device, O_RDWR | O_NONBLOCK | O_CLOEXEC | O_NOCTTY);
    if (fd < 0)
        return -1;
    struct termios options;
    if (tcgetattr(fd, &options) == 0) {
        cfmakeraw(&options);
        options.c_cflag &= ~(CRTSCTS | CSTOPB | PARENB);
        options.c_cflag |= CLOCAL | CREAD;
        cfsetspeed(&options, B115200);
        if (tcsetattr(fd, TCSAFLUSH, &options) == 0)
            return fd;
    }
    close(fd);
    return -1;
}

static bool enqueue(Bridge *b, const Message *m)
{
    if (b->tx_offset == b->tx_size)
        b->tx_offset = b->tx_size = 0;
    if (sizeof(b->tx) - b->tx_size < WIRE_LINE)
        return false;
    b->tx_size += wire_encode(m, b->tx + b->tx_size);
    return true;
}

static bool flush(Bridge *b, int fd)
{
    if (b->tx_offset == b->tx_size)
        return true;
    ssize_t count = write(fd, b->tx + b->tx_offset, b->tx_size - b->tx_offset);
    if (count > 0) {
        b->tx_offset += count;
        return true;
    }
    return count < 0 && (errno == EAGAIN || errno == EINTR);
}

static bool linked(const Bridge *b, uint32_t now)
{
    return b->peer && now - b->seen < PEER_TIMEOUT;
}

static void acknowledge(Bridge *b, uint32_t id, uint8_t action, uint8_t code)
{
    b->reply = (Message){.kind = ACK, .session = b->session, .id = id, .size = 6};
    put32(b->reply.data, b->peer);
    b->reply.data[4] = action;
    b->reply.data[5] = code;
    b->responding = true;
}

static void receive(Bridge *b, const Message *m, uint32_t now)
{
    if (m->kind == MCU_HELLO && m->size > 1 && m->size <= sizeof(b->fw_version) && m->data[0] <= 1) {
        size_t length = m->size - 1;
        for (size_t i = 1; i < m->size; ++i)
            if ((m->data[i] < '0' || m->data[i] > '9') && m->data[i] != '.')
                return;
        if (b->peer != m->session) {
            b->last_request = 0;
            b->hardware_valid = false;
            b->config_pending = false;
            b->config_result = STALE;
            b->queued = false;
            b->responding = false;
            b->peer = m->session;
        }
        b->bench = m->data[0];
        memcpy(b->fw_version, m->data + 1, length);
        b->fw_version[length] = 0;
        b->seen = now;
        Message hello = {.kind = PI_HELLO, .session = b->session, .size = 17};
        put32(hello.data, b->peer);
        memcpy(hello.data + 4, "0.2.0-rc.13.2", 13);
        enqueue(b, &hello);
        return;
    }
    if (!linked(b, now) || m->session != b->peer)
        return;
    if (m->kind == HARDWARE && m->size == HARDWARE_SIZE) {
        Settings settings;
        if (m->data[4] > 100 || !settings_decode(&settings, m->data + 19))
            return;
        b->hardware = *m;
        b->hardware_valid = true;
        b->hardware_at = now;
    } else if (m->kind == ACK && m->size == 6 && get32(m->data) == b->session &&
               m->data[4] == APPLY_SETTINGS && b->config_pending && m->id == b->config_id &&
               m->data[5] <= STALE) {
        b->config_pending = false;
        b->config_result = m->data[5];
    } else if (m->kind == REQUEST && m->size == 5 && m->id && get32(m->data) == b->session) {
        uint8_t action = m->data[4];
        if (m->id == b->last_request && action == b->last_action) {
            if (b->action_pid <= 0)
                acknowledge(b, m->id, action, b->last_result);
        } else if (b->last_request && !newer(m->id, b->last_request))
            acknowledge(b, m->id, action, STALE);
        else if (!b->queued && b->action_pid <= 0) {
            b->queued = true;
            b->request_action = action;
            b->request_id = m->id;
        }
    }
}

static uint8_t run_action(Bridge *b, uint8_t action)
{
    if (action != POWER_OFF && action != REBOOT)
        return INVALID;
    if (b->simulate) {
        fprintf(stderr, "Simulation: %s\n", action == POWER_OFF ? "poweroff" : "reboot");
        return ACCEPTED;
    }
    if (b->bench || b->action_pid || !hold_storage())
        return REFUSED;
    pid_t child = fork();
    if (child == 0) {
        execl("/usr/bin/systemctl", "systemctl", "--no-block",
              action == POWER_OFF ? "poweroff" : "reboot", (char *)NULL);
        _exit(127);
    }
    if (child < 0) {
        release_storage();
        return REFUSED;
    }
    b->action_pid = child;
    return ACCEPTED;
}

static void reap_action(Bridge *b)
{
    if (b->action_pid <= 0)
        return;
    int status;
    if (waitpid(b->action_pid, &status, WNOHANG) == b->action_pid) {
        b->action_pid = -1;
        if (!WIFEXITED(status) || WEXITSTATUS(status)) {
            fprintf(stderr, "systemctl a refusé la transition\n");
            release_storage();
            b->action_pid = 0;
            b->last_result = REFUSED;
        }
        if (b->action_peer == b->peer)
            acknowledge(b, b->last_request, b->last_action, b->last_result);
    }
}

static void command(Bridge *b, uint32_t now)
{
    char path[512], line[CONFIG_LINE];
    snprintf(path, sizeof(path), "%s/command", runtime);
    FILE *file = fopen(path, "re");
    if (!file)
        return;
    struct stat metadata;
    time_t wall = time(NULL);
    bool complete = fstat(fileno(file), &metadata) == 0 && wall >= metadata.st_mtime &&
        wall - metadata.st_mtime < 5 &&
        fgets(line, sizeof(line), file) && strchr(line, '\n') && fgetc(file) == EOF;
    fclose(file);
    char token[33];
    unsigned peer;
    int length = 0;
    if (!complete || sscanf(line, "%32[0-9a-f] %10u%n", token, &peer, &length) != 2 ||
        strlen(token) != 32 || strcmp(b->config_token, token) == 0)
        return;
    memcpy(b->config_token, token, sizeof(token));
    b->config_pending = false;
    b->config_result = INVALID;
    uint8_t bytes[CONFIG_CHANGE_SIZE];
    const char *cursor = line + length;
    for (unsigned i = 0; i < CONFIG_CHANGE_SIZE; ++i) {
        char *end;
        if (*cursor++ != ' ' || *cursor < '0' || *cursor > '9')
            return;
        unsigned long value = strtoul(cursor, &end, 10);
        if (value > 255)
            return;
        bytes[i] = value;
        cursor = end;
    }
    Settings settings;
    if (*cursor != '\n' || !settings_decode(&settings, bytes) || !settings_decode(&settings, bytes + CONFIG_SIZE))
        return;
    if (!linked(b, now) || peer != b->peer) {
        b->config_result = STALE;
        return;
    }
    memcpy(b->config, bytes, sizeof(bytes));
    b->config_pending = true;
    b->config_id = ++b->sequence;
    b->config_at = now - 650;
    b->config_tries = 0;
}

static void publish(const Bridge *b, bool connected, uint32_t now)
{
    char path[512], temp[512];
    snprintf(path, sizeof(path), "%s/status.json", runtime);
    snprintf(temp, sizeof(temp), "%s/.status.tmp", runtime);
    int fd = open(temp, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (fd < 0)
        return;
    FILE *file = fdopen(fd, "w");
    if (!file) {
        close(fd);
        return;
    }
    const uint8_t *d = b->hardware.data;
    bool fresh = connected && b->hardware_valid && now - b->hardware_at < PEER_TIMEOUT;
    fprintf(file, "{\"connected\":%s,\"hardware_fresh\":%s,\"session\":%u,\"protocol\":%d,"
            "\"firmware\":\"%s\",\"bench\":%s,\"pi_errors\":%u,\"reopens\":%u,"
            "\"command\":\"%s\",\"command_result\":%d,\"monotonic_ms\":%u",
            connected ? "true" : "false", fresh ? "true" : "false", b->peer, WIRE_VERSION, b->fw_version,
            b->bench ? "true" : "false", b->errors + b->decoder.errors, b->reconnects,
            b->config_token, b->config_pending ? -1 : b->config_result, now);
    if (fresh) {
        fprintf(file, ",\"millivolts\":%u,\"centipercent\":%u,\"pwm\":%u,\"flags\":%u,"
                "\"page\":%u,\"presses\":%u,\"turns\":%u,\"mcu_errors\":%u,\"settings\":[",
                get16(d), get16(d + 2), d[4], d[5], d[6], get32(d + 7), get32(d + 11), get32(d + 15));
        for (unsigned i = 0; i < CONFIG_SIZE; ++i)
            fprintf(file, "%s%u", i ? "," : "", d[19 + i]);
        fputc(']', file);
    }
    fputs("}\n", file);
    bool valid = !ferror(file);
    if (fclose(file) == 0 && valid)
        rename(temp, path);
}

int main(int argc, char **argv)
{
    if (argc != 1 && argc != 2 && !(argc == 4 && strcmp(argv[1], "--simulate") == 0)) {
        fprintf(stderr, "Usage: %s [serial-device | --simulate serial-device runtime-directory]\n", argv[0]);
        return 2;
    }
    Bridge b = {.simulate = argc == 4, .config_result = STALE};
    const char *device = b.simulate ? argv[2] : argc == 2 ? argv[1] : "/dev/serial0";
    if (b.simulate)
        runtime = argv[3];
    if (getrandom(&b.session, sizeof(b.session), 0) != sizeof(b.session))
        return 1;
    b.session |= 1;
    signal(SIGTERM, stop);
    signal(SIGINT, stop);
    int fd = -1;
    uint32_t now = milliseconds(), reopened = now - 1000, update = now - 1000;
    uint32_t snapshot = now - 500;
    unsigned tick = 0;
    while (!stopped) {
        now = milliseconds();
        if (fd < 0 && now - reopened >= 1000) {
            reopened = now;
            fd = serial_open(device);
            if (fd >= 0)
                ++b.reconnects;
        }
        struct pollfd serial = {.fd = fd, .events = POLLIN | (b.tx_size > b.tx_offset ? POLLOUT : 0)};
        poll(&serial, 1, 50);
        now = milliseconds();
        if (fd >= 0 && (serial.revents & POLLIN)) {
            uint8_t bytes[512];
            ssize_t count = read(fd, bytes, sizeof(bytes));
            for (ssize_t i = 0; i < count; ++i) {
                Message msg;
                if (wire_feed(&b.decoder, bytes[i], &msg))
                    receive(&b, &msg, now);
            }
        }
        if (fd >= 0 && (serial.revents & (POLLERR | POLLHUP | POLLNVAL) || !flush(&b, fd))) {
            close(fd);
            fd = -1;
            b.tx_size = b.tx_offset = 0;
            b.errors += b.decoder.errors;
            b.decoder = (Decoder){0};
            b.seen = now - PEER_TIMEOUT;
        }
        reap_action(&b);
        bool connected = fd >= 0 && linked(&b, now);
        if (b.responding && connected && enqueue(&b, &b.reply))
            b.responding = false;
        if (b.queued && !b.responding) {
            b.queued = false;
            if (connected) {
                b.last_request = b.request_id;
                b.last_action = b.request_action;
                b.action_peer = b.peer;
                b.last_result = run_action(&b, b.last_action);
                if (b.action_pid <= 0)
                    acknowledge(&b, b.last_request, b.last_action, b.last_result);
            }
        }
        if (now - snapshot >= 500) {
            snapshot = now;
            command(&b, now);
            publish(&b, connected, now);
        }
        if (b.config_pending && now - b.config_at >= 650) {
            if (!connected || b.config_tries == 5) {
                b.config_pending = false;
                b.config_result = STALE;
            } else {
                Message settings = {.kind = SETTINGS, .session = b.session, .id = b.config_id,
                                    .size = 4 + CONFIG_CHANGE_SIZE};
                put32(settings.data, b.peer);
                memcpy(settings.data + 4, b.config, CONFIG_CHANGE_SIZE);
                if (enqueue(&b, &settings)) {
                    b.config_at = now;
                    ++b.config_tries;
                }
            }
        }
        if (connected && now - update >= 1000) {
            update = now;
            Message msg = {.session = b.session};
            telemetry_system(&msg, !b.bench && !b.action_pid);
            if (b.simulate)
                msg.data[16] = 3;
            enqueue(&b, &msg);
            msg = (Message){.session = b.session};
            if (++tick % 2)
                telemetry_network(&msg);
            else
                telemetry_storage(&msg);
            enqueue(&b, &msg);
        }
    }
    if (fd >= 0)
        close(fd);
    release_storage();
    publish(&b, false, milliseconds());
    return 0;
}
