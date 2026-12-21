#include "telemetry.h"

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <ifaddrs.h>
#include <net/if.h>
#include <linux/videodev2.h>
#include <linux/wireless.h>
#include <stdio.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <unistd.h>

static const char *const lun[] = {
    "/sys/kernel/config/usb_gadget/kvmd/functions/mass_storage.usb0/lun.0/file",
    "/sys/kernel/config/usb_gadget/kvmd/functions/mass_storage.usb1/lun.0/file",
};
static const char *const locks[] = {
    "/run/pikvm-image-folders.lock", "/run/pikvm-usb-transfer.lock", "/run/pikvm-share-storage.lock",
};
static int held[3] = {-1, -1, -1};

static bool read_value(const char *path, char *out, size_t capacity)
{
    FILE *file = fopen(path, "re");
    if (!file)
        return false;
    size_t read = fread(out, 1, capacity - 1, file);
    bool ok = !ferror(file);
    fclose(file);
    out[read] = 0;
    out[strcspn(out, "\r\n")] = 0;
    return ok;
}

bool storage_idle(void)
{
    char file[512];
    for (unsigned i = 0; i < 2; ++i)
        if (!read_value(lun[i], file, sizeof(file)) || file[0])
            return false;
    return access("/run/pikvm-share/lease.json", F_OK) < 0 && errno == ENOENT;
}

void release_storage(void)
{
    for (unsigned i = 0; i < sizeof(held) / sizeof(*held); ++i) {
        if (held[i] >= 0)
            close(held[i]);
        held[i] = -1;
    }
}

bool hold_storage(void)
{
    for (unsigned i = 0; i < sizeof(held) / sizeof(*held); ++i) {
        held[i] = open(locks[i], O_RDWR | O_CREAT | O_NOFOLLOW | O_CLOEXEC, 0600);
        if (held[i] < 0 || flock(held[i], LOCK_EX | LOCK_NB) < 0) {
            release_storage();
            return false;
        }
    }
    // The existing locks cover transfers, storage mutations and SHARE leases.
    // Configfs observation is still required for both native USB attachments.
    if (storage_idle())
        return true;
    release_storage();
    return false;
}

static uint8_t cpu(void)
{
    static unsigned long long previous_total, previous_idle;
    unsigned long long value[8] = {0}, total = 0;
    FILE *file = fopen("/proc/stat", "re");
    if (!file)
        return 255;
    int count = fscanf(file, "cpu %llu %llu %llu %llu %llu %llu %llu %llu",
                       &value[0], &value[1], &value[2], &value[3], &value[4], &value[5], &value[6], &value[7]);
    fclose(file);
    if (count < 4)
        return 255;
    for (int i = 0; i < count; ++i)
        total += value[i];
    unsigned long long idle = value[3] + value[4];
    unsigned long long span = total - previous_total, idle_span = idle - previous_idle;
    uint8_t result = previous_total && span && idle_span <= span ?
        100 * (span - idle_span) / span : 255;
    previous_total = total;
    previous_idle = idle;
    return result;
}

static void memory(uint8_t *out)
{
    unsigned total = 0, available = 0;
    FILE *file = fopen("/proc/meminfo", "re");
    char line[128];
    if (!file)
        return;
    while (fgets(line, sizeof(line), file)) {
        if (sscanf(line, "MemTotal: %u", &total) == 1)
            continue;
        if (sscanf(line, "MemAvailable: %u", &available) == 1)
            break;
    }
    fclose(file);
    if (total && available <= total) {
        put32(out, total - available);
        put32(out + 4, total);
    }
}

