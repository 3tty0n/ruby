#define RUBY_VM_INSNS_INFO 1

#include <stdlib.h>
#include <stddef.h>
#include <string.h>
#include <locale.h>
#include <pthread.h>
#ifdef __linux__
#include <sys/mman.h>
#include <sys/prctl.h>
#include <unistd.h>
#endif
#include <ruby.h>
#include <ruby/debug.h>
#include <ruby/ractor.h>
#include <ruby/re.h>
#include <ruby/thread.h>

#include "internal.h"
#include "shape.h"
#include "internal/array.h"
#include "internal/gc.h"
#include "internal/class.h"
#include "internal/hash.h"
#include "internal/imemo.h"
#include "internal/numeric.h"
#include "internal/range.h"
#include "internal/string.h"
#include "internal/struct.h"
#include "iseq.h"
#include "vm_core.h"
#include "vm_callinfo.h"
#include "hrtime.h"
#include "rpyyarv.h"
#include "host/compat.h"

#include "boot_shim.h"
#include "builtin.h"
#include "insns.inc"
#include "insns_info.inc"

#pragma GCC diagnostic error "-Wint-conversion"
#pragma GCC diagnostic error "-Wincompatible-pointer-types"
#pragma GCC diagnostic error "-Wimplicit-function-declaration"

struct rb_iseq_struct;
VALUE rb_iseqw_new(const struct rb_iseq_struct *iseq);

static _Thread_local int block_exit;
static _Thread_local VALUE block_exit_value;
static _Thread_local int failed_tag;
static _Thread_local int rpyyarv_ractor_callback_depth;

#if defined(__GNUC__) && !defined(__APPLE__)
static __thread void *rpyyarv_cached_ec __attribute__((tls_model("initial-exec")));
extern void *rb_rpyyarv_current_ec(void) __attribute__((weak));
extern VALUE rb_rpyyarv_protect_ec(void *ec, VALUE (*proc)(VALUE), VALUE data,
                                   int *pstate) __attribute__((weak));
extern VALUE rb_rpyyarv_cross_entry_ec(void *ec, VALUE recv, VALUE klass,
                                       const void *cme, int mode,
                                       VALUE a0, VALUE a1, VALUE a2)
    __attribute__((weak));
extern VALUE rb_rpyyarv_cross_block_ec(void *ec, VALUE recv, VALUE klass,
                                       const void *cme, int mode,
                                       const VALUE *argv,
                                       VALUE (*lend)(void *), void *data)
    __attribute__((weak));
#else
static _Thread_local void *rpyyarv_cached_ec;
#endif

void
rpyyarv_refresh_ec(void)
{
#if defined(__GNUC__) && !defined(__APPLE__)
    if (rb_rpyyarv_current_ec) {
        rpyyarv_cached_ec = rb_rpyyarv_current_ec();
    }
#endif
}

static inline void *
rpyyarv_ec_get(void)
{
    void *ec = rpyyarv_cached_ec;
#if defined(__GNUC__) && !defined(__APPLE__)
    if (UNLIKELY(!ec) && rb_rpyyarv_current_ec) {
        ec = rb_rpyyarv_current_ec();
        rpyyarv_cached_ec = ec;
    }
#endif
    return ec;
}

static inline VALUE
rpyyarv_protect_ec(VALUE (*proc)(VALUE), VALUE data, int *pstate)
{
#if defined(__GNUC__) && !defined(__APPLE__)
    if (rb_rpyyarv_protect_ec) {
        return rb_rpyyarv_protect_ec(rpyyarv_ec_get(), proc, data, pstate);
    }
#endif
    return rb_rpyyarv_protect(proc, data, pstate);
}

static inline void
note_failure(int state)
{
    if (UNLIKELY(state)) failed_tag = state;
}

static inline VALUE
rpyyarv_protect_guest(VALUE (*proc)(VALUE), VALUE data, int *pstate)
{
    VALUE r = rpyyarv_protect_ec(proc, data, pstate);
    note_failure(*pstate);
    rpyyarv_maybe_flush_classes_gone();
    return r;
}

static VALUE
protect_keeping_errinfo(VALUE (*body)(VALUE), VALUE arg, int *state)
{
    VALUE saved = rb_errinfo();
    VALUE r = rpyyarv_protect_guest(body, arg, state);
    if (*state) rb_rpyyarv_swap_errinfo(saved);
    return r;
}

static VALUE
gc_start_body(VALUE unused)
{
    (void)unused;
    return rb_gc_start();
}

static void
collect_guarded(void)
{
    int state = 0;
    protect_keeping_errinfo(gc_start_body, Qnil, &state);
}

static inline VALUE
rpyyarv_cross_entry_cached(VALUE recv, VALUE klass, const void *cme, int mode,
                           VALUE a0, VALUE a1, VALUE a2)
{
#if defined(__GNUC__) && !defined(__APPLE__)
    if (rb_rpyyarv_cross_entry_ec) {
        return rb_rpyyarv_cross_entry_ec(rpyyarv_ec_get(), recv, klass, cme,
                                         mode, a0, a1, a2);
    }
#endif
    return rb_rpyyarv_cross_entry(recv, klass, cme, mode, a0, a1, a2);
}

static inline VALUE
rpyyarv_cross_block_cached(VALUE recv, VALUE klass, const void *cme, int mode,
                           const VALUE *argv, VALUE (*lend)(void *), void *data)
{
#if defined(__GNUC__) && !defined(__APPLE__)
    if (rb_rpyyarv_cross_block_ec) {
        return rb_rpyyarv_cross_block_ec(rpyyarv_ec_get(), recv, klass, cme,
                                         mode, argv, lend, data);
    }
#endif
    return rb_rpyyarv_cross_block(recv, klass, cme, mode, argv, lend, data);
}


static void (*rpyyarv_thread_enter)(void);
static void (*rpyyarv_thread_leave)(void);
static void (*rpyyarv_gil_acquire)(void);
static void (*rpyyarv_gil_release)(void);
static pthread_t rpyyarv_main_thread;
static int rpyyarv_main_thread_known;
static VALUE rpyyarv_main_ractor;
static rb_ractor_local_key_t rpyyarv_callback_depth_key;
static rb_ractor_local_key_t rpyyarv_main_marker_key;
static pthread_mutex_t rpyyarv_foreign_lock = PTHREAD_MUTEX_INITIALIZER;
struct rpyyarv_pending_handle {
    long handle;
    unsigned int unstarted;
    struct rpyyarv_pending_handle *next;
};
static struct rpyyarv_pending_handle *rpyyarv_pending_handles;
static int rpyyarv_pending_ractor_blocks;
static int rpyyarv_gc_pending;
static int rpyyarv_ractors_used;
static int rpyyarv_threaded;
static int rpyyarv_native_gc_disabled;
struct rpyyarv_native_method {
    const void *def;
    VALUE klass;
    ID mid;
    const void *iseq;
    const void *cref;
    const void *me;
    struct rpyyarv_native_method *next;
};
static struct rpyyarv_native_method *rpyyarv_native_methods;
static st_table *rpyyarv_native_by_def;
static pthread_mutex_t rpyyarv_native_lock = PTHREAD_MUTEX_INITIALIZER;

static const void *
native_iseq_for(const void *def)
{
    st_data_t iseq = 0;
    pthread_mutex_lock(&rpyyarv_native_lock);
    if (rpyyarv_native_by_def) {
        st_lookup(rpyyarv_native_by_def, (st_data_t)def, &iseq);
    }
    pthread_mutex_unlock(&rpyyarv_native_lock);
    return (const void *)iseq;
}
struct rpyyarv_native_proc {
    const void *iseq;
    const void *cref;
    VALUE proc;
    struct rpyyarv_native_proc *next;
};
static struct rpyyarv_native_proc *rpyyarv_native_procs;
struct rpyyarv_native_ractor {
    VALUE value;
    int waited;
    struct rpyyarv_native_ractor *next;
};
static struct rpyyarv_native_ractor *rpyyarv_native_ractors;

static void
remember_native_ractor(VALUE value)
{
    struct rpyyarv_native_ractor *entry = malloc(sizeof(*entry));
    if (!entry) rb_memerror();
    entry->value = value;
    entry->waited = 0;
    rb_gc_register_mark_object(value);
    pthread_mutex_lock(&rpyyarv_native_lock);
    entry->next = rpyyarv_native_ractors;
    rpyyarv_native_ractors = entry;
    pthread_mutex_unlock(&rpyyarv_native_lock);
}

static VALUE
native_proc_for(const void *iseq, const void *cref)
{
    struct rpyyarv_native_proc *entry;
    for (entry = rpyyarv_native_procs; entry != NULL; entry = entry->next) {
        if (entry->iseq == iseq && entry->cref == cref) return entry->proc;
    }
    entry = malloc(sizeof(*entry));
    if (!entry) rb_memerror();
    entry->iseq = iseq;
    entry->cref = cref;
    entry->proc = rb_rpyyarv_proc_from_iseq(iseq, cref);
    rb_gc_register_mark_object(entry->proc);
    entry->next = rpyyarv_native_procs;
    rpyyarv_native_procs = entry;
    return entry->proc;
}

static int
callback_depth(void)
{
    VALUE depth = rb_ractor_local_storage_value(rpyyarv_callback_depth_key);
    return NIL_P(depth) ? 0 : FIX2INT(depth);
}

static void
set_callback_depth(int depth)
{
    rb_ractor_local_storage_value_set(rpyyarv_callback_depth_key,
                                      INT2FIX(depth));
}

