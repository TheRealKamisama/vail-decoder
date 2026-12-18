/* SPDX-License-Identifier: GPL-3.0-or-later */
/* pool — worker threads that share out one job's items, so that many engines can decode at once. The engine itself has no
 * threads: each of its instances is only ever used by one thread at a time, which is all it needs. */
#ifndef POOL_H
#define POOL_H

typedef struct pool pool;
typedef void pool_fn(void *ctx, int item);

/* threads: how many may work at once, the caller included; 1 or less runs every job in the caller. NULL without memory or
 * threads to be had. */
pool *pool_new(int threads);
void  pool_free(pool *p);

/* Calls fn(ctx, i) once for each i in [0, items), on whichever thread is free, and returns when all have returned. */
void  pool_run(pool *p, int items, pool_fn *fn, void *ctx);

int   pool_threads(const pool *p);
int   pool_cpus(void);                       /* processors this program may use, at least 1 */

#endif
