/* Keep wall-clock checks separate from payment timing. Run Core without root. */
#define _POSIX_C_SOURCE 200809L
#include <grp.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <stdlib.h>
#include <inttypes.h>

int main(int argc, char **argv) {
    struct timespec ts;
    if (argc == 1) {
        if (clock_gettime(CLOCK_REALTIME, &ts)) return 1;
        printf("%jd%09ld\n", (intmax_t)ts.tv_sec, ts.tv_nsec);
        return 0;
    }
    if (argc != 2) return 1;
    if (!strcmp(argv[1], "run") || !strcmp(argv[1], "new-db")) {
        if (setgid(1000) || setuid(1000)) return 1;
        execl("/bin/stellar-core", "stellar-core", argv[1], "--conf", "core.cfg", (char *)NULL);
        return 1;
    }
    char *end = NULL;
    intmax_t ns = strtoimax(argv[1], &end, 10);
    if (*end || ns < 1000000000000000000LL) return 1;
    ts.tv_sec = ns / 1000000000;
    ts.tv_nsec = ns % 1000000000;
    return clock_settime(CLOCK_REALTIME, &ts) != 0;
}