static int
foreign_thread_p(void)
{
    if (!rpyyarv_main_thread_known) return 0;
    if (!pthread_equal(pthread_self(), rpyyarv_main_thread)) return 1;
    return rpyyarv_threaded &&
        rb_ractor_local_storage_value(rpyyarv_main_marker_key) != Qtrue;
}

static const void *
native_me_for(uintptr_t defkey)
{
    const void *me = NULL;
    pthread_mutex_lock(&rpyyarv_native_lock);
    for (struct rpyyarv_native_method *it = rpyyarv_native_methods;
            it != NULL; it = it->next) {
        if (it->def == (const void *)defkey && it->klass != Qfalse) {
            if (!it->me) {
                it->me = rb_rpyyarv_method_iseq(it->klass, it->mid,
                                                it->iseq, it->cref);
            }
            me = it->me;
            break;
        }
    }
    pthread_mutex_unlock(&rpyyarv_native_lock);
    return me;
}

static void *
enter_rpython_without_gvl(void *unused)
{
    (void)unused;
    rpyyarv_thread_enter();
    return NULL;
}

static int
reserve_ractor_block(long handle)
{
    struct rpyyarv_pending_handle **link = &rpyyarv_pending_handles;
    struct rpyyarv_pending_handle *entry;
    int reserved = 0;

    pthread_mutex_lock(&rpyyarv_foreign_lock);
    while ((entry = *link) != NULL) {
        if (entry->handle == handle) {
            entry->unstarted--;
            reserved = 1;
            if (entry->unstarted == 0) {
                *link = entry->next;
                free(entry);
            }
            break;
        }
        link = &entry->next;
    }
    pthread_mutex_unlock(&rpyyarv_foreign_lock);
    return reserved;
}

static int
enter_rpython(long handle)
{
    if (!rpyyarv_threaded &&
            !pthread_equal(pthread_self(), rpyyarv_main_thread)) {
        rb_raise(rb_eThreadError,
                 "rpyyarv runs Ruby on the main thread only");
    }
    if (!rpyyarv_threaded) return 0;
    int depth = callback_depth();
    int flags = 0;
    if (depth == 0 &&
            rb_funcallv(rb_cRactor, rb_intern("current"), 0, NULL) !=
            rpyyarv_main_ractor) {
        flags |= 2;
        if (reserve_ractor_block(handle)) flags |= 4;
    }
    if (depth == 0 &&
            !pthread_equal(pthread_self(), rpyyarv_main_thread)) {
        rb_thread_call_without_gvl(enter_rpython_without_gvl, NULL, NULL,
                                   NULL);
        flags |= 1;
    }
    set_callback_depth(depth + 1);
    if (flags & 2) rpyyarv_ractor_callback_depth++;
    return flags;
}

static void
leave_rpython(int flags)
{
    if (!rpyyarv_threaded) return;
    if (flags & 2) rpyyarv_ractor_callback_depth--;
    set_callback_depth(callback_depth() - 1);
    if (flags & 1) rpyyarv_thread_leave();
    if (!(flags & 4)) return;
    pthread_mutex_lock(&rpyyarv_foreign_lock);
    if (--rpyyarv_pending_ractor_blocks == 0) {
        rpyyarv_gc_pending = 1;
    }
    pthread_mutex_unlock(&rpyyarv_foreign_lock);
}

static void *
acquire_rpython_gil(void *unused)
{
    (void)unused;
    rpyyarv_gil_acquire();
    return NULL;
}

static void
reacquire_rpython_gil(void)
{
    rb_thread_call_without_gvl(acquire_rpython_gil, NULL, NULL, NULL);
}

static void
collect_after_ractors(void)
{
    int collect = 0;
    pthread_mutex_lock(&rpyyarv_foreign_lock);
    if (rpyyarv_gc_pending && rpyyarv_pending_ractor_blocks == 0) {
        rpyyarv_gc_pending = 0;
        collect = 1;
    }
    pthread_mutex_unlock(&rpyyarv_foreign_lock);
    if (!collect) return;
    rpyyarv_gil_release();
    collect_guarded();
    rb_gc_disable();
    reacquire_rpython_gil();
}

void
rpyyarv_set_thread_callbacks(void (*enter)(void), void (*leave)(void),
                             void (*acquire)(void), void (*release)(void))
{
    rpyyarv_thread_enter = enter;
    rpyyarv_thread_leave = leave;
    rpyyarv_gil_acquire = acquire;
    rpyyarv_gil_release = release;
}

void
rpyyarv_activate_threads(void)
{
    if (rpyyarv_threaded) return;
    rpyyarv_main_thread = pthread_self();
    rpyyarv_main_thread_known = 1;
    rpyyarv_callback_depth_key = rb_ractor_local_storage_value_newkey();
    rpyyarv_main_marker_key = rb_ractor_local_storage_value_newkey();
    rb_ractor_local_storage_value_set(rpyyarv_main_marker_key, Qtrue);
    rpyyarv_main_ractor = rb_funcallv(rb_cRactor, rb_intern("current"),
                                      0, NULL);
    rpyyarv_threaded = 1;
}

void
rpyyarv_native_ractors_poll(uintptr_t waited)
{
    int active = 0;
    if (!rpyyarv_native_gc_disabled) return;
    struct rpyyarv_native_ractor *entry;
    pthread_mutex_lock(&rpyyarv_native_lock);
    for (entry = rpyyarv_native_ractors; entry; entry = entry->next) {
        if (entry->value == (VALUE)waited) entry->waited = 1;
        if (!entry->waited) active++;
    }
    pthread_mutex_unlock(&rpyyarv_native_lock);
    if (active) return;
    rpyyarv_native_gc_disabled = 0;
    rpyyarv_gil_release();
    rb_gc_enable();
    collect_guarded();
    reacquire_rpython_gil();
}

static void
prepare_ractor_block(long handle)
{
    struct rpyyarv_pending_handle *entry;

    collect_after_ractors();
    entry = malloc(sizeof(*entry));
    if (entry == NULL) rb_memerror();
    pthread_mutex_lock(&rpyyarv_foreign_lock);
    for (struct rpyyarv_pending_handle *it = rpyyarv_pending_handles;
            it != NULL; it = it->next) {
        if (it->handle == handle) {
            it->unstarted++;
            free(entry);
            entry = NULL;
            break;
        }
    }
    if (entry != NULL) {
        entry->handle = handle;
        entry->unstarted = 1;
        entry->next = rpyyarv_pending_handles;
        rpyyarv_pending_handles = entry;
    }
    rpyyarv_ractors_used = 1;
    rpyyarv_pending_ractor_blocks++;
    pthread_mutex_unlock(&rpyyarv_foreign_lock);
    rpyyarv_gil_release();
    rb_gc_disable();
    reacquire_rpython_gil();
}

static void
prepare_native_ractors(void)
{
    if (rpyyarv_native_gc_disabled) return;
    pthread_mutex_lock(&rpyyarv_native_lock);
    for (struct rpyyarv_native_method *entry = rpyyarv_native_methods;
            entry; entry = entry->next) {
        if (!entry->me && entry->klass != Qfalse) {
            entry->me = rb_rpyyarv_method_iseq(
                entry->klass, entry->mid, entry->iseq, entry->cref);
        }
    }
    pthread_mutex_unlock(&rpyyarv_native_lock);
    rpyyarv_native_gc_disabled = 1;
    rpyyarv_ractors_used = 1;
    rpyyarv_gil_release();
    rb_gc_disable();
    reacquire_rpython_gil();
}

static void
cancel_ractor_block(long handle)
{
    struct rpyyarv_pending_handle **link = &rpyyarv_pending_handles;
    struct rpyyarv_pending_handle *entry;

    pthread_mutex_lock(&rpyyarv_foreign_lock);
    while ((entry = *link) != NULL) {
        if (entry->handle == handle) {
            entry->unstarted--;
            rpyyarv_pending_ractor_blocks--;
            if (entry->unstarted == 0) {
                *link = entry->next;
                free(entry);
            }
            if (rpyyarv_pending_ractor_blocks == 0) rpyyarv_gc_pending = 1;
            break;
        }
        link = &entry->next;
    }
    pthread_mutex_unlock(&rpyyarv_foreign_lock);
}

void
rpyyarv_set_block_exit(int status, uintptr_t v)
{
    block_exit = status;
    block_exit_value = (VALUE)v;
}

int
rpyyarv_take_failure(void)
{
    int tag = failed_tag;
    failed_tag = 0;
    return tag;
}

static int enc_utf8 = -1;
static int enc_usascii = -1;
static int enc_ascii8bit = -1;

static void
ensure_enc_indices(void)
{
    if (enc_utf8 < 0) {
        enc_utf8 = rb_utf8_encindex();
        enc_usascii = rb_usascii_encindex();
        enc_ascii8bit = rb_ascii8bit_encindex();
    }
}

static void perm_roots_init(void);

static void
keep_advised_huge_pages(void)
{
#if defined(__linux__) && defined(PR_SET_THP_DISABLE)
#ifndef PR_THP_DISABLE_EXCEPT_ADVISED
#define PR_THP_DISABLE_EXCEPT_ADVISED (1 << 1)
#endif
    if (prctl(PR_GET_THP_DISABLE, 0, 0, 0, 0) == 1) {
        prctl(PR_SET_THP_DISABLE, 1, PR_THP_DISABLE_EXCEPT_ADVISED, 0, 0);
    }
#endif
}

#if defined(__linux__) && defined(MADV_HUGEPAGE) && defined(MADV_COLLAPSE)
#define HUGE_PAGE ((uintptr_t)2 << 20)

static uintptr_t advised_break;

static uintptr_t
last_huge_boundary(void)
{
    return (uintptr_t)sbrk(0) & ~(HUGE_PAGE - 1);
}

