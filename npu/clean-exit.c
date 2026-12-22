// SPDX-License-Identifier: GPL-2.0-only
// Preloaded into torc-server only. SIGTERM otherwise kills it with an NPU session open.
// One thread waits for SIGTERM and leaves through exit(), so the Hexagon library's own cleanup runs.
// inside.py sends SIGTERM only once the server reports no request in progress.
#define _GNU_SOURCE
#include <pthread.h>
#include <signal.h>
#include <stdlib.h>
#include <unistd.h>
static sigset_t set;

static void *waiter(void *p)
{
    static const char m[] = "clean-exit: leaving normally\n";
    int s = 0;

    (void)p;
    while (sigwait(&set, &s) || s != SIGTERM)
        continue;
    if (write(2, m, sizeof(m) - 1) < 0)
        _exit(71);
    exit(0);
}

__attribute__((constructor)) static void start(void)
{
    pthread_t t;

    sigemptyset(&set);
    sigaddset(&set, SIGTERM);
    pthread_sigmask(SIG_BLOCK, &set, 0);
    if (pthread_create(&t, 0, waiter, 0))
        _exit(70);
    pthread_detach(t);
}
