/* Run with a native Linux bridge binary. Uses an isolated pseudo-terminal and --simulate. */
#include "control.h"

#undef NDEBUG
#include <assert.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static Decoder decoder;
static pid_t child;
static char runtime[] = "/tmp/rp2040-test.XXXXXX";
static char device[128];

static void cleanup(void)
{
    char file[128];
    if (child > 0) {
        kill(child, SIGTERM);
        waitpid(child, NULL, 0);
    }
    const char *names[] = {"tty", "status.json", ".status.tmp", "command", "actions"};
    for (unsigned i = 0; i < sizeof(names) / sizeof(*names); ++i) {
        snprintf(file, sizeof(file), "%s/%s", runtime, names[i]);
        unlink(file);
    }
    rmdir(runtime);
}

static int pty(void)
{
    int fd = posix_openpt(O_RDWR | O_NOCTTY | O_CLOEXEC);
    assert(fd >= 0 && grantpt(fd) == 0 && unlockpt(fd) == 0);
    char *name = ptsname(fd);
    assert(name && symlink(name, device) == 0);
    decoder = (Decoder){0};
    return fd;
}

static void send(int fd, const Message *m)
{
    char frame[WIRE_LINE];
    size_t count = wire_encode(m, frame);
    assert(count && write(fd, frame, count) == (ssize_t)count);
}

static bool receive(int fd, int kind, Message *m)
{
    struct timespec begin, now;
    clock_gettime(CLOCK_MONOTONIC, &begin);
    do {
        struct pollfd serial = {.fd = fd, .events = POLLIN};
        if (poll(&serial, 1, 50) > 0 && serial.revents & POLLIN) {
            uint8_t byte;
            if (read(fd, &byte, 1) == 1 && wire_feed(&decoder, byte, m) && m->kind == kind)
                return true;
        } else {
            usleep(1000);
        }
        clock_gettime(CLOCK_MONOTONIC, &now);
    } while ((now.tv_sec - begin.tv_sec) * 1000 + (now.tv_nsec - begin.tv_nsec) / 1000000 < 650);
    return false;
}

static uint32_t handshake(int fd, uint32_t peer)
{
    Message hello = {.kind = MCU_HELLO, .session = peer, .size = 6, .data = {1, '0', '.', '1', '.', '0'}};
    for (int attempt = 0; attempt < 5; ++attempt) {
        Message response;
        send(fd, &hello);
        if (receive(fd, PI_HELLO, &response)) {
            assert(get32(response.data) == peer);
            return response.session;
        }
    }
    assert(!"No PI_HELLO");
    return 0;
}

static bool snapshot_contains(const char *text)
{
    char path[128], data[2048];
    snprintf(path, sizeof(path), "%s/status.json", runtime);
    for (int attempt = 0; attempt < 35; ++attempt) {
        FILE *file = fopen(path, "r");
        if (file) {
            bool present = fgets(data, sizeof(data), file) && strstr(data, text);
            fclose(file);
            if (present)
                return true;
        }
        usleep(100000);
    }
    return false;
}

static void report_pss(void)
{
    char path[128], line[128];
    snprintf(path, sizeof(path), "/proc/%ld/smaps_rollup", (long)child);
    FILE *file = fopen(path, "r");
    if (!file)
        return;
    unsigned pss;
    while (fgets(line, sizeof(line), file)) {
        if (sscanf(line, "Pss: %u kB", &pss) == 1) {
            printf("Linux VM bridge PSS (single sample): %u KiB\n", pss);
            break;
        }
    }
    fclose(file);
}

int main(int argc, char **argv)
{
    assert(argc == 2 && mkdtemp(runtime));
    atexit(cleanup);
    snprintf(device, sizeof(device), "%s/tty", runtime);
    int fd = pty();
    child = fork();
    assert(child >= 0);
    char actions[128];
    snprintf(actions, sizeof(actions), "%s/actions", runtime);
    if (!child) {
        int log = open(actions, O_WRONLY | O_CREAT | O_TRUNC, 0600);
        assert(log >= 0 && dup2(log, STDERR_FILENO) >= 0);
        close(log);
        execl(argv[1], argv[1], "--simulate", device, runtime, (char *)NULL);
        _exit(127);
    }
    uint32_t pi = handshake(fd, 71);
    Message m = {.kind = REQUEST, .session = 71, .id = 11, .size = 5}, reply;
    put32(m.data, pi);
    m.data[4] = REBOOT;
    const char corrupt[] = "0011\nXYZ\n";
    assert(write(fd, corrupt, sizeof(corrupt) - 1) == sizeof(corrupt) - 1);
    for (int i = 0; i < 2; ++i) {
        send(fd, &m);
        assert(receive(fd, ACK, &reply) && reply.id == 11 && reply.data[5] == ACCEPTED);
    }
    m.id = 10;
    send(fd, &m);
    assert(receive(fd, ACK, &reply) && reply.data[5] == STALE);
    m.id = 12;
    m.data[4] = 50;
    send(fd, &m);
    assert(receive(fd, ACK, &reply) && reply.data[5] == INVALID);

    m = (Message){.kind = HARDWARE, .session = 71, .size = HARDWARE_SIZE};
    put16(m.data, 3950);
    settings_encode(&defaults, m.data + 19);
    send(fd, &m);
    assert(snapshot_contains("\"millivolts\":3950"));
    assert(snapshot_contains("\"pi_errors\":2"));
    char path[128];
    snprintf(path, sizeof(path), "%s/command", runtime);
    FILE *command = fopen(path, "w");
    assert(command);
    fputs("abcdefabcdefabcdefabcdefabcdefab 71 0 65 160 0 45 70 40 3 15 5 0 65 200 0 45 70 40 3 15 5\n", command);
    fclose(command);
    assert(receive(fd, SETTINGS, &reply) || receive(fd, SETTINGS, &reply));
    assert(reply.size == 24 && get32(reply.data) == 71 && reply.data[6] == 160 && reply.data[16] == 200);
    m = (Message){.kind = ACK, .session = 71, .id = reply.id, .size = 6};
    put32(m.data, pi);
    m.data[4] = APPLY_SETTINGS;
    send(fd, &m);
    assert(snapshot_contains("\"command_result\":0"));

    close(fd);
    assert(snapshot_contains("\"connected\":false"));
    unlink(device);
    fd = pty();
    assert(handshake(fd, 83) == pi);
    m = (Message){.kind = REQUEST, .session = 71, .id = 13, .size = 5};
    put32(m.data, pi);
    m.data[4] = POWER_OFF;
    send(fd, &m);
    assert(!receive(fd, ACK, &reply));
    FILE *log = fopen(actions, "r");
    assert(log && fgets(path, sizeof(path), log) && strcmp(path, "Simulation: reboot\n") == 0);
    assert(fgetc(log) == EOF);
    fclose(log);
    report_pss();
    close(fd);
    puts("Linux PTY: handshake, CRC, deduplication, settings, disconnect/reconnect, stale session: OK");
}
