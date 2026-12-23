#ifndef RPYYARV_BOOT_SHIM_H
#define RPYYARV_BOOT_SHIM_H

#include <stdint.h>

#define RPYYARV_FAILED ((uintptr_t)Qundef | 0x40)

#ifdef __cplusplus
extern "C" {
#endif

void rpyyarv_refresh_ec(void);

#define RPYYARV_MAX_ARGC 256

#define RPYYARV_CALL_KW       2
#define RPYYARV_CALL_BLOCKING 4

int rb_rpyyarv_gc_hooks_run_p(void);
uintptr_t rb_rpyyarv_hash_iter_begin_slow(uintptr_t hash);
uintptr_t rb_rpyyarv_hash_iter_verify(uintptr_t hash, long last);
uintptr_t rb_rpyyarv_hash_iter_delete_slow(uintptr_t hash, long i);
uintptr_t rb_rpyyarv_hash_iter_fail(uintptr_t hash, long code);
uintptr_t rb_rpyyarv_hash_iter_end_slow(uintptr_t hash);
uintptr_t rb_rpyyarv_hash_dup_plain(uintptr_t hash);
uintptr_t rb_rpyyarv_hash_compact(uintptr_t hash);

extern long rpyyarv_classes_gone_pending;
void rpyyarv_flush_classes_gone(void);
static inline void
rpyyarv_maybe_flush_classes_gone(void)
{
    if (__builtin_expect(rpyyarv_classes_gone_pending != 0, 0))
        rpyyarv_flush_classes_gone();
}

typedef void *(*rpyyarv_fiber_save_fn)(long key);
typedef void *(*rpyyarv_fiber_arrive_fn)(long key, long stack_base, long stack_size);
typedef void (*rpyyarv_fiber_born_fn)(long key, long stack_base, long stack_size);
typedef void (*rpyyarv_fiber_key_fn)(long key);

typedef void (*rpyyarv_handle_mark_fn)(long handle);

typedef uintptr_t (*rpyyarv_block_fn)(long handle, int argc,
                                      uintptr_t *argv, uintptr_t sub_self,
                                      uintptr_t bowner, uintptr_t bmid,
                                      uintptr_t blockarg, int kw);

#define RPYYARV_SCOPED_KW 1
#define RPYYARV_SCOPED_FCALL 2
#define RPYYARV_SCOPED_UNDER_CREF 4

#define RPYYARV_TRAMP_OK          0
#define RPYYARV_TRAMP_RAISE       1
#define RPYYARV_TRAMP_UNSUPPORTED 2
#define RPYYARV_TRAMP_JUMP        3

#define RPYYARV_STR_WRITABLE(s) \
    (!FL_ANY_RAW((s), FL_FREEZE | FL_USER7 | STR_CHILLED))

#define RPYYARV_HASH_WRITABLE(h) \
    (!RB_OBJ_FROZEN_RAW(h) && \
     ((RBASIC(h)->flags >> RHASH_LEV_SHIFT) & RHASH_LEV_MAX) == 0)

typedef uintptr_t (*rpyyarv_tramp_fn)(uintptr_t self, uintptr_t mid,
                                      uintptr_t owner, uintptr_t defkey,
                                      int argc,
                                      uintptr_t *argv, uintptr_t blockproc,
                                      int kw, int *status, uintptr_t *errval);

#define RPYYARV_RANGE_BEG  0
#define RPYYARV_RANGE_END  1
#define RPYYARV_RANGE_EXCL 2
uintptr_t rb_rpyyarv_require_begin(uintptr_t fname);
void rb_rpyyarv_require_end(uintptr_t ticket, int loaded);

#include "boot_gen.h"

#ifdef __cplusplus
}
#endif

#endif