static void
start_advising_heap(void)
{
    advised_break = last_huge_boundary();
}

static void
advise_grown_heap(void)
{
    uintptr_t end = last_huge_boundary();
    if (advised_break == 0) return;
    if (end > advised_break) {
        void *start = (void *)advised_break;
        size_t size = end - advised_break;
        if (madvise(start, size, MADV_HUGEPAGE) == 0) {
            madvise(start, size, MADV_COLLAPSE);
        }
    }
    advised_break = end;
}
#else
static void start_advising_heap(void) {}
static void advise_grown_heap(void) {}
#endif

void *
rpyyarv_boot(int argc, char **argv, int *status_out, int wants_huge_pages)
{
    VALUE variable_in_this_stack_frame;

    setlocale(LC_CTYPE, "");

    ruby_sysinit(&argc, &argv);
    ruby_init_stack(&variable_in_this_stack_frame);
    ruby_init();
    if (wants_huge_pages) {
        keep_advised_huge_pages();
        start_advising_heap();
    }
    rpyyarv_main_thread = pthread_self();
    rpyyarv_main_thread_known = 1;

    void *n = ruby_options(argc, argv);

    int status = 0;
    if (!ruby_executable_node(n, &status)) {
        *status_out = status;
        return NULL;
    }
    ensure_enc_indices();
    perm_roots_init();
    rpyyarv_refresh_ec();
    *status_out = 0;
    return n;
}

int
rpyyarv_cleanup(int status)
{
    int result;
    if (!rpyyarv_ractors_used) return ruby_cleanup(status);
    rpyyarv_gil_release();
    rb_gc_enable();
    result = ruby_cleanup(status);
    rpyyarv_gil_acquire();
    return result;
}

static VALUE
getspecial(int t)
{
    VALUE backref = rb_backref_get();

    if (t == 0) return backref;
    if (!(t & 1)) return rb_reg_nth_match(t >> 1, backref);
    switch (t >> 1) {
      case '&': return rb_reg_last_match(backref);
      case '`': return rb_reg_match_pre(backref);
      case '\'': return rb_reg_match_post(backref);
      case '+': return rb_reg_match_last(backref);
      default: rb_bug("unexpected back-ref");
    }
}

struct funcallv_args {
    VALUE recv;
    ID    mid;
    int   argc;
    const VALUE *argv;
    int   kw;
};

static VALUE
funcallv_body(VALUE argp)
{
    struct funcallv_args *a = (struct funcallv_args *)argp;
    return rb_funcallv_kw(a->recv, a->mid, a->argc, a->argv, a->kw);
}

static VALUE
funcallv_caught(VALUE recv, ID mid, int argc, const VALUE *argv, int blocking,
                int kw)
{
    struct funcallv_args a = { recv, mid, argc, argv, kw };
    int state = 0;
    VALUE r;
    if (blocking) rpyyarv_gil_release();
    r = rpyyarv_protect_guest(funcallv_body, (VALUE)&a, &state);
    if (blocking) {
        reacquire_rpython_gil();
        collect_after_ractors();
    }
    return state ? RPYYARV_FAILED : r;
}

int
rpyyarv_cross_fault(void)
{
    int state = rb_rpyyarv_cross_take_state();
    note_failure(state);
    return state;
}

uintptr_t
rpyyarv_top_self(void)
{
    static VALUE top_self = Qundef;
    if (top_self == Qundef) {
        int state = 0;
        VALUE saved = rb_errinfo();
        VALUE v = rb_eval_string_protect("self", &state);
        if (state) {
            rb_rpyyarv_swap_errinfo(saved);
            return (uintptr_t)Qnil;
        }
        rb_gc_register_mark_object(v);
        top_self = v;
    }
    return (uintptr_t)top_self;
}

uintptr_t
rpyyarv_iseqw_new(const void *iseq)
{
    VALUE v = rb_iseqw_new((const struct rb_iseq_struct *)iseq);
    rb_gc_register_mark_object(v);
    return (uintptr_t)v;
}

uintptr_t
rpyyarv_iseq_children(uintptr_t parent)
{
    const rb_iseq_t *iseq = (const rb_iseq_t *)parent;
    const struct rb_iseq_constant_body *body = ISEQ_BODY(iseq);
    VALUE *code = rb_iseq_original_iseq((rb_iseq_t *)iseq);
    VALUE children = rb_ary_new();
    unsigned int i;

    if (body->catch_table) {
        for (i = 0; i < body->catch_table->size; i++) {
            const struct iseq_catch_table_entry *entry =
                UNALIGNED_MEMBER_PTR(body->catch_table, entries[i]);
            if (entry->iseq) rb_ary_push(children, (VALUE)entry->iseq);
        }
    }
    for (i = 0; i < body->iseq_size;) {
        VALUE insn = code[i];
        int len = insn_len(insn);
        const char *types = insn_op_types(insn);
        int j;
        for (j = 0; types[j]; j++) {
            if (types[j] == TS_ISEQ && code[i + j + 1]) {
                rb_ary_push(children, code[i + j + 1]);
            }
        }
        i += len;
    }
    return (uintptr_t)children;
}

static ID id_method_original_name;
static ID id_method_original_eq;
static ID id_method_original_eql;
static ID id_method_original_hash;

static VALUE
rpyyarv_method_eq(VALUE self, VALUE other)
{
    VALUE klass = rb_path2class("Method");
    if (rb_obj_class(other) != klass) return Qfalse;
    if (rb_funcall(self, id_method_original_name, 0) !=
        rb_funcall(other, id_method_original_name, 0)) return Qfalse;
    return rb_funcall(self, id_method_original_eq, 1, other);
}

static VALUE
rpyyarv_method_eql(VALUE self, VALUE other)
{
    VALUE klass = rb_path2class("Method");
    if (rb_obj_class(other) != klass) return Qfalse;
    if (rb_funcall(self, id_method_original_name, 0) !=
        rb_funcall(other, id_method_original_name, 0)) return Qfalse;
    return rb_funcall(self, id_method_original_eql, 1, other);
}

static VALUE
rpyyarv_method_hash(VALUE self)
{
    VALUE parts[2];
    parts[0] = rb_funcall(self, id_method_original_hash, 0);
    parts[1] = rb_funcall(self, id_method_original_name, 0);
    return rb_funcall(rb_ary_new_from_values(2, parts), rb_intern("hash"), 0);
}

void
rpyyarv_patch_method_equality(void)
{
    VALUE klass = rb_path2class("Method");
    id_method_original_name = rb_intern("original_name");
    id_method_original_eq = rb_intern("__rpyyarv_original_equal__");
    id_method_original_eql = rb_intern("__rpyyarv_original_eql__");
    id_method_original_hash = rb_intern("__rpyyarv_original_hash__");
    rb_alias(klass, id_method_original_eq, rb_intern("=="));
    rb_alias(klass, id_method_original_eql, rb_intern("eql?"));
    rb_alias(klass, id_method_original_hash, rb_intern("hash"));
    rb_define_method(klass, "==", rpyyarv_method_eq, 1);
    rb_define_method(klass, "eql?", rpyyarv_method_eql, 1);
    rb_define_method(klass, "hash", rpyyarv_method_hash, 0);
}

static void (*gc_mark_hook)(void);

static VALUE *weak_classes;
static long weak_len, weak_capa, weak_settled;
static VALUE *gone_classes;
static long gone_len, gone_capa;
static VALUE *draining_classes;
static long draining_len, draining_capa;
static int classes_gone_draining;
long rpyyarv_classes_gone_pending;
static void (*classes_gone_hook)(long);
static VALUE pin_probe = Qnil;
static VALUE sym_major_by;
static ID id_marked, id_pinned;

static void
push_value(VALUE **buf, long *len, long *capa, VALUE v)
{
    if (*len == *capa) {
        long n = *capa ? *capa * 2 : 256;
        VALUE *p = realloc(*buf, n * sizeof(VALUE));
        if (!p) rb_bug("rpyyarv: out of memory for a root list");
        *buf = p;
        *capa = n;
    }
    (*buf)[(*len)++] = v;
}

void
rpyyarv_weak_class_add(uintptr_t v)
{
    if (!classes_gone_hook) rb_bug("rpyyarv: weak class before its hook");
    push_value(&weak_classes, &weak_len, &weak_capa, (VALUE)v);
}

static int
gc_flag_p(VALUE obj, ID name)
{
    struct rb_gc_object_metadata_entry *e = rb_gc_object_metadata(obj);
    for (; e->name; e++) {
        if (e->name == name) return RTEST(e->val);
    }
    return 0;
}

static int
gc_major_p(void)
{
    return !NIL_P(rb_gc_latest_gc_info(sym_major_by));
}

long
rpyyarv_atomic_mark_epoch(void)
{
    static size_t seen;
    static int minor;
    size_t count;
    if (!sym_major_by || !rb_during_gc()) return 0;
    count = rb_gc_count();
    if (count != seen) {
        seen = count;
        minor = !gc_major_p();
    }
    return minor ? (long)count : 0;
}

static int
weak_classes_held_p(void)
{
    if (!gc_major_p() || !rb_rpyyarv_gc_hooks_run_p()) return 1;
    rb_gc_mark(pin_probe);
    return gc_flag_p(pin_probe, id_pinned);
}

static void
weak_classes_mark(void)
{
    long i;
    if (weak_len == 0 || !weak_classes_held_p()) return;
    i = 0;
    if (rpyyarv_atomic_mark_epoch() != 0) {
        while (weak_settled < weak_len &&
                RB_OBJ_PROMOTED_RAW(weak_classes[weak_settled]))
            weak_settled++;
        i = weak_settled;
    }
    for (; i < weak_len; i++) rb_gc_mark(weak_classes[i]);
}

