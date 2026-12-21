/* Only the instrumented PTY test links these wrappers. */
#include <errno.h>
#include <unistd.h>

ssize_t __real_write(int fd, const void *buf, size_t count);
ssize_t __real_read(int fd, void *buf, size_t count);

ssize_t __wrap_write(int fd, const void *buf, size_t count)
{
    static unsigned calls;
    if (isatty(fd)) {
        switch (++calls % 4) {
        case 1: errno = EINTR; return -1;
        case 2: errno = EAGAIN; return -1;
        case 3: if (count > 3) count = 3; break;
        }
    }
    return __real_write(fd, buf, count);
}

ssize_t __wrap_read(int fd, void *buf, size_t count)
{
    static unsigned calls;
    if (isatty(fd)) {
        switch (++calls % 4) {
        case 1: errno = EINTR; return -1;
        case 2: errno = EAGAIN; return -1;
        case 3: if (count > 5) count = 5; break;
        }
    }
    return __real_read(fd, buf, count);
}