static uint8_t hdmi(void)
{
    int fd = open("/dev/video0", O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
        return 0;
    struct v4l2_dv_timings timings = {0};
    int result = ioctl(fd, VIDIOC_QUERY_DV_TIMINGS, &timings);
    int error = errno;
    close(fd);
    if (result == 0)
        return 8;
    return error == ENOLINK || error == ENODATA ? 16 : 0;
}

void telemetry_resources(uint8_t out[11])
{
    char value[64];
    unsigned n;
    uint16_t temperature = 0xffff;
    if (read_value("/sys/class/thermal/thermal_zone0/temp", value, sizeof(value)) &&
        sscanf(value, "%u", &n) == 1 && n <= 120000)
        temperature = n / 100;
    put16(out, temperature);
    out[2] = cpu();
    memory(out + 3);
}

void telemetry_system(Message *m, bool actions)
{
    char value[64];
    unsigned n;
    m->kind = SYSTEM;
    m->size = SYSTEM_SIZE;
    telemetry_resources(m->data);
    if (read_value("/proc/uptime", value, sizeof(value)) && sscanf(value, "%u", &n) == 1)
        put32(m->data + 11, n);
    m->data[15] = hdmi();
    if (access("/run/systemd/units/invocation:kvmd.service", F_OK) == 0)
        m->data[15] |= 1;
    if (access("/run/systemd/units/invocation:kvmd-nginx.service", F_OK) == 0)
        m->data[15] |= 2;
    m->data[16] = actions && storage_idle() ? 3 : 0;
}

static void string(Message *m, const char *s, size_t limit)
{
    size_t size = strnlen(s, limit);
    while (size && (s[size] & 0xc0) == 0x80)
        --size;
    m->data[m->size++] = size;
    memcpy(m->data + m->size, s, size);
    m->size += size;
}

void telemetry_network(Message *m)
{
    char ip[INET6_ADDRSTRLEN] = "", ssid[33] = "", signal[32] = "";
    m->kind = NETWORK;
    struct ifaddrs *interfaces;
    if (getifaddrs(&interfaces) == 0) {
        for (struct ifaddrs *i = interfaces; i; i = i->ifa_next) {
            if (i->ifa_addr && i->ifa_addr->sa_family == AF_INET &&
                (i->ifa_flags & IFF_UP) && !(i->ifa_flags & IFF_LOOPBACK)) {
                struct sockaddr_in *address = (struct sockaddr_in *)i->ifa_addr;
                inet_ntop(AF_INET, &address->sin_addr, ip, sizeof(ip));
                break;
            }
        }
        freeifaddrs(interfaces);
    }
    FILE *wireless = fopen("/proc/net/wireless", "re");
    char line[128], device[IFNAMSIZ] = "";
    if (wireless) {
        while (fgets(line, sizeof(line), wireless)) {
            double quality, level;
            if (sscanf(line, " %15[^:]: %*x %lf %lf", device, &quality, &level) == 3) {
                if (level < 0 && level >= -150)
                    snprintf(signal, sizeof(signal), "Signal %.0f dBm", level);
                break;
            }
            device[0] = 0;
        }
        fclose(wireless);
        int fd = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
        if (fd >= 0) {
            struct iwreq request = {0};
            if (device[0]) {
                snprintf(request.ifr_name, sizeof(request.ifr_name), "%s", device);
                request.u.essid.pointer = ssid;
                request.u.essid.length = sizeof(ssid) - 1;
                if (ioctl(fd, SIOCGIWESSID, &request) < 0)
                    ssid[0] = 0;
            }
            close(fd);
        }
    }
    string(m, ip, 43);
    string(m, ssid, 32);
    string(m, signal, 31);
}

void telemetry_storage(Message *m)
{
    m->kind = STORAGE;
    for (unsigned i = 0; i < 2; ++i) {
        char path[512], label[512];
        const char *name = "inconnu";
        if (read_value(lun[i], path, sizeof(path))) {
            const char *separator = strrchr(path, '/');
            name = path[0] ? (separator ? separator + 1 : path) : "vide";
        }
        snprintf(label, sizeof(label), "USB %u %.490s", i, name);
        string(m, label, 47);
    }
}