static int
value_cmp(const void *a, const void *b)
{
    VALUE x = *(const VALUE *)a, y = *(const VALUE *)b;
    return x < y ? -1 : x > y;
}

static void
forget_native_methods(long from)
{
    struct rpyyarv_native_method *entry;
    long count = gone_len - from;
    if (count <= 0) return;
    qsort(gone_classes + from, (size_t)count, sizeof(VALUE), value_cmp);
    for (entry = rpyyarv_native_methods; entry; entry = entry->next) {
        st_data_t key = (st_data_t)entry->def;
        if (!bsearch(&entry->klass, gone_classes + from, (size_t)count,
                     sizeof(VALUE), value_cmp)) continue;
        entry->klass = Qfalse;
        if (rpyyarv_native_by_def) {
            st_delete(rpyyarv_native_by_def, &key, NULL);
        }
    }
}

static void
weak_classes_sweep(VALUE tpval, void *data)
{
    long i, kept = 0, old_gone = gone_len;
    (void)tpval;
    (void)data;
    if (!gc_major_p()) return;
    for (i = 0; i < weak_len; i++) {
        VALUE k = weak_classes[i];
        if (gc_flag_p(k, id_marked)) weak_classes[kept++] = k;
        else push_value(&gone_classes, &gone_len, &gone_capa, k);
    }
    weak_len = kept;
    weak_settled = 0;
    if (gone_len == old_gone) return;
    forget_native_methods(old_gone);
    rpyyarv_classes_gone_pending = 1;
}

void
rpyyarv_flush_classes_gone(void)
{
    VALUE *tmp_buf;
    long tmp_capa;
    if (!classes_gone_hook || gone_len == 0 || classes_gone_draining) return;
    classes_gone_draining = 1;
    while (gone_len > 0) {
        tmp_buf = draining_classes;
        tmp_capa = draining_capa;
        draining_classes = gone_classes;
        draining_len = gone_len;
        draining_capa = gone_capa;
        gone_classes = tmp_buf;
        gone_len = 0;
        gone_capa = tmp_capa;
        rpyyarv_classes_gone_pending = 0;
        classes_gone_hook(draining_len);
    }
    classes_gone_draining = 0;
}

void
rpyyarv_set_classes_gone_hook(void (*fn)(long))
{
    VALUE tp;
    classes_gone_hook = fn;
    if (!NIL_P(pin_probe)) return;
    pin_probe = rb_obj_alloc(rb_cObject);
    rb_gc_register_mark_object(pin_probe);
    sym_major_by = ID2SYM(rb_intern("major_by"));
    id_marked = rb_intern("marked");
    id_pinned = rb_intern("pinned");
    (void)rb_gc_object_metadata(pin_probe);
    (void)rb_gc_latest_gc_info(sym_major_by);
    tp = rb_tracepoint_new(0, RUBY_INTERNAL_EVENT_GC_END_MARK,
                           weak_classes_sweep, NULL);
    rb_gc_register_mark_object(tp);
    rb_tracepoint_enable(tp);
}

static VALUE *load_pins;
static long load_len, load_capa;

static void pin_load_tree(VALUE v);

static int
pin_load_pair(VALUE key, VALUE val, VALUE unused)
{
    (void)unused;
    pin_load_tree(key);
    pin_load_tree(val);
    return ST_CONTINUE;
}

static void
pin_load_tree(VALUE v)
{
    long i;
    if (SPECIAL_CONST_P(v)) return;
    push_value(&load_pins, &load_len, &load_capa, v);
    if (RB_TYPE_P(v, T_ARRAY)) {
        for (i = 0; i < RARRAY_LEN(v); i++) pin_load_tree(RARRAY_AREF(v, i));
    }
    else if (RB_TYPE_P(v, T_HASH)) {
        rb_hash_foreach(v, pin_load_pair, 0);
    }
}

static void
gc_hook_dmark(void *unused)
{
    long i;
    (void)unused;
    advise_grown_heap();
    if (gc_mark_hook) gc_mark_hook();
    weak_classes_mark();
    for (i = 0; i < load_len; i++) rb_gc_mark(load_pins[i]);
}

static size_t
gc_hook_dsize(const void *unused)
{
    (void)unused;
    return 0;
}

static const rb_data_type_t gc_hook_type = {
    "rpyyarv/gc_mark_hook",
    { gc_hook_dmark, NULL, gc_hook_dsize, NULL, { NULL } },
    0, 0, 0,
};

static int gc_hook_payload;
static VALUE gc_hook_obj = Qnil;

#define ROOT_CARD_SLOTS 1024
#define ROOT_CARDS 128

struct root_set {
    VALUE *slots;
    long len, capa, cards, free;
};

struct root_card {
    struct root_set *set;
    long index;
    VALUE owner;
};

static struct root_set perm_barriered = { NULL, 0, 0, ROOT_CARDS, -1 };
static struct root_set perm_unbarriered = { NULL, 0, 0, 1, -1 };
static struct root_card perm_cards[ROOT_CARDS + 1];
static int perm_roots_ready;
static ID id_wb_protected;

static struct root_card *
root_card_of(struct root_set *set, long slot)
{
    if (set == &perm_unbarriered) return &perm_cards[ROOT_CARDS];
    slot /= ROOT_CARD_SLOTS;
    return &perm_cards[slot < ROOT_CARDS ? slot : ROOT_CARDS - 1];
}

static void
root_card_dmark(void *p)
{
    const struct root_card *card = p;
    const struct root_set *set = card->set;
    long i = card->index * ROOT_CARD_SLOTS, end = i + ROOT_CARD_SLOTS;
    if (card->index == set->cards - 1 || end > set->len) end = set->len;
    for (; i < end; i++) {
        VALUE v = set->slots[i];
        if (!SPECIAL_CONST_P(v)) rb_gc_mark(v);
    }
}

static size_t
root_card_dsize(const void *p)
{
    const struct root_card *card = p;
    return card->index == 0 ? (size_t)card->set->capa * sizeof(VALUE) : 0;
}

static const rb_data_type_t root_card_type = {
    "rpyyarv/root_card",
    { root_card_dmark, NULL, root_card_dsize, NULL, { NULL } },
    0, 0, RUBY_TYPED_WB_PROTECTED,
};

static void
perm_roots_init(void)
{
    int i;
    if (perm_roots_ready) return;
    perm_roots_ready = 1;
    id_wb_protected = rb_intern("wb_protected");
    for (i = 0; i <= ROOT_CARDS; i++) {
        struct root_card *card = &perm_cards[i];
        card->set = i < ROOT_CARDS ? &perm_barriered : &perm_unbarriered;
        card->index = i < ROOT_CARDS ? i : 0;
        card->owner = TypedData_Wrap_Struct(0, &root_card_type, card);
        rb_gc_register_mark_object(card->owner);
    }
}

long
rpyyarv_perm_root_add(uintptr_t v)
{
    VALUE val = (VALUE)v;
    struct root_set *set = &perm_barriered;
    long slot;
    if (!SPECIAL_CONST_P(val) && !gc_flag_p(val, id_wb_protected))
        set = &perm_unbarriered;
    slot = set->free;
    if (slot >= 0) {
        set->free = FIX2LONG(set->slots[slot]);
    }
    else {
        slot = set->len;
        push_value(&set->slots, &set->len, &set->capa, val);
    }
    set->slots[slot] = val;
    if (!SPECIAL_CONST_P(val))
        RB_OBJ_WRITTEN(root_card_of(set, slot)->owner, Qundef, val);
    return slot << 1 | (set == &perm_unbarriered);
}

void
rpyyarv_perm_root_clear(long root)
{
    struct root_set *set = root & 1 ? &perm_unbarriered : &perm_barriered;
    long slot = root >> 1;
    if (slot < 0 || slot >= set->len)
        rb_bug("rpyyarv: perm root %ld out of range (len=%ld)", slot, set->len);
    set->slots[slot] = LONG2FIX(set->free);
    set->free = slot;
}

void
rpyyarv_gc_set_mark_hook(void (*fn)(void))
{
    perm_roots_init();
    gc_mark_hook = fn;
    if (fn == NULL) return;
    if (!NIL_P(gc_hook_obj)) return;

    gc_hook_obj = TypedData_Wrap_Struct(0, &gc_hook_type, &gc_hook_payload);
    rb_gc_register_address(&gc_hook_obj);
}

static VALUE
call_super_method(VALUE m, VALUE recv, int argc, const VALUE *argv, int kw,
                  VALUE proc)
{
    VALUE args[argc + 1];
    args[0] = recv;
    for (int i = 0; i < argc; i++) args[i + 1] = argv[i];
    return rb_funcall_with_block_kw(m, rb_intern("bind_call"), argc + 1, args,
                                    proc ? proc : Qnil, kw);
}

#define RPYYARV_SHAPE_MAX_DEPTH 256

static int
place_of_slot(shape_id_t shape_id, attr_index_t slot)
{
    return slot | (RPYYARV_SHAPE_IN_HEAP_P(shape_id) ? RPYYARV_SLOT_IN_HEAP : 0);
}

static int
shape_iv_index(shape_id_t shape_id, ID id)
{
    if (shape_id == INVALID_SHAPE_ID) return -2;
    if (rb_shape_too_complex_p(shape_id)) return -2;

    rb_shape_t *shape = RSHAPE(shape_id);
    int depth = 0;
    while (RPYYARV_SHAPE_PARENT(shape) != INVALID_SHAPE_ID) {
        if (++depth > RPYYARV_SHAPE_MAX_DEPTH) return -2;
        if (shape->type == SHAPE_IVAR && shape->edge_name == id) {
            if (shape->next_field_index == 0) return -2;
            return place_of_slot(shape_id, shape->next_field_index - 1);
        }
        shape = RSHAPE(RPYYARV_SHAPE_PARENT(shape));
    }
    return -1;
}

