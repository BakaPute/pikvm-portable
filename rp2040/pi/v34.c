/* APP32 host. One request outstanding. No GPIO access or unsolicited actions. */
#include "telemetry.h"
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

typedef long long Millis;
static Millis now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (Millis)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static int server;
static char snapshot[256];
static Millis fresh;
static bool simulation;
static bool observe_only;

static void publish(void)
{
    int client = accept4(server, NULL, NULL, SOCK_CLOEXEC | SOCK_NONBLOCK);
    if (client < 0)
        return;
    const char *s = fresh && now() - fresh <= 500 ? snapshot : "{\"online\":false}\n";
    (void)send(client, s, strlen(s), MSG_NOSIGNAL);
    close(client);
}

/* Serve local readers during the timer and during fragmented UART replies. */
static bool ready(int fd, short events, Millis until)
{
    struct pollfd p[] = {{fd, events, 0}, {server, POLLIN, 0}};
    for (;;) {
        Millis left = until - now();
        if (left <= 0)
            return false;
        int n = poll(p, 2, (int)left);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            return false;
        if (p[1].revents & POLLIN)
            publish();
        if (p[0].revents)
            return (p[0].revents & events) != 0;
    }
}

static unsigned sum(const char *p, size_t n)
{
    unsigned v = 0;
    while (n--)
        v += (unsigned char)*p++;
    return v & 255;
}

static bool numbers(char *p, int *out, int count)
{
    for (int i = 0; i < count; ++i) {
        if (*p++ != ',' || !strchr("-0123456789", *p) || !*p)
            return false;
        char *end;
        errno = 0;
        long v = strtol(p, &end, 10);
        if (errno || end == p || v < INT_MIN || v > INT_MAX)
            return false;
        out[i] = (int)v;
        p = end;
    }
    return !*p;
}

static unsigned seq;
static bool write_frame(int fd, const char *tx, size_t length, Millis end)
{
    size_t sent = 0;
    while (sent < length && now() < end) {
        ssize_t size = write(fd, tx + sent, length - sent);
        if (size > 0) {
            sent += (size_t)size;
        } else if (size < 0 && errno == EINTR) {
            continue;
        } else if (size < 0 && (errno == EAGAIN || errno == EWOULDBLOCK) &&
                   ready(fd, POLLOUT, end)) {
            continue;
        } else {
            return false;
        }
    }
    return sent == length;
}

static bool ask(int fd, const char *op, const char *args, const char *reply, int *out, int count)
{
    char tx[128], prefix[40], line[160];
    int len = snprintf(tx, sizeof(tx), "%s,%08x%s", op, ++seq, args);
    if (len <= 0 || len > 96)
        return false;
    snprintf(tx + len, 5, "*%02X\n", sum(tx, len));
    int plen = snprintf(prefix, sizeof(prefix), "%s,%08x", reply, seq);
    Millis end = now() + 3000;
    if (!write_frame(fd, tx, (size_t)len + 4, end)) {
        fprintf(stderr, "APP32 %s: écriture UART incomplète\n", op);
        return false;
    }
    size_t used = 0;
    while (ready(fd, POLLIN, end)) {
        unsigned char block[256];
        ssize_t size = read(fd, block, sizeof(block));
        if (size < 0 && (errno == EINTR || errno == EAGAIN || errno == EWOULDBLOCK))
            continue;
        if (size <= 0)
            break;
        for (ssize_t i = 0; i < size; ++i) {
            unsigned char c = block[i];
            if (c != '\n') {
                if (c < 32 || c > 126)
                    used = sizeof(line);
                else if (used < sizeof(line))
                    line[used++] = (char)c;
                continue;
            }
            size_t n = used;
            used = 0;
            if (n >= sizeof(line) || n < (size_t)plen + 3 || memcmp(line, prefix, plen))
                continue;
            char check[4];
            snprintf(check, sizeof(check), "*%02X", sum(line, n - 3));
            if (memcmp(check, line + n - 3, 3))
                continue;
            line[n - 3] = 0;
            if (numbers(line + plen, out, count))
                return true;
        }
    }
    fprintf(stderr, "APP32 %s: aucune réponse valide avant la fin de la transaction\n", op);
    return false;
}

typedef struct {
    Millis last, up, start;
    bool enabled, held;
} Gesture;

static const char *step(Gesture *g, Millis t, bool down)
{
    if (t - g->last > 500)
        *g = (Gesture){0};
    g->last = t;
    if (down)
        g->up = 0;
    else if (!g->up)
        g->up = t;
    if (!g->enabled) {
        g->enabled = !down && t - g->up >= 1000;
        return "WAIT";
    }
    if (down) {
        if (!g->start)
            g->start = t;
        Millis dt = t - g->start;
        if (dt >= 10000) {
            *g = (Gesture){0};
            return "NO";
        }
        g->held = dt >= 3000;
        return g->held ? "GO" : dt >= 2000 ? "3" : dt >= 1000 ? "2" : "1";
    }
    if (g->held)
        return t - g->up >= 500 ? "STOP" : "GO";
    g->start = 0;
    return "READY";
}

static void metrics(char out[72])
{
    uint8_t r[11] = {0};
    telemetry_resources(r);
    struct sockaddr_in addr = {.sin_family=AF_INET, .sin_port=htons(9)};
    inet_pton(AF_INET, "192.0.2.1", &addr.sin_addr);
    int s = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    char ip[16] = "Hors ligne";
    if (s >= 0) {
        socklen_t size = sizeof(addr);
        if (!connect(s, (void *)&addr, size) && !getsockname(s, (void *)&addr, &size))
            inet_ntop(AF_INET, &addr.sin_addr, ip, sizeof(ip));
        close(s);
    }
    int temp = get16(r);
    snprintf(out, 72, ",%s,%d,%d,%u,%u", ip, r[2] == 255 ? 0 : r[2],
             temp == 65535 ? -400 : temp, get32(r+3)/1024, get32(r+7)/1024);
}

