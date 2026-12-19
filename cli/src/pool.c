/* SPDX-License-Identifier: GPL-3.0-or-later */
#include <stdlib.h>
#include "pool.h"

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
typedef HANDLE thread_t;
typedef SRWLOCK lock_t;
typedef CONDITION_VARIABLE cond_t;
#define LOCK_INIT(l)       InitializeSRWLock(l)
#define LOCK(l)            AcquireSRWLockExclusive(l)
#define UNLOCK(l)          ReleaseSRWLockExclusive(l)
#define COND_INIT(c)       InitializeConditionVariable(c)
#define COND_WAIT(c, l)    SleepConditionVariableSRW(c, l, INFINITE, 0)
#define COND_SIGNAL(c)     WakeConditionVariable(c)
#define COND_BROADCAST(c)  WakeAllConditionVariable(c)
#define LOCK_FREE(l)       ((void)(l))
#define COND_FREE(c)       ((void)(c))
#else
#include <pthread.h>
#include <unistd.h>
typedef pthread_t thread_t;
typedef pthread_mutex_t lock_t;
typedef pthread_cond_t cond_t;
#define LOCK_INIT(l)       pthread_mutex_init(l, NULL)
#define LOCK(l)            pthread_mutex_lock(l)
#define UNLOCK(l)          pthread_mutex_unlock(l)
#define COND_INIT(c)       pthread_cond_init(c, NULL)
#define COND_WAIT(c, l)    pthread_cond_wait(c, l)
#define COND_SIGNAL(c)     pthread_cond_signal(c)
#define COND_BROADCAST(c)  pthread_cond_broadcast(c)
#define LOCK_FREE(l)       pthread_mutex_destroy(l)
#define COND_FREE(c)       pthread_cond_destroy(c)
#endif

#define MAX_THREADS 64

struct pool {
    int threads;                             /* the caller and threads - 1 workers */
    thread_t worker[MAX_THREADS];
    int started;
    lock_t lock;
    cond_t go, done;
    unsigned long job;                       /* bumped for each job; a worker runs each one once */
    int quit;
    int busy;                                /* workers still on the job */
    /* the job */
    pool_fn *fn;
    void *ctx;
    int items;
    int next;                                /* the next item to take, shared */
};

/* The next item of the job, or -1. */
static int take(pool *p)
{
#if defined(__GNUC__) || defined(__clang__)
    int i = __atomic_fetch_add(&p->next, 1, __ATOMIC_RELAXED);
#else
    int i;
    LOCK(&p->lock);
    i = p->next++;
    UNLOCK(&p->lock);
#endif
    return i < p->items ? i : -1;
}

static void work(pool *p)
{
    int i;
    while ((i = take(p)) >= 0) p->fn(p->ctx, i);
}

#ifdef _WIN32
static DWORD WINAPI worker_main(LPVOID arg)
#else
static void *worker_main(void *arg)
#endif
{
    pool *p = arg;
    unsigned long seen = 0;
    for (;;) {
        LOCK(&p->lock);
        while (p->job == seen && !p->quit) COND_WAIT(&p->go, &p->lock);
        if (p->quit) { UNLOCK(&p->lock); break; }
        seen = p->job;
        UNLOCK(&p->lock);
        work(p);
        LOCK(&p->lock);
        if (--p->busy == 0) COND_SIGNAL(&p->done);
        UNLOCK(&p->lock);
    }
#ifdef _WIN32
    return 0;
#else
    return NULL;
#endif
}

pool *pool_new(int threads)
{
    pool *p = calloc(1, sizeof *p);
    int i;
    if (!p) return NULL;
    if (threads < 1) threads = 1;
    if (threads > MAX_THREADS) threads = MAX_THREADS;
    p->threads = threads;
    LOCK_INIT(&p->lock);
    COND_INIT(&p->go);
    COND_INIT(&p->done);
    for (i = 0; i < threads - 1; i++) {
#ifdef _WIN32
        p->worker[i] = CreateThread(NULL, 0, worker_main, p, 0, NULL);
        if (!p->worker[i]) break;
#else
        if (pthread_create(&p->worker[i], NULL, worker_main, p)) break;
#endif
        p->started++;
    }
    if (p->started < threads - 1) {          /* fewer threads than asked: work with those there are */
        p->threads = p->started + 1;
    }
    return p;
}

void pool_free(pool *p)
{
    int i;
    if (!p) return;
    LOCK(&p->lock);
    p->quit = 1;
    COND_BROADCAST(&p->go);
    UNLOCK(&p->lock);
    for (i = 0; i < p->started; i++) {
#ifdef _WIN32
        WaitForSingleObject(p->worker[i], INFINITE);
        CloseHandle(p->worker[i]);
#else
        pthread_join(p->worker[i], NULL);
#endif
    }
    COND_FREE(&p->go);
    COND_FREE(&p->done);
    LOCK_FREE(&p->lock);
    free(p);
}

void pool_start(pool *p, int items, pool_fn *fn, void *ctx)
{
    p->fn = fn;
    p->ctx = ctx;
    p->items = items;
    p->next = 0;
    if (p->started == 0 || items <= 1) return;               /* pool_finish runs it */
    LOCK(&p->lock);
    p->busy = p->started;
    p->job++;
    COND_BROADCAST(&p->go);
    UNLOCK(&p->lock);
}

void pool_finish(pool *p)
{
    work(p);
    LOCK(&p->lock);
    while (p->busy > 0) COND_WAIT(&p->done, &p->lock);
    UNLOCK(&p->lock);
}

void pool_run(pool *p, int items, pool_fn *fn, void *ctx)
{
    pool_start(p, items, fn, ctx);
    pool_finish(p);
}

int pool_threads(const pool *p) { return p->threads; }

int pool_cpus(void)
{
#ifdef _WIN32
    SYSTEM_INFO info;
    GetSystemInfo(&info);
    return info.dwNumberOfProcessors > 0 ? (int)info.dwNumberOfProcessors : 1;
#else
    long n = sysconf(_SC_NPROCESSORS_ONLN);
    return n > 0 ? (int)n : 1;
#endif
}