static int
shape_add_ivar_slot(shape_id_t before, shape_id_t after, ID id)
{
    if (before == INVALID_SHAPE_ID || after == INVALID_SHAPE_ID) return -1;
    if (rb_shape_too_complex_p(before)) return -1;
    if (rb_shape_too_complex_p(after)) return -1;
    if (!RPYYARV_IV_RAW_ADD_P(before)) return -1;
    if (!RSHAPE_DIRECT_CHILD_P(before, after)) return -1;

    rb_shape_t *shape = RSHAPE(after);
    if (shape->type != SHAPE_IVAR || shape->edge_name != id) return -1;
    if (shape->next_field_index != RSHAPE_LEN(before) + 1) return -1;

    attr_index_t slot = shape->next_field_index - 1;
    if (slot >= RSHAPE_CAPACITY(before)) return -1;
    return place_of_slot(before, slot);
}

static rpyyarv_block_fn block_callback;

static void block_escaped(VALUE procval);

#define PROC_POOL_MAX 32
static VALUE proc_pool[PROC_POOL_MAX];
static int n_proc_pool;

void
rpyyarv_set_block_callback(rpyyarv_block_fn fn)
{
    static int rooted;
    int i;
    block_callback = fn;
    rb_rpyyarv_set_escape_hook(fn ? block_escaped : NULL);
    for (i = 0; !rooted && i < PROC_POOL_MAX; i++)
        rb_gc_register_address(&proc_pool[i]);
    rooted = 1;
}

typedef struct {
    long *at;
    int n, cap;
} index_list_t;

static void
index_list_push(index_list_t *list, long index)
{
    if (list->n == list->cap) {
        int cap = list->cap ? list->cap * 2 : 64;
        long *grown = realloc(list->at, cap * sizeof(long));
        if (!grown) return;
        list->at = grown;
        list->cap = cap;
    }
    list->at[list->n++] = index;
}

static long
index_list_pop(index_list_t *list)
{
    return list->n ? list->at[--list->n] : -1;
}

static index_list_t dead_handles, dead_jumps;

static void
handle_owner_dfree(void *p)
{
    index_list_push(&dead_handles, (long)(uintptr_t)p - 1);
}

struct jump_owner {
    long index;
    VALUE value;
};

static void
jump_owner_dmark(void *p)
{
    rb_gc_mark(((struct jump_owner *)p)->value);
}

static void
jump_owner_dfree(void *p)
{
    long index = ((struct jump_owner *)p)->index;
    if (index >= 0) index_list_push(&dead_jumps, index);
    xfree(p);
}

static const rb_data_type_t jump_owner_type = {
    "rpyyarv/jump",
    { jump_owner_dmark, jump_owner_dfree, 0 },
    0, 0, RUBY_TYPED_FREE_IMMEDIATELY
};

uintptr_t
rpyyarv_jump_new(int tag, long index, uintptr_t value)
{
    struct jump_owner *p;
    VALUE owner = TypedData_Make_Struct(0, struct jump_owner,
                                        &jump_owner_type, p);
    p->index = index;
    p->value = (VALUE)value;
    return (uintptr_t)rb_rpyyarv_jump_new(tag, owner);
}

long
rpyyarv_jump_take(uintptr_t errinfo)
{
    struct jump_owner *p;
    VALUE owner = rb_rpyyarv_jump_owner((VALUE)errinfo);
    long index;

    if (owner == Qundef) return -1;
    p = RTYPEDDATA_GET_DATA(owner);
    index = p->index;
    p->index = -1;
    return index;
}

long
rpyyarv_pop_dead_jump(void)
{
    return index_list_pop(&dead_jumps);
}

static rpyyarv_fiber_save_fn fiber_park_callback;
static rpyyarv_fiber_arrive_fn fiber_unpark_callback;
static rpyyarv_fiber_born_fn fiber_born_callback;
static rpyyarv_fiber_key_fn fiber_died_callback;
static long *foreign_dead_fibers;
static int n_foreign_dead, cap_foreign_dead;
static void **fiber_ss_base;
static void **fiber_ss_top;

static void
fiber_park(long key)
{
    rpyyarv_cached_ec = NULL;
    char *buf = fiber_park_callback(key);
    char *base = (char *)*fiber_ss_base;
    long len = (char *)*fiber_ss_top - base;
    if (!buf) rb_fatal("rpyyarv: out of memory saving a fiber's shadowstack");
    *(long *)buf = len;
    memcpy(buf + sizeof(long), base, (size_t)len);
    *fiber_ss_top = base;
}

static void
fiber_unpark(long key, long stack_base, long stack_size)
{
    rpyyarv_cached_ec = NULL;
    char *buf = fiber_unpark_callback(key, stack_base, stack_size);
    char *base = (char *)*fiber_ss_base;
    long len;
    if (!buf) return;
    len = *(long *)buf;
    memcpy(base, buf + sizeof(long), (size_t)len);
    *fiber_ss_top = base + len;
    *(long *)buf = 0;
}

static void
fiber_born(long key, long stack_base, long stack_size)
{
    rpyyarv_cached_ec = NULL;
    fiber_born_callback(key, stack_base, stack_size);
}

static void
fiber_died(long key)
{
    int n, i;
    long *keys = NULL;
    pthread_mutex_lock(&rpyyarv_foreign_lock);
    if (rpyyarv_main_thread_known &&
            !pthread_equal(pthread_self(), rpyyarv_main_thread)) {
        if (n_foreign_dead == cap_foreign_dead) {
            int cap = cap_foreign_dead ? cap_foreign_dead * 2 : 16;
            long *grown = realloc(foreign_dead_fibers, cap * sizeof(long));
            if (grown) {
                foreign_dead_fibers = grown;
                cap_foreign_dead = cap;
            }
        }
        if (n_foreign_dead < cap_foreign_dead)
            foreign_dead_fibers[n_foreign_dead++] = key;
        pthread_mutex_unlock(&rpyyarv_foreign_lock);
        return;
    }
    n = n_foreign_dead;
    if (n) {
        keys = foreign_dead_fibers;
        foreign_dead_fibers = NULL;
        n_foreign_dead = cap_foreign_dead = 0;
    }
    pthread_mutex_unlock(&rpyyarv_foreign_lock);
    for (i = 0; i < n; i++) fiber_died_callback(keys[i]);
    free(keys);
    fiber_died_callback(key);
}

void
rpyyarv_set_fiber_hooks(rpyyarv_fiber_save_fn park, rpyyarv_fiber_arrive_fn unpark,
                        rpyyarv_fiber_born_fn born, rpyyarv_fiber_key_fn died,
                        rpyyarv_fiber_key_fn mark,
                        void **base_slot, void **top_slot)
{
    static rb_rpyyarv_fiber_hooks_t hooks;
    fiber_park_callback = park;
    fiber_unpark_callback = unpark;
    fiber_ss_base = base_slot;
    fiber_ss_top = top_slot;
    fiber_born_callback = born;
    hooks.park = fiber_park;
    hooks.unpark = fiber_unpark;
    hooks.born = fiber_born;
    fiber_died_callback = died;
    hooks.died = fiber_died;
    hooks.mark = mark;
    rb_rpyyarv_set_fiber_hooks(&hooks);
}

static rpyyarv_handle_mark_fn handle_mark_callback;

void
rpyyarv_set_handle_mark_callback(rpyyarv_handle_mark_fn fn)
{
    handle_mark_callback = fn;
}

static void
handle_owner_dmark(void *p)
{
    if (p && handle_mark_callback)
        handle_mark_callback((long)(uintptr_t)p - 1);
}

static const rb_data_type_t handle_owner_type = {
    "rpyyarv/block_handle",
    { handle_owner_dmark, handle_owner_dfree, 0 },
    0, 0, RUBY_TYPED_FREE_IMMEDIATELY | RUBY_TYPED_FROZEN_SHAREABLE
};

static VALUE block_self_sentinel = Qnil;

static VALUE
sentinel_self(void)
{
    if (NIL_P(block_self_sentinel)) {
        block_self_sentinel = rb_obj_alloc(rb_cBasicObject);
        rb_obj_freeze(block_self_sentinel);
        rb_gc_register_mark_object(block_self_sentinel);
    }
    return block_self_sentinel;
}

#define OWNER_ESCAPED FL_USER5
static VALUE block_yielder(RB_BLOCK_CALL_FUNC_ARGLIST(yielded, arg));

static void
block_escaped(VALUE procval)
{
    VALUE owner = rb_rpyyarv_ifunc_data(procval,
                                        (rb_block_call_func_t)block_yielder);
    if (owner != Qundef && RB_TYPE_P(owner, T_DATA))
        FL_SET_RAW(owner, OWNER_ESCAPED);
}

static int
enter_guest(long handle)
{
    int acquired;
    rpyyarv_cached_ec = NULL;
    acquired = enter_rpython(handle);
    rpyyarv_maybe_flush_classes_gone();
    return acquired;
}

static VALUE
leave_guest(int acquired, int status, VALUE result, VALUE err)
{
    leave_rpython(acquired);
    if (status == RPYYARV_TRAMP_OK) return result;
    if (status == RPYYARV_TRAMP_RAISE) rb_exc_raise(err);
    if (status >= RPYYARV_TRAMP_JUMP)
        rb_rpyyarv_resume_jump(status - RPYYARV_TRAMP_JUMP, err);
    rb_exc_raise(rb_exc_new_str(rb_eNotImpError, err));
}