/* The supervisor waits while the helper uses the inherited open description. */
static bool helper(int fd)
{
    pid_t pid = fork();
    if (pid < 0)
        return false;
    if (!pid) {
        if (fd >= 0 && dup2(fd, STDIN_FILENO) < 0)
            _exit(126);
        const char *path = simulation || observe_only ? "./guard34.py" : "/usr/local/lib/pikvm-v34/guard34.py";
        execl("/usr/bin/python3", "python3", "-I", "-B", path,
              simulation ? "pty" : fd < 0 ? "check" : "stop", (char *)NULL);
        _exit(127);
    }
    int status;
    while (waitpid(pid, &status, 0) < 0)
        if (errno != EINTR)
            return false;
    return WIFEXITED(status) && WEXITSTATUS(status) == 0;
}

static bool session(int fd)
{
    int v[9];
    if (!ask(fd, "INFO32", "", "STATE32", v, 6) || v[0] || v[2] != 1 || v[3] ||
        v[4] != 1 || (v[5] != 1 && v[5] != 2) ||
        !ask(fd, "PING34", ",0,0,0,0,0,-", "PONG34", NULL, 0))
        return false;
    Gesture g = {0};
    char resources[72], args[112], ack[10] = "-";
    const char *hint = observe_only ? "TEST" : "WAIT";
    Millis due = 0, blocked = 0;
    for (;;) {
        Millis t = now();
        if (t >= due) {
            metrics(resources);
            due = t + 2000;
        }
        snprintf(args, sizeof(args), "%s,%s/%s", resources, ack, hint);
        if (!ask(fd, "PING3X", args, "PONG3X", v, 9)) {
            fresh = 0;
            g = (Gesture){0};
            snprintf(args, sizeof(args), "%s,-/%s", resources, observe_only ? "TEST" : "WAIT");
            if (!ask(fd, "PING3X", args, "PONG3X", v, 9))
                return false;
        }
        if (!((v[0] == -1 && v[1] == -1) ||
              (v[0] >= 2000 && v[0] <= 4350 && v[1] >= 0 && v[1] <= 100)) ||
            v[3] < 0 || (v[4] != 0 && v[4] != 1) || v[5] != 0 ||
            v[6] < 0 || v[7] < 0 || v[8] < 0)
            return false;
        snprintf(ack, sizeof(ack), "%08x", seq);
        fresh = now();
        snprintf(snapshot, sizeof(snapshot),
                 "{\"online\":true,\"mv\":%d,\"soc\":%d,\"position\":%d,\"clicks\":%d,"
                 "\"button\":%d,\"passes\":%d,\"high_ms\":%d,\"low_ms\":%d}\n",
                 v[0],v[1],v[2],v[3],v[4],v[6],v[7],v[8]);
        if (fresh - t > 500)
            g = (Gesture){0};
        if (!observe_only)
            hint = fresh < blocked ? "LOCK" : step(&g, fresh, v[4]);
        if (!strcmp(hint, "STOP")) {
            fresh = 0;
            if (helper(fd))
                return true;
            g = (Gesture){0};
            hint = "LOCK";
            blocked = now() + 4000;
        }
        ready(-1, POLLIN, now() + 100);
    }
}

int main(int argc, char **argv)
{
    simulation = argc == 3 && !strcmp(argv[1], "--pty") &&
                 !strncmp(argv[2], "/dev/pts/", 9) && argv[2][9] &&
                 !argv[2][9 + strspn(argv[2]+9, "0123456789")];
    observe_only = argc == 2 && !strcmp(argv[1], "--observe");
    if (!simulation && !observe_only && (argc != 2 || strcmp(argv[1], "--prototype")))
        return 2;
    umask(0077);
    if (!simulation && (geteuid() || chdir("/run/pikvm-v34")))
        return 2;
    struct stat st;
    if (stat(".", &st) || st.st_uid != geteuid() || (st.st_mode & 077))
        return 2;
    int lock = open("owner", O_RDWR | O_CREAT | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (lock < 0 || flock(lock, LOCK_EX | LOCK_NB) || getrandom(&seq, sizeof(seq), 0) != sizeof(seq))
        return 2;
    struct sockaddr_un addr = {.sun_family=AF_UNIX, .sun_path="status.sock"};
    server = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    unlink(addr.sun_path);
    if (server < 0 || bind(server, (void *)&addr, sizeof(addr)) || listen(server, 4))
        return 2;
    for (;;) {
        if (!simulation && !helper(-1))
            return 3;
        int fd = open(simulation ? argv[2] : "/dev/ttyAMA0",
                      O_RDWR | O_NOCTTY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
        if (fd >= 0) {
            struct termios old;
            bool done = false;
            if (!flock(fd, LOCK_EX | LOCK_NB) && !ioctl(fd, TIOCEXCL) && !tcgetattr(fd, &old)) {
                struct termios raw = old;
                cfmakeraw(&raw);
                raw.c_iflag &= ~(IXON | IXOFF | IXANY);
                raw.c_cflag &= ~(CRTSCTS | CSTOPB);
                raw.c_cflag |= CLOCAL | CREAD;
                cfsetspeed(&raw, B115200);
                if (!tcsetattr(fd, TCSAFLUSH, &raw))
                    done = session(fd);
                tcsetattr(fd, TCSANOW, &old);
                ioctl(fd, TIOCNXCL);
            }
            close(fd);
            if (done)
                return 0;
        }
        fresh = 0;
        ready(-1, POLLIN, now() + 1000);
    }
}