static long
callback_handle(VALUE callback_arg)
{
    if (FIXNUM_P(callback_arg)) return (long)FIX2LONG(callback_arg);
    return (long)(uintptr_t)RTYPEDDATA_DATA(callback_arg) - 1;
}

static VALUE
block_yielder(RB_BLOCK_CALL_FUNC_ARGLIST(yielded, callback_arg))
{
    VALUE buf[RPYYARV_MAX_ARGC];
    int i, n = argc;
    VALUE r, here, err;
    VALUE bowner = Qnil, bproc = Qnil;
    ID bmid = 0;
    long handle;
    int acquired, status;

    (void)yielded;
    if (!block_callback) return Qnil;
    handle = callback_handle(callback_arg);
    acquired = enter_guest(handle);
    if (n < 0) n = 0;
    if (n > RPYYARV_MAX_ARGC) n = RPYYARV_MAX_ARGC;
    if (n <= 2) {
        if (n > 0) buf[0] = argv[0];
        if (n > 1) buf[1] = argv[1];
    }
    else {
        for (i = 0; i < n; i++) buf[i] = argv[i];
    }
    here = rb_current_receiver();
    if ((FIXNUM_P(callback_arg) ||
         FL_TEST_RAW(callback_arg, OWNER_ESCAPED)) &&
        rb_rpyyarv_frame_bmethod(&bowner, &bmid, &bproc) &&
        rb_rpyyarv_ifunc_data(bproc, block_yielder) != callback_arg) {
        bowner = Qnil;
        bmid = 0;
    }
    r = (VALUE)block_callback(handle, n, (uintptr_t *)buf, (uintptr_t)here,
                              (uintptr_t)bowner, (uintptr_t)bmid,
                              (uintptr_t)blockarg,
                              rb_keyword_given_p() ? 1 : 0);
    status = block_exit;
    err = Qnil;
    if (status != RPYYARV_TRAMP_OK) {
        err = block_exit_value;
        block_exit = RPYYARV_TRAMP_OK;
        block_exit_value = Qnil;
    }
    return leave_guest(acquired, status, r, err);
}

static VALUE
lend_handle_proc(long handle, int pooled, VALUE *owner_out)
{
    VALUE proc, owner;
    if (pooled && n_proc_pool) {
        proc = proc_pool[--n_proc_pool];
        proc_pool[n_proc_pool] = Qfalse;
        owner = rb_rpyyarv_ifunc_data(proc, (rb_block_call_func_t)block_yielder);
        RTYPEDDATA_DATA(owner) = (void *)(uintptr_t)(handle + 1);
        rb_rpyyarv_proc_rebind(proc);
    }
    else {
        owner = TypedData_Wrap_Struct(0, &handle_owner_type,
                                      (void *)(uintptr_t)(handle + 1));
        proc = rb_rpyyarv_proc_new(block_yielder, owner, sentinel_self());
    }
    *owner_out = owner;
    return proc;
}

static void
settle_lent_proc(VALUE owner, VALUE proc)
{
    if (owner && !FL_TEST_RAW(owner, OWNER_ESCAPED)) {
        handle_owner_dfree(RTYPEDDATA_DATA(owner));
        RTYPEDDATA_DATA(owner) = NULL;
        if (proc && n_proc_pool < PROC_POOL_MAX)
            proc_pool[n_proc_pool++] = proc;
    }
}

struct blockcall_args {
    VALUE recv;
    ID    mid;
    int   argc;
    const VALUE *argv;
    long  handle;
    const void *native_iseq;
    const void *native_cref;
    int   kw_splat;
    int   ractor_new;
    VALUE owner;
    VALUE proc;
    VALUE klass;
    const void *cme;
};

static VALUE
call_with_block_body(VALUE argp)
{
    struct blockcall_args *a = (struct blockcall_args *)argp;
    if (a->recv == rb_cRactor && a->mid == rb_intern("new") &&
            a->native_iseq) {
        VALUE proc = native_proc_for(a->native_iseq, a->native_cref);
        return rb_rpyyarv_call_with_proc_kw(a->recv, a->mid, a->argc,
                                            a->argv, proc, a->kw_splat, 0);
    }
    a->proc = lend_handle_proc(a->handle, !a->ractor_new, &a->owner);
    if (a->cme && !a->ractor_new) {
        return rb_rpyyarv_enter_entry(a->recv, a->mid, a->klass, a->cme,
                                      a->argc, a->argv, a->kw_splat,
                                      a->proc);
    }
    return rb_rpyyarv_call_with_proc_kw(a->recv, a->mid, a->argc, a->argv,
                                        a->proc, a->kw_splat, 0);
}

static VALUE
call_with_block(VALUE recv, ID mid, int argc, const VALUE *argv, long handle,
                const void *native_iseq, const void *native_cref, int kw,
                VALUE klass, const void *cme)
{
    int ractor_new = recv == rb_cRactor && mid == rb_intern("new");
    struct blockcall_args a = {
        recv, mid, argc, argv, handle, native_iseq, native_cref, kw,
        ractor_new, 0, 0, klass, cme };
    int state = 0;
    VALUE r;

    if (ractor_new && native_iseq) prepare_native_ractors();
    if (ractor_new && !native_iseq) prepare_ractor_block(handle);
    r = rpyyarv_protect_guest(call_with_block_body, (VALUE)&a, &state);
    if (ractor_new && native_iseq && !state) remember_native_ractor(r);
    if (ractor_new && !native_iseq && state) cancel_ractor_block(handle);
    if (!ractor_new) settle_lent_proc(a.owner, a.proc);
    return state ? RPYYARV_FAILED : r;
}

struct cross_lend {
    long handle;
    VALUE owner;
    VALUE proc;
};

static VALUE
cross_lend_proc(void *p)
{
    struct cross_lend *l = p;
    l->proc = lend_handle_proc(l->handle, 1, &l->owner);
    return l->proc;
}

struct super_lent_args {
    VALUE recv;
    ID    mid;
    VALUE klass;
    const void *cme;
    VALUE m;
    int   argc;
    const VALUE *argv;
    int   kw_splat;
    long  handle;
    VALUE owner;
    VALUE proc;
};

static VALUE
call_super_lent_body(VALUE argp)
{
    struct super_lent_args *p = (struct super_lent_args *)argp;
    p->proc = lend_handle_proc(p->handle, 1, &p->owner);
    if (p->cme) {
        VALUE r = rb_rpyyarv_enter_super(p->recv, p->mid, p->klass, p->cme,
                                         p->argc, p->argv, p->kw_splat,
                                         p->proc);
        if (!UNDEF_P(r)) return r;
    }
    if (NIL_P(p->m)) return Qundef;
    return call_super_method(p->m, p->recv, p->argc, p->argv, p->kw_splat,
                             p->proc);
}

static VALUE
call_super_lent(VALUE recv, ID mid, VALUE klass, const void *cme, VALUE m,
                int argc, const VALUE *argv, int kw, long handle)
{
    struct super_lent_args a = {
        recv, mid, klass, cme, m, argc, argv, kw, handle, 0, 0 };
    int state = 0;
    VALUE r = rpyyarv_protect_guest(call_super_lent_body, (VALUE)&a, &state);
    settle_lent_proc(a.owner, a.proc);
    return state ? RPYYARV_FAILED : r;
}

static rpyyarv_tramp_fn tramp_callback;

void
rpyyarv_set_trampoline_callback(rpyyarv_tramp_fn fn)
{
    tramp_callback = fn;
    rb_rpyyarv_set_iseq_hook(fn ? native_iseq_for : NULL);
}

static VALUE
rpyyarv_trampoline(int argc, VALUE *argv, VALUE self)
{
    ID mid = rb_frame_this_func();
    VALUE owner = rb_rpyyarv_frame_owner();
    uintptr_t defkey = (uintptr_t)rb_rpyyarv_frame_method_def();
    VALUE blockproc = rb_block_given_p() ? rb_block_proc() : Qnil;
    int kw = rb_keyword_given_p() ? 1 : 0;
    int status = RPYYARV_TRAMP_OK;
    VALUE err = Qnil;
    VALUE r;
    int acquired;

    if (foreign_thread_p()) {
        const void *native_me = native_me_for(defkey);
        if (native_me) {
            return rb_rpyyarv_call_method_iseq(
                self, native_me, argc, argv, blockproc,
                kw ? RB_PASS_KEYWORDS : RB_NO_KEYWORDS);
        }
    }

    if (!tramp_callback) {
        rb_raise(rb_eRuntimeError, "rpyyarv: no trampoline callback");
    }
    acquired = enter_guest(-1);
    r = (VALUE)tramp_callback((uintptr_t)self, (uintptr_t)mid,
                              (uintptr_t)owner, defkey, argc,
                              (uintptr_t *)argv, (uintptr_t)blockproc, kw,
                              &status, (uintptr_t *)&err);
    return leave_guest(acquired, status, r, err);
}

static VALUE
define_method(VALUE klass, ID mid, int visibility, const void *native_iseq,
              const void *native_cref)
{
    const void *def = rb_rpyyarv_add_cfunc(
        klass, mid, RUBY_METHOD_FUNC(rpyyarv_trampoline),
        visibility == 2 ? METHOD_VISI_PROTECTED :
        (visibility == 1 ? METHOD_VISI_PRIVATE : METHOD_VISI_PUBLIC));
    if (native_iseq) {
        struct rpyyarv_native_method *entry = malloc(sizeof(*entry));
        if (!entry) rb_memerror();
        entry->def = def;
        entry->klass = klass;
        entry->mid = mid;
        entry->iseq = native_iseq;
        entry->cref = native_cref;
        entry->me = NULL;
        pthread_mutex_lock(&rpyyarv_native_lock);
        entry->next = rpyyarv_native_methods;
        rpyyarv_native_methods = entry;
        if (!rpyyarv_native_by_def) rpyyarv_native_by_def = st_init_numtable();
        st_insert(rpyyarv_native_by_def, (st_data_t)def,
                  (st_data_t)native_iseq);
        pthread_mutex_unlock(&rpyyarv_native_lock);
    }
    return (VALUE)def;
}

long
rpyyarv_proc_handle(uintptr_t v)
{
    VALUE data = rb_rpyyarv_ifunc_data((VALUE)v,
                                       (rb_block_call_func_t)block_yielder);
    if (data == Qundef) return -1;
    if (FIXNUM_P(data)) return (long)FIX2LONG(data);
    if (RB_TYPE_P(data, T_DATA)) {
        return (long)(uintptr_t)RTYPEDDATA_DATA(data) - 1;
    }
    return -1;
}

uintptr_t
rpyyarv_take_errinfo(void)
{
    return rb_rpyyarv_swap_errinfo(Qnil);
}

static VALUE
str_casecmp_ascii(VALUE s1, VALUE s2)
{
    const char *p1, *p2;
    long l1, l2, i, n;
    if (!RB_TYPE_P(s1, T_STRING) || !RB_TYPE_P(s2, T_STRING))
        return Qundef;
    if (rb_enc_str_coderange(s1) != ENC_CODERANGE_7BIT ||
        rb_enc_str_coderange(s2) != ENC_CODERANGE_7BIT)
        return Qundef;
    p1 = RSTRING_PTR(s1); p2 = RSTRING_PTR(s2);
    l1 = RSTRING_LEN(s1); l2 = RSTRING_LEN(s2);
    n = l1 < l2 ? l1 : l2;
    for (i = 0; i < n; i++) {
        int c1 = p1[i], c2 = p2[i];
        if (c1 >= 'A' && c1 <= 'Z') c1 += 32;
        if (c2 >= 'A' && c2 <= 'Z') c2 += 32;
        if (c1 != c2) return INT2FIX(c1 < c2 ? -1 : 1);
    }
    if (l1 != l2) return INT2FIX(l1 < l2 ? -1 : 1);
    return INT2FIX(0);
}

static VALUE
str_change_case(VALUE s, int up, int bang)
{
    long i, len;
    char *p;
    int changed = 0;
    if (!RB_TYPE_P(s, T_STRING)) return Qundef;
    if (rb_enc_str_coderange(s) != ENC_CODERANGE_7BIT)
        return Qundef;
    if (bang && !RPYYARV_STR_WRITABLE(s)) return Qundef;
    if (!bang) s = rb_str_dup(s);
    rb_str_modify(s);
    p = RSTRING_PTR(s);
    len = RSTRING_LEN(s);
    for (i = 0; i < len; i++) {
        char c = p[i];
        if (up ? (c >= 'a' && c <= 'z') : (c >= 'A' && c <= 'Z')) {
            p[i] = up ? c - 32 : c + 32;
            changed = 1;
        }
    }
    if (bang && !changed) return Qnil;
    return s;
}

static rb_encoding *
str_pair_enc(VALUE s, VALUE t)
{
    rb_encoding *es = rb_enc_get(s), *et = rb_enc_get(t);
    if (es == et) return es;
    if (!rb_enc_asciicompat(es) || !rb_enc_asciicompat(et)) return NULL;
    if (rb_enc_str_coderange(t) == ENC_CODERANGE_7BIT) return es;
    if (rb_enc_str_coderange(s) == ENC_CODERANGE_7BIT) return et;
    return NULL;
}

static VALUE
check_to_array(VALUE v)
{
    return rb_check_convert_type(v, T_ARRAY, "Array", "to_a");
}

extern VALUE rb_mRubyVMFrozenCore;

static VALUE
str_append(VALUE s, VALUE o)
{
    if (!RB_TYPE_P(s, T_STRING) || !RPYYARV_STR_WRITABLE(s)) return Qundef;
    if (RB_UNLIKELY(enc_utf8 < 0)) ensure_enc_indices();
    if (RB_FIXNUM_P(o)) {
        long n = FIX2LONG(o);
        char c;
        if (n < 0 || n > 0xff) return Qundef;
        if (ENCODING_GET(s) != enc_ascii8bit) return Qundef;
        c = (char)n;
        return rb_str_cat(s, &c, 1);
    }
    if (!RB_TYPE_P(o, T_STRING)) return Qundef;
    if (ENCODING_GET(s) != ENCODING_GET(o)) {
        int e = ENCODING_GET(s);
        if (e != enc_utf8 && e != enc_usascii &&
            e != enc_ascii8bit)
            return Qundef;
        if (rb_enc_str_coderange(o) != ENC_CODERANGE_7BIT)
            return Qundef;
    }
    return rb_str_buf_append(s, o);
}

static VALUE
str_concat_slow(int n, const VALUE *parts)
{
    long len = 1;
    VALUE str;
    int i;

    if (n == 1) return rb_str_resurrect(parts[0]);
    for (i = 0; i < n; i++) len += RSTRING_LEN(parts[i]);
    str = rb_str_buf_new(len);
    rb_enc_copy(str, parts[0]);
    for (i = 0; i < n; i++) {
        VALUE v = parts[i];
        int encidx = ENCODING_GET(v);
        rb_str_buf_append(str, v);
        if (encidx != enc_usascii &&
            ENCODING_GET_INLINED(str) == enc_usascii)
            rb_enc_set_index(str, encidx);
    }
    return str;
}

static inline int
fast_enc_p(int e)
{
    return e == enc_utf8 || e == enc_usascii || e == enc_ascii8bit;
}

static VALUE
str_concat_fast(int n, const VALUE *parts)
{
    int i, res_enc = -1, res_cr = ENC_CODERANGE_7BIT;
    long total_len = 0;
    if (n == 0) return rb_str_new(0, 0);
    if (n == 1) {
        if (SPECIAL_CONST_P(parts[0]) || !RB_TYPE_P(parts[0], T_STRING))
            return Qundef;
        return rb_str_resurrect(parts[0]);
    }
    if (RB_UNLIKELY(enc_utf8 < 0)) ensure_enc_indices();
    for (i = 0; i < n; i++) {
        VALUE v = parts[i];
        if (SPECIAL_CONST_P(v) || !RB_TYPE_P(v, T_STRING)) return Qundef;
        long len = RSTRING_LEN(v);
        if (len < 0 || len > (LONG_MAX / 2) - total_len) return Qundef;
        total_len += len;
        int e = ENCODING_GET(v);
        if (!fast_enc_p(e)) return Qundef;
        int cr = ENC_CODERANGE(v);
        if (i == 0) {
            res_enc = e;
            res_cr = len ? cr : ENC_CODERANGE_7BIT;
        }
        else if (e == res_enc) {
            if (len) {
                if (res_cr == ENC_CODERANGE_7BIT)
                    res_cr = cr;
                else if (res_cr == ENC_CODERANGE_VALID) {
                    if (!ENC_CODERANGE_CLEAN_P(cr)) res_cr = cr;
                }
                else {
                    res_cr = ENC_CODERANGE_UNKNOWN;
                }
            }
        }
        else {
            if (len && cr == ENC_CODERANGE_UNKNOWN)
                cr = rb_enc_str_coderange(v);
            if (len == 0 || cr == ENC_CODERANGE_7BIT) {
                if (res_enc == enc_usascii) {
                    res_enc = e;
                    if (res_cr != ENC_CODERANGE_7BIT)
                        res_cr = ENC_CODERANGE_UNKNOWN;
                }
            }
            else if (res_cr == ENC_CODERANGE_7BIT) {
                res_enc = e;
                res_cr = cr;
            }
            else {
                return Qundef;
            }
        }
    }
    VALUE str = rb_str_new(NULL, total_len);
    char *dst = RSTRING_PTR(str);
    for (i = 0; i < n; i++) {
        long len = RSTRING_LEN(parts[i]);
        if (len) {
            memcpy(dst, RSTRING_PTR(parts[i]), len);
            dst += len;
        }
    }
    ENCODING_CODERANGE_SET(str, res_enc,
                           total_len ? res_cr : ENC_CODERANGE_7BIT);
    return str;
}

static VALUE
str_tr1(VALUE s, VALUE f, VALUE t)
{
    VALUE out;
    char *p, cf, ct;
    long i, len;
    if (!RB_TYPE_P(s, T_STRING) || !RB_TYPE_P(f, T_STRING) ||
        !RB_TYPE_P(t, T_STRING))
        return Qundef;
    if (RSTRING_LEN(f) != 1 || RSTRING_LEN(t) != 1)
        return Qundef;
    cf = RSTRING_PTR(f)[0];
    ct = RSTRING_PTR(t)[0];
    if (cf == '^' || cf == '-' || cf == '\\' ||
        ct == '^' || ct == '-' || ct == '\\')
        return Qundef;
    if (rb_enc_str_coderange(s) != ENC_CODERANGE_7BIT ||
        (unsigned char)cf > 127 || (unsigned char)ct > 127)
        return Qundef;
    out = rb_str_dup(s);
    rb_str_modify(out);
    p = RSTRING_PTR(out);
    len = RSTRING_LEN(out);
    for (i = 0; i < len; i++) {
        if (p[i] == cf) p[i] = ct;
    }
    return out;
}

static VALUE
str_index_of(VALUE s, VALUE n)
{
    const char *ps, *pn, *found;
    long ls, ln;
    if (!RB_TYPE_P(s, T_STRING) || !RB_TYPE_P(n, T_STRING))
        return Qundef;
    if (rb_enc_str_coderange(s) != ENC_CODERANGE_7BIT ||
        rb_enc_str_coderange(n) != ENC_CODERANGE_7BIT)
        return Qundef;
    ps = RSTRING_PTR(s); ls = RSTRING_LEN(s);
    pn = RSTRING_PTR(n); ln = RSTRING_LEN(n);
    if (ln == 0) return INT2FIX(0);
    if (ln > ls) return Qnil;
    found = memmem(ps, ls, pn, ln);
    if (!found) return Qnil;
    return LONG2FIX((long)(found - ps));
}

static OnigPosition
matchp_search(regex_t *reg, VALUE str, struct re_registers *regs, void *args_v)
{
    const char *ptr;
    long len;
    (void)args_v;
    RSTRING_GETMEM(str, ptr, len);
    return onig_search(reg, (const UChar *)ptr, (const UChar *)(ptr + len),
                       (const UChar *)ptr, (const UChar *)(ptr + len),
                       regs, ONIG_OPTION_NONE);
}

static int
hash_keys_fast_i(VALUE key, VALUE val, VALUE out)
{
    (void)val;
    rb_ary_push(out, key);
    return ST_CONTINUE;
}

static VALUE
hash_keys_fast(VALUE h)
{
    VALUE out = rb_ary_new_capa((long)rb_hash_size_num(h));
    rb_hash_foreach(h, hash_keys_fast_i, out);
    return out;
}

static VALUE
ary_flatten_bang1(VALUE a)
{
    VALUE out;
    long i, n, j, m;
    int any_array = 0, any_nested = 0;
    if (!RB_TYPE_P(a, T_ARRAY) || OBJ_FROZEN(a)) return Qundef;
    n = RARRAY_LEN(a);
    for (i = 0; i < n && !any_nested; i++) {
        VALUE e = RARRAY_AREF(a, i);
        if (RB_TYPE_P(e, T_ARRAY)) {
            any_array = 1;
            m = RARRAY_LEN(e);
            for (j = 0; j < m; j++) {
                if (RB_TYPE_P(RARRAY_AREF(e, j), T_ARRAY)) {
                    any_nested = 1;
                    break;
                }
            }
        }
    }
    if (any_nested) return Qundef;
    if (!any_array) return Qnil;
    out = rb_ary_new_capa(n);
    for (i = 0; i < n; i++) {
        VALUE e = RARRAY_AREF(a, i);
        if (RB_TYPE_P(e, T_ARRAY)) {
            m = RARRAY_LEN(e);
            for (j = 0; j < m; j++) rb_ary_push(out, RARRAY_AREF(e, j));
        } else {
            rb_ary_push(out, e);
        }
    }
    rb_ary_replace(a, out);
    return a;
}

struct rpyyarv_ss {
    unsigned long flags;
    VALUE str;
    long prev;
    long curr;
    struct re_registers regs;
    VALUE regex;
    bool fixed_anchor_p;
};

static const rb_data_type_t *ss_type;

static struct rpyyarv_ss *
ss_of(VALUE v)
{
    struct rpyyarv_ss *p;
    if (!RB_TYPE_P(v, T_DATA) || !RTYPEDDATA_P(v)) return NULL;
    if (RTYPEDDATA_TYPE(v) != ss_type) {
        if (strcmp(RTYPEDDATA_TYPE(v)->wrap_struct_name, "StringScanner"))
            return NULL;
        ss_type = RTYPEDDATA_TYPE(v);
    }
    p = RTYPEDDATA_GET_DATA(v);
    if (!p || !RB_TYPE_P(p->str, T_STRING)) return NULL;
    return p;
}

static OnigPosition
ss_match_head(regex_t *reg, VALUE str, struct re_registers *regs, void *args_v)
{
    struct rpyyarv_ss *p = args_v;
    const char *pbeg = RSTRING_PTR(p->str);
    long len = RSTRING_LEN(p->str);
    const UChar *target =
        (const UChar *)(p->fixed_anchor_p ? pbeg : pbeg + p->curr);
    (void)str;
    return onig_match(reg, target, (const UChar *)(pbeg + len),
                      (const UChar *)(pbeg + p->curr), regs, ONIG_OPTION_NONE);
}

static VALUE
ss_skip(struct rpyyarv_ss *p, VALUE re)
{
    OnigPosition ret = rb_reg_onig_match(re, p->str, ss_match_head, p,
                                         &p->regs);
    if (ret == ONIG_MISMATCH) return Qnil;
    p->flags |= 1UL;
    p->prev = p->curr;
    if (p->fixed_anchor_p) {
        p->curr = p->regs.end[0];
        return LONG2FIX(p->regs.end[0] - p->prev);
    }
    p->curr += p->regs.end[0];
    return LONG2FIX(p->regs.end[0]);
}

static VALUE
unpack1_double(VALUE s, VALUE f, VALUE offv)
{
    double v;
    long off;
#ifdef WORDS_BIGENDIAN
    return Qundef;
#endif
    if (!RB_TYPE_P(s, T_STRING) || !RB_TYPE_P(f, T_STRING)
        || !FIXNUM_P(offv)
        || RSTRING_LEN(f) != 1 || RSTRING_PTR(f)[0] != 'E')
        return Qundef;
    off = FIX2LONG(offv);
    if (off < 0 || off > RSTRING_LEN(s) - 8)
        return Qundef;
    memcpy(&v, RSTRING_PTR(s) + off, 8);
    return rb_float_new(v);
}

static VALUE
pack_double_into(VALUE a, VALUE f, VALUE b)
{
    VALUE from;
    double d;
#ifdef WORDS_BIGENDIAN
    return Qundef;
#endif
    if (!RB_TYPE_P(a, T_ARRAY) || RARRAY_LEN(a) < 1
        || !RB_TYPE_P(f, T_STRING) || RSTRING_LEN(f) != 1
        || RSTRING_PTR(f)[0] != 'E'
        || !RB_TYPE_P(b, T_STRING)
        || FL_ANY_RAW(b, FL_FREEZE | FL_USER7 | STR_CHILLED))
        return Qundef;
    from = RARRAY_AREF(a, 0);
    if (!RB_FLOAT_TYPE_P(from)) return Qundef;
    d = RFLOAT_VALUE(from);
    rb_str_modify(b);
    rb_str_buf_cat(b, (char *)&d, sizeof(double));
    return b;
}

struct cgi_esc { unsigned char len; char str[6]; };

static const struct cgi_esc cgi_html_escape_table[UCHAR_MAX + 1] = {
    ['\''] = {5, "&#39;"},
    ['&']  = {5, "&amp;"},
    ['"']  = {6, "&quot;"},
    ['<']  = {4, "&lt;"},
    ['>']  = {4, "&gt;"},
};

static VALUE
cgi_escape_html(VALUE s)
{
    VALUE escaped;
    rb_encoding *enc;
    const char *cstr, *end, *p;
    char stack_buf[1024];
    char *buf, *dest;
    long len, prefix;
    if (!RB_TYPE_P(s, T_STRING)) return Qundef;
    enc = rb_enc_get(s);
    if (!rb_enc_asciicompat(enc)) return Qundef;
    len = RSTRING_LEN(s);
    if (len >= LONG_MAX / 6) return Qundef;
    cstr = RSTRING_PTR(s);
    end = cstr + len;
    for (p = cstr; p < end; p++) {
        if (cgi_html_escape_table[(unsigned char)*p].len) break;
    }
    if (p == end) return rb_str_dup(s);
    prefix = p - cstr;
    if (len <= (long)(sizeof(stack_buf) / 6)) {
        buf = stack_buf;
    }
    else {
        buf = ALLOC_N(char, len * 6);
    }
    if (prefix) memcpy(buf, cstr, prefix);
    dest = buf + prefix;
    while (p < end) {
        unsigned char c = (unsigned char)*p++;
        unsigned char l = cgi_html_escape_table[c].len;
        if (l) {
            memcpy(dest, cgi_html_escape_table[c].str, l);
            dest += l;
        }
        else {
            *dest++ = (char)c;
        }
    }
    escaped = rb_str_new(buf, dest - buf);
    rb_enc_associate(escaped, enc);
    if (buf != stack_buf) xfree(buf);
    return escaped;
}


static void
refinement_names_of(VALUE names, VALUE iclass)
{
    VALUE no = Qfalse;
    while (iclass && RB_TYPE_P(iclass, T_ICLASS)) {
        VALUE mod = RBASIC(iclass)->klass;
        rb_ary_concat(names, rb_class_instance_methods(1, &no, mod));
        rb_ary_concat(names, rb_class_private_instance_methods(1, &no, mod));
        iclass = rb_class_get_superclass(iclass);
    }
}

static int
refinement_names_i(VALUE klass, VALUE iclass, VALUE names)
{
    if (!SYMBOL_P(klass)) refinement_names_of(names, iclass);
    return ST_CONTINUE;
}

static VALUE
refinement_names_ary(VALUE refs)
{
    VALUE names = rb_ary_new();
    if (!NIL_P(refs)) rb_hash_foreach(refs, refinement_names_i, names);
    return names;
}

static void
rpyyarv_check_namespace(VALUE klass)
{
    if (!RB_TYPE_P(klass, T_CLASS) && !RB_TYPE_P(klass, T_MODULE)) {
        rb_raise(rb_eTypeError, "%+"PRIsVALUE" is not a class/module", klass);
    }
}

#include "boot_gen.inc"
