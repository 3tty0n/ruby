#define RUBY_VM_INSNS_INFO 1

#include <stdlib.h>
#include <stddef.h>
#include <string.h>
#include <locale.h>
#include <pthread.h>
#include <ruby.h>
#include <ruby/debug.h>
#include <ruby/ractor.h>
#include <ruby/re.h>
#include <ruby/thread.h>

/* internal.h first, as CRuby's own files do: later headers rely on it. */
#include "internal.h"
/* In-tree: the object-shape API libruby does not export stays reachable. */
#include "shape.h"
#include "internal/array.h"
#include "internal/gc.h"
/* RCLASS_SINGLETON_P/RCLASS_INITIALIZED_P: raises alloc_fast must rule out. */
#include "internal/class.h"
/* RHASH_PASS_AS_KEYWORDS: the ruby2_keywords forwarding flag on a Hash. */
#include "internal/hash.h"
/* Its STATIC_ASSERTs let the ivar fast path read imemo/fields as RObject. */
#include "internal/imemo.h"
#include "internal/numeric.h"
#include "internal/range.h"
/* rb_str_eql_internal, which YJIT relies on to neither allocate nor raise. */
#include "internal/string.h"
#include "internal/struct.h"
#include "iseq.h"
#include "vm_core.h"
#include "vm_callinfo.h"
/* rb_hrtime_t, for a Regexp's onigmo timelimit and the global one. */
#include "hrtime.h"
#include "rpyyarv.h"
#include "host/compat.h"

#include "boot_shim.h"
#include "builtin.h"
#include "insns.inc"
#include "insns_info.inc"

/* From the internal iseq.h, redeclared rather than including iseq.h. */
struct rb_iseq_struct;
VALUE rb_iseqw_new(const struct rb_iseq_struct *iseq);

static _Thread_local int block_unwind;
/* The Ruby exception block_yielder re-raises into CRuby's own frames. */
static _Thread_local VALUE block_exc;
/* A tag rb_protect caught inside a yield, re-issued past the trampoline. */
static _Thread_local int pending_tag;
static _Thread_local int rpyyarv_ractor_callback_depth;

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

/* The ISeq behind a trampoline def, so CRuby's Method#source_location,
 * #parameters and #arity report the Ruby definition (proc.c). */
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

/* Not the thread rpyyarv_boot ran on, or a Ractor that may have migrated. */
static int
foreign_thread_p(void)
{
    if (!rpyyarv_main_thread_known) return 0;
    if (!pthread_equal(pthread_self(), rpyyarv_main_thread)) return 1;
    return rpyyarv_threaded &&
        rb_ractor_local_storage_value(rpyyarv_main_marker_key) != Qtrue;
}

/* The method entry for our own iseq, so CRuby can run the body itself.
 * A thread we cannot run the interpreter on still runs the right Ruby. */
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
    /* Until Ractor mode splits the interpreter state, only main may run it. */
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
    rb_gc_start();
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

int
rpyyarv_ractor_class_p(uintptr_t value)
{
    return (VALUE)value == rb_cRactor;
}

int
rpyyarv_ractor_p(uintptr_t value)
{
    return rb_obj_is_kind_of((VALUE)value, rb_cRactor) ? 1 : 0;
}

int
rpyyarv_ractor_callback_p(void)
{
    return rpyyarv_ractor_callback_depth > 0;
}

int
rpyyarv_native_ractors_p(void)
{
    return rpyyarv_native_gc_disabled;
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
    rb_gc_start();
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

/* rpyyarv_call_with_proc: the tag rides in pending_tag, not errinfo. */
#define RPYYARV_PARKED_TAG (-2)

/* Unwind crosses libruby's C frames; under Exception so `rescue` misses it. */
static VALUE
unwind_class(void)
{
    static VALUE klass = Qundef;
    if (klass == Qundef) {
        VALUE mod = rb_define_module("RPyYARV");
        klass = rb_define_class_under(mod, "Unwind", rb_eException);
        rb_gc_register_mark_object(klass);
    }
    return klass;
}

void
rpyyarv_set_block_unwind(void)
{
    block_unwind = 1;
}

/* The block parked a tag CRuby owns; block_yielder re-issues it. */
void
rpyyarv_set_block_jumptag(void)
{
    block_unwind = 2;
}

/* A real Ruby exception: raised into CRuby so intervening rescues see it. */
void
rpyyarv_set_block_raise(uintptr_t exc)
{
    block_exc = (VALUE)exc;
    block_unwind = 3;
}

/* internal/thread.h's RUBY_FATAL_FIBER_KILLED, spelled out here. */
#define RPYYARV_FIBER_KILLED RB_INT2FIX(2)

/* rb_protect for a probe whose failure is swallowed: putting Qnil back would
   drop the $! an enclosing rescue is holding. */
static VALUE
protect_keeping_errinfo(VALUE (*body)(VALUE), VALUE arg, int *state)
{
    VALUE saved = rb_errinfo();
    VALUE r = rb_protect(body, arg, state);
    if (*state) rb_set_errinfo(saved);
    return r;
}

/* A send that returns normally must leave `$!` as it found it: CRuby's own C
   clears ec->errinfo (exc_equal, error.c:2194) where a rescue frame would hold
   the svar, and RPyYARV pushes no such frame. */
static VALUE
protect_send(VALUE (*body)(VALUE), VALUE arg, int *state)
{
    VALUE saved = rb_errinfo();
    VALUE r = rb_protect(body, arg, state);
    if (!*state && rb_errinfo() != saved) rb_set_errinfo(saved);
    return r;
}

/* The RPython side holds the real unwind, so report success. */
static void
absorb_unwind(int *state)
{
    VALUE err;
    if (!*state) return;
    /* break/return/throw name a frame past ours: park the tag for the shim to
       re-issue. errinfo then holds throw data, never an exception. */
    if (*state != RUBY_TAG_RAISE) {
        pending_tag = *state;
        *state = RPYYARV_PARKED_TAG;
        return;
    }
    err = rb_errinfo();
    if (!NIL_P(err) && rb_obj_is_kind_of(err, unwind_class())) {
        rb_set_errinfo(Qnil);
        *state = 0;
    }
}

/* Fiber#kill rides as a raise so ensures run, fatal again at its last frame. */
uintptr_t
rpyyarv_fiber_killed_value(void)
{
    return (uintptr_t)RPYYARV_FIBER_KILLED;
}

int
rpyyarv_rethrow_if_fiber_kill(uintptr_t v)
{
    if ((VALUE)v != RPYYARV_FIBER_KILLED) return 0;
    rb_rpyyarv_fiber_kill_rethrow();
    return 1;                     /* not reached */
}

void *
rpyyarv_boot(int argc, char **argv, int *status_out)
{
    /* ruby_init_stack takes its address as the conservative scan bound. */
    VALUE variable_in_this_stack_frame;

    /* main.c does this first, or the locale encoding is US-ASCII. */
    setlocale(LC_CTYPE, "");

    ruby_sysinit(&argc, &argv);
    ruby_init_stack(&variable_in_this_stack_frame);
    ruby_init();
    rpyyarv_main_thread = pthread_self();
    rpyyarv_main_thread_known = 1;

    void *n = ruby_options(argc, argv);

    /* --version, --help and syntax errors answer a VALUE, not an ISeq. */
    int status = 0;
    if (!ruby_executable_node(n, &status)) {
        *status_out = status;
        return NULL;
    }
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

/* The boot node is ISEQ_TYPE_MAIN; vm_set_top_stack (vm.c:888) refuses it. */
int
rpyyarv_run_node(void *n)
{
    return ruby_run_node(n);
}

struct call0_args {
    VALUE recv;
    ID    mid;
};

static VALUE
call0_body(VALUE argp)
{
    struct call0_args *a = (struct call0_args *)argp;
    return rb_funcallv(a->recv, a->mid, 0, NULL);
}

uintptr_t
rpyyarv_call0(uintptr_t recv, const char *mid, int *state)
{
    struct call0_args a;
    a.recv = (VALUE)recv;
    a.mid  = rb_intern(mid);

    *state = 0;
    VALUE saved = rb_errinfo();
    VALUE r = protect_send(call0_body, (VALUE)&a, state);
    absorb_unwind(state);
    if (*state == RPYYARV_PARKED_TAG) return (uintptr_t)Qnil;
    if (*state) {
        /* Put back what an enclosing rescue holds, not Qnil. */
        rb_set_errinfo(saved);
        return (uintptr_t)Qnil;
    }
    return (uintptr_t)r;
}

uintptr_t
rpyyarv_intern(const char *name)
{
    return (uintptr_t)rb_intern(name);
}

uintptr_t
rpyyarv_sym_new(const char *name)
{
    return (uintptr_t)ID2SYM(rb_intern(name));
}

static VALUE
getspecial_body(VALUE type)
{
    VALUE backref = rb_backref_get();
    int t = FIX2INT(type);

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

uintptr_t
rpyyarv_getspecial(int type, int *state)
{
    *state = 0;
    VALUE r = rb_protect(getspecial_body, INT2FIX(type), state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

static VALUE
str_intern_body(VALUE str)
{
    return rb_str_intern(str);
}

uintptr_t
rpyyarv_str_intern(uintptr_t str, int *state)
{
    *state = 0;
    VALUE r = rb_protect(str_intern_body, (VALUE)str, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

/* Qundef unless the string is 7-bit: a wide first char needs the encoding. */
uintptr_t
rpyyarv_str_ord(uintptr_t str)
{
    VALUE s = (VALUE)str;
    if (!RB_TYPE_P(s, T_STRING)) return (uintptr_t)Qundef;
    if (rb_enc_str_coderange(s) != ENC_CODERANGE_7BIT) return (uintptr_t)Qundef;
    if (RSTRING_LEN(s) == 0) return (uintptr_t)Qundef;
    return (uintptr_t)INT2FIX((unsigned char)RSTRING_PTR(s)[0]);
}

/* Qundef unless 7-bit: one byte is one character only then. */
uintptr_t
rpyyarv_str_char_at(uintptr_t str, uintptr_t idx)
{
    VALUE s = (VALUE)str;
    long i, n;
    if (!RB_TYPE_P(s, T_STRING) || !RB_FIXNUM_P((VALUE)idx))
        return (uintptr_t)Qundef;
    if (rb_enc_str_coderange(s) != ENC_CODERANGE_7BIT) return (uintptr_t)Qundef;
    n = RSTRING_LEN(s);
    i = FIX2LONG((VALUE)idx);
    if (i < 0) i += n;
    if (i < 0 || i >= n) return (uintptr_t)Qnil;
    return (uintptr_t)rb_str_subseq(s, i, 1);
}

struct toregexp_args {
    int opt;
    int n;
    const VALUE *parts;
};

static VALUE
toregexp_body(VALUE argp)
{
    struct toregexp_args *a = (struct toregexp_args *)argp;
    VALUE src;
    VALUE re;
    int i;

    if (a->n == 0) rb_raise(rb_eArgError, "no arguments given");
    src = rb_str_new3(a->parts[0]);
    for (i = 1; i < a->n; i++) rb_str_buf_append(src, a->parts[i]);
    re = rb_reg_new_str(src, a->opt);
    return rb_obj_freeze(re);
}

uintptr_t
rpyyarv_toregexp(int opt, int n, const uintptr_t *parts, int *state)
{
    VALUE buf[RPYYARV_MAX_ARGC];
    struct toregexp_args a;
    int i;

    if (n < 0 || n > RPYYARV_MAX_ARGC) {
        *state = -1;
        return (uintptr_t)Qnil;
    }
    for (i = 0; i < n; i++) buf[i] = (VALUE)parts[i];
    a.opt = opt;
    a.n = n;
    a.parts = buf;
    *state = 0;
    VALUE r = rb_protect(toregexp_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

struct funcallv_args {
    VALUE recv;
    ID    mid;
    int   argc;
    const VALUE *argv;
    int   pub;
};

static VALUE
funcallv_body(VALUE argp)
{
    struct funcallv_args *a = (struct funcallv_args *)argp;
    return rb_funcallv(a->recv, a->mid, a->argc, a->argv);
}

uintptr_t
rpyyarv_funcallv_id(uintptr_t recv, uintptr_t mid, int argc,
                    const uintptr_t *argv, int *state)
{
    /* On the machine stack: scanned until rb_funcallv copies the args. */
    VALUE buf[RPYYARV_MAX_ARGC];
    struct funcallv_args a;
    int i;

    if (argc < 0 || argc > RPYYARV_MAX_ARGC) {
        *state = -1;
        return (uintptr_t)Qnil;
    }
    for (i = 0; i < argc; i++) buf[i] = (VALUE)argv[i];

    a.recv = (VALUE)recv;
    a.mid  = (ID)mid;
    a.argc = argc;
    a.argv = buf;

    *state = 0;
    VALUE r = protect_send(funcallv_body, (VALUE)&a, state);
    absorb_unwind(state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

uintptr_t
rpyyarv_funcallv_id_blocking(uintptr_t recv, uintptr_t mid, int argc,
                             const uintptr_t *argv, int *state)
{
    rpyyarv_gil_release();
    uintptr_t r = rpyyarv_funcallv_id(recv, mid, argc, argv, state);
    reacquire_rpython_gil();
    collect_after_ractors();
    return r;
}

static VALUE
funcallv_public_body(VALUE argp)
{
    struct funcallv_args *a = (struct funcallv_args *)argp;
    return rb_funcallv_public(a->recv, a->mid, a->argc, a->argv);
}

/* rb_funcallv is CALL_FCALL: it reaches private methods, a send must not. */
uintptr_t
rpyyarv_funcallv_public_id(uintptr_t recv, uintptr_t mid, int argc,
                           const uintptr_t *argv, int *state)
{
    VALUE buf[RPYYARV_MAX_ARGC];
    struct funcallv_args a;
    int i;

    if (argc < 0 || argc > RPYYARV_MAX_ARGC) {
        *state = -1;
        return (uintptr_t)Qnil;
    }
    for (i = 0; i < argc; i++) buf[i] = (VALUE)argv[i];

    a.recv = (VALUE)recv;
    a.mid  = (ID)mid;
    a.argc = argc;
    a.argv = buf;

    *state = 0;
    VALUE r = protect_send(funcallv_public_body, (VALUE)&a, state);
    absorb_unwind(state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

uintptr_t
rpyyarv_funcallv_public_id_blocking(uintptr_t recv, uintptr_t mid, int argc,
                                    const uintptr_t *argv, int *state)
{
    rpyyarv_gil_release();
    uintptr_t r = rpyyarv_funcallv_public_id(recv, mid, argc, argv, state);
    reacquire_rpython_gil();
    collect_after_ractors();
    return r;
}

static VALUE
funcallv_kw_body(VALUE argp)
{
    struct funcallv_args *a = (struct funcallv_args *)argp;
    if (a->pub)
        return rb_funcallv_public_kw(a->recv, a->mid, a->argc, a->argv,
                                     RB_PASS_KEYWORDS);
    return rb_funcallv_kw(a->recv, a->mid, a->argc, a->argv, RB_PASS_KEYWORDS);
}

/* RB_PASS_KEYWORDS makes the callee unpack the last Hash as keywords. */
uintptr_t
rpyyarv_funcallv_kw_id(uintptr_t recv, uintptr_t mid, int argc,
                       const uintptr_t *argv, int pub, int *state)
{
    VALUE buf[RPYYARV_MAX_ARGC];
    struct funcallv_args a;
    int i;

    if (argc < 1 || argc > RPYYARV_MAX_ARGC) {
        *state = -1;
        return (uintptr_t)Qnil;
    }
    for (i = 0; i < argc; i++) buf[i] = (VALUE)argv[i];

    a.recv = (VALUE)recv;
    a.mid  = (ID)mid;
    a.argc = argc;
    a.argv = buf;
    a.pub  = pub;

    *state = 0;
    VALUE r = protect_send(funcallv_kw_body, (VALUE)&a, state);
    absorb_unwind(state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

uintptr_t
rpyyarv_funcallv(uintptr_t recv, const char *mid, int argc,
                 const uintptr_t *argv, int *state)
{
    return rpyyarv_funcallv_id(recv, (uintptr_t)rb_intern(mid), argc, argv,
                               state);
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
            rb_set_errinfo(saved);
            return (uintptr_t)Qnil;
        }
        rb_gc_register_mark_object(v);
        top_self = v;
    }
    return (uintptr_t)top_self;
}

uintptr_t
rpyyarv_int2inum(long n)
{
    return (uintptr_t)rb_int2inum(n);
}

/* Only for a double no flonum can hold: value.py encodes the rest itself. */
uintptr_t
rpyyarv_float_new(double d)
{
    return (uintptr_t)rb_float_new(d);
}

void
rpyyarv_float_layout(int *out)
{
    out[0] = (int)(offsetof(struct RFloat, float_value) / SIZEOF_VALUE);
    out[1] = (int)USE_FLONUM;
    out[2] = (int)(SIZEOF_DOUBLE <= SIZEOF_VALUE);
}

void
rpyyarv_special_consts(uintptr_t *qfalse, uintptr_t *qnil, uintptr_t *qtrue,
                       uintptr_t *fixnum_flag)
{
    *qfalse = (uintptr_t)RUBY_Qfalse;
    *qnil = (uintptr_t)RUBY_Qnil;
    *qtrue = (uintptr_t)RUBY_Qtrue;
    *fixnum_flag = (uintptr_t)RUBY_FIXNUM_FLAG;
}

uintptr_t
rpyyarv_iseqw_new(void *iseq)
{
    VALUE v = rb_iseqw_new((const struct rb_iseq_struct *)iseq);
    /* Held only where the GC never scans; pinning marks the iseq too. */
    rb_gc_register_mark_object(v);
    return (uintptr_t)v;
}

void *
rpyyarv_iseqw_ptr(uintptr_t iseqw)
{
    rb_iseq_t *iseq = *(rb_iseq_t **)RTYPEDDATA_DATA((VALUE)iseqw);
    /* The wrapper marks its ISeq movable; RPyYARV keeps the raw address. */
    rb_gc_register_mark_object((VALUE)iseq);
    return iseq;
}

uintptr_t
rpyyarv_iseqw_children(uintptr_t iseqw)
{
    const rb_iseq_t *iseq = rpyyarv_iseqw_ptr(iseqw);
    const struct rb_iseq_constant_body *body = ISEQ_BODY(iseq);
    VALUE *code = rb_iseq_original_iseq((rb_iseq_t *)iseq);
    VALUE children = rb_ary_new();
    unsigned int i;

    if (body->catch_table) {
        for (i = 0; i < body->catch_table->size; i++) {
            const struct iseq_catch_table_entry *entry =
                UNALIGNED_MEMBER_PTR(body->catch_table, entries[i]);
            if (entry->iseq) rb_ary_push(children, rb_iseqw_new(entry->iseq));
        }
    }
    for (i = 0; i < body->iseq_size;) {
        VALUE insn = code[i];
        int len = insn_len(insn);
        const char *types = insn_op_types(insn);
        int j;
        for (j = 0; types[j]; j++) {
            if (types[j] == TS_ISEQ && code[i + j + 1]) {
                rb_ary_push(children, rb_iseqw_new(
                    (const rb_iseq_t *)code[i + j + 1]));
            }
        }
        i += len;
    }
    return (uintptr_t)children;
}

/* Children come out in the order the loader asks for them, so start the
   scan at the caller's cursor: a plain scan is quadratic in child count. */
long
rpyyarv_iseqw_child_index(uintptr_t children, uintptr_t ary, long hint)
{
    VALUE list = (VALUE)children;
    long n = RARRAY_LEN(list), k;

    if (n > 0) {
        if (hint < 0 || hint >= n) hint = 0;
        for (k = 0; k < n; k++) {
            long i = (hint + k) % n;
            VALUE child_ary = rb_funcall(RARRAY_AREF(list, i),
                                         rb_intern("to_a"), 0);
            if (rb_equal(child_ary, (VALUE)ary)) return i;
        }
    }
    rb_raise(rb_eRuntimeError, "rpyyarv: native child ISeq not found");
    return -1;
}

long
rpyyarv_str_len(uintptr_t str)
{
    VALUE v = (VALUE)str;
    if (!RB_TYPE_P(v, T_STRING)) return -1;
    return RSTRING_LEN(v);
}

const char *
rpyyarv_str_ptr(uintptr_t str)
{
    return RSTRING_PTR((VALUE)str);
}

struct inspect_args {
    VALUE obj;
    VALUE out;
};

static VALUE
inspect_body(VALUE argp)
{
    struct inspect_args *a = (struct inspect_args *)argp;
    a->out = rb_inspect(a->obj);
    return a->out;
}

const char *
rpyyarv_inspect_cstr(uintptr_t obj)
{
    struct inspect_args a;
    a.obj = (VALUE)obj;
    a.out = Qnil;

    int state = 0;
    protect_keeping_errinfo(inspect_body, (VALUE)&a, &state);
    if (state) {
        return NULL;
    }
    return rb_string_value_cstr(&a.out);
}

long
rpyyarv_ary_len(uintptr_t ary)
{
    VALUE v = (VALUE)ary;
    if (!RB_TYPE_P(v, T_ARRAY)) return -1;
    return RARRAY_LEN(v);
}

uintptr_t
rpyyarv_ary_entry(uintptr_t ary, long idx)
{
    return (uintptr_t)rb_ary_entry((VALUE)ary, idx);
}

uintptr_t
rpyyarv_ary_subseq(uintptr_t ary, long beg, long len)
{
    return (uintptr_t)rb_ary_subseq((VALUE)ary, beg, len);
}

int rpyyarv_is_array(uintptr_t v)  { return RB_TYPE_P((VALUE)v, T_ARRAY) ? 1 : 0; }
int rpyyarv_is_symbol(uintptr_t v) { return SYMBOL_P((VALUE)v) ? 1 : 0; }
int rpyyarv_is_fixnum(uintptr_t v) { return FIXNUM_P((VALUE)v) ? 1 : 0; }
int rpyyarv_is_string(uintptr_t v) { return RB_TYPE_P((VALUE)v, T_STRING) ? 1 : 0; }
int rpyyarv_is_hash(uintptr_t v)   { return RB_TYPE_P((VALUE)v, T_HASH) ? 1 : 0; }
int rpyyarv_is_nil(uintptr_t v)    { return NIL_P((VALUE)v) ? 1 : 0; }
int rpyyarv_is_true(uintptr_t v)   { return (VALUE)v == Qtrue ? 1 : 0; }
int rpyyarv_is_false(uintptr_t v)  { return (VALUE)v == Qfalse ? 1 : 0; }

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

long
rpyyarv_num2long(uintptr_t v)
{
    VALUE val = (VALUE)v;
    if (!RB_INTEGER_TYPE_P(val)) return 0;
    return NUM2LONG(val);
}

uintptr_t
rpyyarv_hash_aref(uintptr_t hash, const char *key)
{
    VALUE h = (VALUE)hash;
    if (!RB_TYPE_P(h, T_HASH)) return (uintptr_t)Qnil;
    return (uintptr_t)rb_hash_aref(h, ID2SYM(rb_intern(key)));
}

const char *
rpyyarv_sym_cstr(uintptr_t sym)
{
    VALUE v = (VALUE)sym;
    if (!SYMBOL_P(v)) return NULL;
    return rb_id2name(SYM2ID(v));
}

static void (*gc_mark_hook)(void);

/* Singleton classes held weakly; a dead one is reported before sweeping. */
static VALUE *weak_classes;
static long weak_len, weak_capa;
static VALUE *gone_classes;
static long gone_len, gone_capa;
static void (*classes_gone_hook)(long);
static long *nocollect;
static VALUE pin_probe = Qnil;
static VALUE sym_major_by;
static ID id_marked, id_pinned;

static void
push_value(VALUE **buf, long *len, long *capa, VALUE v)
{
    if (*len == *capa) {
        long n = *capa ? *capa * 2 : 256;
        VALUE *p = realloc(*buf, n * sizeof(VALUE));
        if (!p) rb_bug("rpyyarv: out of memory for weak classes");
        *buf = p;
        *capa = n;
    }
    (*buf)[(*len)++] = v;
}

/* A singleton class of a plain object; a class's own lives with it. */
int
rpyyarv_weak_class_p(uintptr_t v)
{
    VALUE k = (VALUE)v, o;
    if (SPECIAL_CONST_P(k) || !RB_TYPE_P(k, T_CLASS) ||
            !FL_TEST_RAW(k, FL_SINGLETON)) return 0;
    o = RCLASS_ATTACHED_OBJECT(k);
    return !RB_TYPE_P(o, T_CLASS) && !RB_TYPE_P(o, T_MODULE);
}

void
rpyyarv_weak_class_add(uintptr_t v)
{
    /* Without the hook a death would go unreported: never hold one weakly. */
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

/* Kept, and pinned, in a minor GC (forgetting flushes caches) or a move;
 * kept too when GC_END_MARK will be skipped, as no purge would follow, or
 * when RPython sits in a call compiled as unable to collect, as a purge
 * allocates. An incremental GC calls this again as it finishes marking. */
static int
weak_classes_held_p(void)
{
    if (!gc_major_p() || !rb_rpyyarv_gc_hooks_run_p() || *nocollect) return 1;
    rb_gc_mark(pin_probe);
    return gc_flag_p(pin_probe, id_pinned);
}

static void
weak_classes_mark(void)
{
    long i;
    if (weak_len == 0 || !weak_classes_held_p()) return;
    for (i = 0; i < weak_len; i++) rb_gc_mark(weak_classes[i]);
}

static int
value_cmp(const void *a, const void *b)
{
    VALUE x = *(const VALUE *)a, y = *(const VALUE *)b;
    return x < y ? -1 : x > y;
}

/* No lock or unlink: the world is stopped, and its holder may be us. */
static void
forget_native_methods(void)
{
    struct rpyyarv_native_method *entry;
    qsort(gone_classes, gone_len, sizeof(VALUE), value_cmp);
    for (entry = rpyyarv_native_methods; entry; entry = entry->next) {
        st_data_t key = (st_data_t)entry->def;
        if (!bsearch(&entry->klass, gone_classes, gone_len, sizeof(VALUE),
                     value_cmp)) continue;
        entry->klass = Qfalse;
        if (rpyyarv_native_by_def) {
            st_delete(rpyyarv_native_by_def, &key, NULL);
        }
    }
}

/* Marking is complete and nothing is swept yet: unmarked means dead. */
static void
weak_classes_sweep(VALUE tpval, void *data)
{
    long i, kept = 0;
    (void)tpval;
    (void)data;
    gone_len = 0;
    if (!gc_major_p()) return;
    for (i = 0; i < weak_len; i++) {
        VALUE k = weak_classes[i];
        if (gc_flag_p(k, id_marked)) weak_classes[kept++] = k;
        else push_value(&gone_classes, &gone_len, &gone_capa, k);
    }
    weak_len = kept;
    if (gone_len == 0) return;
    if (*nocollect) rb_bug("rpyyarv: a weak class died in a no-collect call");
    forget_native_methods();
    if (classes_gone_hook) classes_gone_hook(gone_len);
}

uintptr_t
rpyyarv_gone_class(long i)
{
    return (uintptr_t)gone_classes[i];
}

void
rpyyarv_set_classes_gone_hook(void (*fn)(long), long *nocollect_count)
{
    VALUE tp;
    classes_gone_hook = fn;
    nocollect = nocollect_count;
    if (!NIL_P(pin_probe)) return;
    pin_probe = rb_obj_alloc(rb_cObject);
    rb_gc_register_mark_object(pin_probe);
    sym_major_by = ID2SYM(rb_intern("major_by"));
    id_marked = rb_intern("marked");
    id_pinned = rb_intern("pinned");
    /* Outside any GC: the first call interns its names. */
    (void)rb_gc_object_metadata(pin_probe);
    (void)rb_gc_latest_gc_info(sym_major_by);
    tp = rb_tracepoint_new(0, RUBY_INTERNAL_EVENT_GC_END_MARK,
                           weak_classes_sweep, NULL);
    rb_gc_register_mark_object(tp);
    rb_tracepoint_enable(tp);
}

/* A to_a tree being loaded: its members move freely until their pool. */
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

void
rpyyarv_pin_load_tree(uintptr_t v)
{
    pin_load_tree((VALUE)v);
}

void
rpyyarv_unpin_load_trees(void)
{
    load_len = 0;
}

/* dmark runs with the data pointer; the hook itself needs no state. */
static void
gc_hook_dmark(void *unused)
{
    long i;
    (void)unused;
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

/* T_DATA with a NULL data pointer never has its dmark called. */
static int gc_hook_payload;
static VALUE gc_hook_obj = Qnil;

void
rpyyarv_gc_set_mark_hook(void (*fn)(void))
{
    gc_mark_hook = fn;
    if (fn == NULL) return;
    if (!NIL_P(gc_hook_obj)) return;

    gc_hook_obj = TypedData_Wrap_Struct(0, &gc_hook_type, &gc_hook_payload);
    rb_gc_register_address(&gc_hook_obj);
}

void
rpyyarv_gc_mark_value(uintptr_t v)
{
    rb_gc_mark((VALUE)v);
}

void
rpyyarv_gc_mark_maybe(uintptr_t v)
{
    rb_gc_mark_maybe((VALUE)v);
}

static void (*const_hook)(uintptr_t);

static void
const_changed(ID id)
{
    if (const_hook) const_hook((uintptr_t)id);
}

void
rpyyarv_set_const_hook(void (*fn)(uintptr_t))
{
    const_hook = fn;
    rb_rpyyarv_set_constant_hook(fn ? const_changed : NULL);
}

void
rpyyarv_set_method_hook(void (*fn)(uintptr_t, uintptr_t))
{
    rb_rpyyarv_set_method_hook((void (*)(VALUE, VALUE))fn);
}

void
rpyyarv_gc_start(void)
{
    rb_gc_start();
}

uintptr_t
rpyyarv_str_new(const char *s, long n)
{
    return (uintptr_t)rb_str_new(s, n);
}

uintptr_t
rpyyarv_ary_new(int n, const uintptr_t *elems)
{
    VALUE buf[RPYYARV_MAX_ARGC];
    int i;
    if (n < 0 || n > RPYYARV_MAX_ARGC) return (uintptr_t)Qundef;
    for (i = 0; i < n; i++) buf[i] = (VALUE)elems[i];
    return (uintptr_t)rb_ary_new_from_values(n, buf);
}

void
rpyyarv_core_classes(uintptr_t *out)
{
    out[0]  = (uintptr_t)rb_cObject;
    out[1]  = (uintptr_t)rb_cInteger;
    out[2]  = (uintptr_t)rb_cFloat;
    out[3]  = (uintptr_t)rb_cSymbol;
    out[4]  = (uintptr_t)rb_cNilClass;
    out[5]  = (uintptr_t)rb_cTrueClass;
    out[6]  = (uintptr_t)rb_cFalseClass;
    out[7]  = (uintptr_t)rb_cString;
    out[8]  = (uintptr_t)rb_cArray;
    out[9]  = (uintptr_t)rb_cHash;
    out[10] = (uintptr_t)rb_cClass;
    out[11] = (uintptr_t)rb_cModule;
    out[12] = (uintptr_t)rb_cBasicObject;
    out[13] = (uintptr_t)rb_mMath;
}

struct owner_args {
    VALUE klass;
    ID    id;
};

uintptr_t
rpyyarv_method_owner(uintptr_t klass, uintptr_t id)
{
    /* No such method, or klass is not a Module: Qnil, never an error. */
    return (uintptr_t)rb_rpyyarv_method_owner((VALUE)klass, (ID)id);
}

struct super_args {
    VALUE klass;
    VALUE owner;
    ID    id;
};

/* The method super lands on: the one past owner on klass's chain. */
static VALUE
super_method_after(VALUE klass, VALUE owner, ID id)
{
    ID owner_id = rb_intern("owner");
    ID super_id = rb_intern("super_method");
    /* super_method carries the iclass, so prepended/included modules count. */
    VALUE first = rb_funcall(klass, rb_intern("instance_method"), 1,
                             ID2SYM(id));
    VALUE m = first;
    while (!NIL_P(m)) {
        VALUE found = rb_funcall(m, owner_id, 0);
        m = rb_funcall(m, super_id, 0);
        if (found == owner) return m;
    }
    /* Module#dup copied the entry to a fresh singleton, so owner is stale. */
    if (NIL_P(first)) return Qnil;
    return rb_funcall(first, super_id, 0);
}

static VALUE
super_owner_body(VALUE argp)
{
    struct super_args *p = (struct super_args *)argp;
    VALUE m = super_method_after(p->klass, p->owner, p->id);
    if (NIL_P(m)) return Qnil;
    return rb_funcall(m, rb_intern("owner"), 0);
}

uintptr_t
rpyyarv_super_owner(uintptr_t klass, uintptr_t owner, uintptr_t id)
{
    struct super_args a;
    int state = 0;
    VALUE r;
    a.klass = (VALUE)klass;
    a.owner = (VALUE)owner;
    a.id = (ID)id;
    r = protect_keeping_errinfo(super_owner_body, (VALUE)&a, &state);
    if (state) {
        return (uintptr_t)Qnil;
    }
    return (uintptr_t)r;
}

static VALUE
responds_body(VALUE argp)
{
    struct owner_args *p = (struct owner_args *)argp;
    /* respond_to? excludes protected too (rb_method_boundp BOUND_RESPONDS). */
    return rb_funcall(p->klass, rb_intern("public_method_defined?"), 1,
                      ID2SYM(p->id));
}

struct super_call_args {
    VALUE klass;
    VALUE owner;
    VALUE recv;
    ID    id;
    int   argc;
    const VALUE *argv;
    /* RB_PASS_KEYWORDS when the last argument is the keyword Hash. */
    int   kw_splat;
    VALUE proc;
};

static VALUE
call_super_body(VALUE argp)
{
    struct super_call_args *p = (struct super_call_args *)argp;
    VALUE args[RPYYARV_MAX_ARGC + 1];
    int i;
    VALUE m = super_method_after(p->klass, p->owner, p->id);
    if (NIL_P(m)) return Qundef;
    /* bind_call, not rb_call_super: super needs a CRuby control frame. */
    args[0] = p->recv;
    for (i = 0; i < p->argc; i++) args[i + 1] = p->argv[i];
    /* A bare `super` forwards its method's block (vm_insnhelper.c:5033). */
    return rb_funcall_with_block_kw(m, rb_intern("bind_call"), p->argc + 1,
                                    args, p->proc, p->kw_splat);
}

uintptr_t
rpyyarv_call_super(uintptr_t klass, uintptr_t owner, uintptr_t recv,
                   uintptr_t id, int argc, const uintptr_t *argv, int kw,
                   uintptr_t proc, int *state)
{
    struct super_call_args a;
    VALUE local[RPYYARV_MAX_ARGC];
    int i;
    if (argc > RPYYARV_MAX_ARGC) {
        *state = -1;
        return (uintptr_t)Qnil;
    }
    /* argv may live where CRuby never scans: copied to the machine stack. */
    for (i = 0; i < argc; i++) local[i] = (VALUE)argv[i];
    a.klass = (VALUE)klass;
    a.owner = (VALUE)owner;
    a.recv = (VALUE)recv;
    a.id = (ID)id;
    a.argc = argc;
    a.argv = local;
    a.kw_splat = kw ? RB_PASS_KEYWORDS : RB_NO_KEYWORDS;
    a.proc = proc ? (VALUE)proc : Qnil;
    *state = 0;
    return (uintptr_t)protect_send(call_super_body, (VALUE)&a, state);
}

static VALUE
dir_of_body(VALUE argp)
{
    VALUE path = *(VALUE *)argp;
    /* __dir__ is dirname(realpath(the running file)) (vm_eval.c's f_dir). */
    VALUE real = rb_funcall(rb_cFile, rb_intern("realpath"), 1, path);
    return rb_funcall(rb_cFile, rb_intern("dirname"), 1, real);
}

struct cvar_args {
    VALUE klass;
    VALUE val;
    ID    id;
};

static VALUE
cvar_get_body(VALUE argp)
{
    struct cvar_args *p = (struct cvar_args *)argp;
    return rb_cvar_get(p->klass, p->id);
}

static VALUE
cvar_set_body(VALUE argp)
{
    struct cvar_args *p = (struct cvar_args *)argp;
    rb_cvar_set(p->klass, p->id, p->val);
    return Qnil;
}

uintptr_t
rpyyarv_cvar_get(uintptr_t klass, uintptr_t id, int *state)
{
    struct cvar_args a;
    a.klass = (VALUE)klass;
    a.id = (ID)id;
    a.val = Qnil;
    *state = 0;
    return (uintptr_t)rb_protect(cvar_get_body, (VALUE)&a, state);
}

void
rpyyarv_cvar_set(uintptr_t klass, uintptr_t id, uintptr_t val, int *state)
{
    struct cvar_args a;
    a.klass = (VALUE)klass;
    a.id = (ID)id;
    a.val = (VALUE)val;
    *state = 0;
    rb_protect(cvar_set_body, (VALUE)&a, state);
}

int
rpyyarv_cvar_defined(uintptr_t klass, uintptr_t id)
{
    return rb_cvar_defined((VALUE)klass, (ID)id) ? 1 : 0;
}

/* A `class << self` scope names no class variables (vm_get_cvar_base). */
int
rpyyarv_is_singleton_class(uintptr_t klass)
{
    VALUE k = (VALUE)klass;
    if (SPECIAL_CONST_P(k) || !RB_TYPE_P(k, T_CLASS)) return 0;
    return RTEST(rb_funcall(k, rb_intern("singleton_class?"), 0)) ? 1 : 0;
}

uintptr_t
rpyyarv_dir_of(uintptr_t path)
{
    VALUE p = (VALUE)path;
    int state = 0;
    VALUE r = protect_keeping_errinfo(dir_of_body, (VALUE)&p, &state);
    if (state) {
        return (uintptr_t)Qundef;
    }
    return (uintptr_t)r;
}

uintptr_t
rpyyarv_current_receiver(void)
{
    return (uintptr_t)rb_current_receiver();
}

uintptr_t
rpyyarv_sym_name(uintptr_t sym)
{
    if (!RB_STATIC_SYM_P((VALUE)sym)) return (uintptr_t)Qundef;
    /* rb_sym2str is the frozen name, the object Symbol#name returns. */
    return (uintptr_t)rb_sym2str((VALUE)sym);
}

int
rpyyarv_responds(uintptr_t klass, uintptr_t sym)
{
    struct owner_args a;
    int state = 0;
    VALUE r;
    if (!RB_STATIC_SYM_P((VALUE)sym)) return -1;
    a.klass = (VALUE)klass;
    a.id = SYM2ID((VALUE)sym);
    /* An overridden respond_to? answers per receiver, not per class. */
    if (!rb_method_basic_definition_p(a.klass, rb_intern("respond_to?")) ||
        !rb_method_basic_definition_p(a.klass, rb_intern("respond_to_missing?")))
        return -1;
    r = protect_keeping_errinfo(responds_body, (VALUE)&a, &state);
    if (state) {
        return -1;
    }
    return RTEST(r) ? 1 : 0;
}

static VALUE
ary_to_ary_body(VALUE obj)
{
    return rb_ary_to_ary(obj);
}

/* vm_expandarray: to_ary when there is one, else a one-element Array. */
uintptr_t
rpyyarv_ary_to_ary(uintptr_t obj, int *state)
{
    *state = 0;
    return (uintptr_t)rb_protect(ary_to_ary_body, (VALUE)obj, state);
}

struct obj_args {
    VALUE a;
    VALUE b;
    VALUE c;
    ID    id;
};

static VALUE
define_class_body(VALUE argp)
{
    struct obj_args *p = (struct obj_args *)argp;
    return rb_define_class_id_under(p->a, p->id, p->b);
}

uintptr_t
rpyyarv_define_class(uintptr_t cbase, uintptr_t id, uintptr_t super,
                     int *state)
{
    struct obj_args a;
    a.a = (VALUE)cbase;
    a.b = (VALUE)super;
    a.id = (ID)id;
    *state = 0;
    VALUE r = rb_protect(define_class_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

/* rb_define_module_id_under reopens an existing module, so no lookup. */
static VALUE
define_module_body(VALUE argp)
{
    struct obj_args *p = (struct obj_args *)argp;
    return rb_define_module_id_under(p->a, p->id);
}

uintptr_t
rpyyarv_define_module(uintptr_t cbase, uintptr_t id, int *state)
{
    struct obj_args a;
    a.a = (VALUE)cbase;
    a.id = (ID)id;
    *state = 0;
    VALUE r = rb_protect(define_module_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

static VALUE
class_superclass_body(VALUE argp)
{
    struct obj_args *p = (struct obj_args *)argp;
    return rb_class_superclass(p->a);
}

uintptr_t
rpyyarv_class_superclass(uintptr_t klass, int *state)
{
    struct obj_args a;
    a.a = (VALUE)klass;
    *state = 0;
    VALUE r = rb_protect(class_superclass_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

static VALUE
singleton_class_body(VALUE argp)
{
    struct obj_args *p = (struct obj_args *)argp;
    /* The receiver may have one and is unfrozen (vm_insnhelper.c:6035). */
    return rb_singleton_class(p->a);
}

uintptr_t
rpyyarv_singleton_class(uintptr_t obj, int *state)
{
    struct obj_args a;
    a.a = (VALUE)obj;
    *state = 0;
    VALUE r = rb_protect(singleton_class_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

static VALUE
obj_alloc_body(VALUE argp)
{
    struct obj_args *p = (struct obj_args *)argp;
    return rb_obj_alloc(p->a);
}

uintptr_t
rpyyarv_obj_alloc(uintptr_t klass, int *state)
{
    struct obj_args a;
    a.a = (VALUE)klass;
    *state = 0;
    VALUE r = rb_protect(obj_alloc_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

/* No rb_protect: only classes dispatch.py defined, with Object's allocator. */
uintptr_t
rpyyarv_obj_alloc_fast(uintptr_t klass)
{
    return (uintptr_t)rb_obj_alloc((VALUE)klass);
}

/* Unprotected: Qundef unless every rb_obj_alloc raise is ruled out first. */
uintptr_t
rpyyarv_alloc_default(uintptr_t klass)
{
    static rb_alloc_func_t object_alloc;
    VALUE k = (VALUE)klass;
    if (!object_alloc) object_alloc = rb_get_alloc_func(rb_cObject);
    if (!RB_TYPE_P(k, T_CLASS) || RCLASS_SINGLETON_P(k)
        || !RCLASS_INITIALIZED_P(k) || rb_get_alloc_func(k) != object_alloc)
        return (uintptr_t)Qundef;
    return (uintptr_t)rb_obj_alloc(k);
}

static VALUE
const_get_body(VALUE argp)
{
    struct obj_args *p = (struct obj_args *)argp;
    return rb_const_get(p->a, p->id);
}

uintptr_t
rpyyarv_const_get(uintptr_t klass, uintptr_t id, int *state)
{
    struct obj_args a;
    a.a = (VALUE)klass;
    a.id = (ID)id;
    *state = 0;
    VALUE r = rb_protect(const_get_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

static VALUE
const_get_from_body(VALUE argp)
{
    struct obj_args *p = (struct obj_args *)argp;
    /* vm_get_ev_const with a cbase: a hit on Object does not count. */
    if (!RB_TYPE_P(p->a, T_CLASS) && !RB_TYPE_P(p->a, T_MODULE)) {
        rb_raise(rb_eTypeError, "%+"PRIsVALUE" is not a class/module", p->a);
    }
    /* rb_public_const_get_from is not exported; visibility stays as before. */
    return rb_const_get_from(p->a, p->id);
}

uintptr_t
rpyyarv_const_get_from(uintptr_t klass, uintptr_t id, int *state)
{
    struct obj_args a;
    a.a = (VALUE)klass;
    a.id = (ID)id;
    *state = 0;
    VALUE r = rb_protect(const_get_from_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

static VALUE
const_at_body(VALUE argp)
{
    struct obj_args *p = (struct obj_args *)argp;
    /* rb_const_lookup: this class's own table, no ancestors, no Object. */
    if (!rb_const_defined_at(p->a, p->id)) return Qundef;
    return rb_const_get_at(p->a, p->id);
}

uintptr_t
rpyyarv_const_at(uintptr_t klass, uintptr_t id, int *state)
{
    struct obj_args a;
    a.a = (VALUE)klass;
    a.id = (ID)id;
    *state = 0;
    VALUE r = rb_protect(const_at_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

static VALUE
const_set_body(VALUE argp)
{
    struct obj_args *p = (struct obj_args *)argp;
    rb_const_set(p->a, p->id, p->b);
    return Qnil;
}

void
rpyyarv_const_set(uintptr_t klass, uintptr_t id, uintptr_t val, int *state)
{
    struct obj_args a;
    a.a = (VALUE)klass;
    a.b = (VALUE)val;
    a.id = (ID)id;
    *state = 0;
    rb_protect(const_set_body, (VALUE)&a, state);
}

static VALUE
ivar_get_body(VALUE argp)
{
    struct obj_args *p = (struct obj_args *)argp;
    return rb_ivar_get(p->a, p->id);
}

uintptr_t
rpyyarv_ivar_get(uintptr_t obj, uintptr_t id, int *state)
{
    struct obj_args a;
    a.a = (VALUE)obj;
    a.id = (ID)id;
    *state = 0;
    VALUE r = rb_protect(ivar_get_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

static VALUE
ivar_set_body(VALUE argp)
{
    struct obj_args *p = (struct obj_args *)argp;
    rb_ivar_set(p->a, p->id, p->b);
    return Qnil;
}

void
rpyyarv_ivar_set(uintptr_t obj, uintptr_t id, uintptr_t val, int *state)
{
    struct obj_args a;
    a.a = (VALUE)obj;
    a.b = (VALUE)val;
    a.id = (ID)id;
    *state = 0;
    rb_protect(ivar_set_body, (VALUE)&a, state);
}

/* A corrupt shape tree would otherwise spin here forever. */
#define RPYYARV_SHAPE_MAX_DEPTH 256

int
rpyyarv_shape_iv_index(unsigned int shape_id, uintptr_t id, int *index)
{
    *index = -1;
    if (shape_id == INVALID_SHAPE_ID) return -1;
    /* A too-complex object keeps its ivars in an st_table, not in slots. */
    if (rb_shape_too_complex_p((shape_id_t)shape_id)) return -1;

    rb_shape_t *shape = RSHAPE((shape_id_t)shape_id);
    int depth = 0;
    while (RPYYARV_SHAPE_PARENT(shape) != INVALID_SHAPE_ID) {
        if (++depth > RPYYARV_SHAPE_MAX_DEPTH) return -1;
        if (shape->type == SHAPE_IVAR && shape->edge_name == (ID)id) {
            if (shape->next_field_index == 0) return -1;
            *index = (int)(shape->next_field_index - 1);
            return 1;
        }
        shape = RSHAPE(RPYYARV_SHAPE_PARENT(shape));
    }
    return 0;
}

/* Barrier half only: gc/default/default.c:6085 sets bits, allocating none. */
void
rpyyarv_obj_written(uintptr_t a, uintptr_t b)
{
    RB_OBJ_WRITTEN((VALUE)a, Qundef, (VALUE)b);
}

/* False when rb_gc_writebarrier is a modular-GC pointer, not that barrier. */
int
rpyyarv_wb_direct(void)
{
#if USE_MODULAR_GC
    return 0;
#else
    return 1;
#endif
}

void
rpyyarv_object_layout(long *out)
{
    out[0] = (int)SHAPE_FLAG_SHIFT;
    out[1] = (int)SHAPE_ID_NUM_BITS;
    out[2] = (long)RPYYARV_IV_HEAP_MASK;
    out[3] = (int)(offsetof(struct RObject, as.ary) / SIZEOF_VALUE);
    out[4] = (int)RUBY_T_MASK;
    out[5] = (int)RUBY_T_OBJECT;
    out[6] = (int)RUBY_FL_FREEZE;
    /* Nonzero puts the shape id in its own word, not in the flags read here. */
    out[7] = (int)RBASIC_SHAPE_ID_FIELD;
    out[8] = (int)RUBY_T_DATA;
    out[9] = (int)RPYYARV_FL_TYPED_DATA;
    /* Where a typed T_DATA keeps imemo/fields; RData puts a pointer here. */
    out[10] = (int)(offsetof(struct RTypedData, fields_obj) / SIZEOF_VALUE);
    /* Set on the objects ivar_ractor_check (variable.c:1220) may raise for. */
    out[11] = (int)RUBY_FL_SHAREABLE;
    /* A class keeps its ivars in the prime classext's fields_obj. */
    out[12] = (int)(offsetof(struct RClass_and_rb_classext_t, classext.fields_obj) / SIZEOF_VALUE);
    /* Only a boxable class holds another classext (internal/class.h:314). */
    out[13] = (int)RCLASS_BOXABLE;
    out[14] = (long)RPYYARV_IV_HEAP_BITS;
    out[15] = (int)RPYYARV_IV_HEAP_BASE;
    out[16] = (int)RPYYARV_IV_HEAP_IS_OBJECT;
}

/* Neither allocates nor raises, so boot.py may declare it without reenters. */
int
rpyyarv_shape_add_ivar_fits(unsigned int before, unsigned int after,
                            uintptr_t id, int *index)
{
    *index = -1;
    if (before == INVALID_SHAPE_ID || after == INVALID_SHAPE_ID) return 0;
    if (rb_shape_too_complex_p((shape_id_t)before)) return 0;
    if (rb_shape_too_complex_p((shape_id_t)after)) return 0;
    if (!RPYYARV_IV_RAW_ADD_P((shape_id_t)before)) return 0;
    /* Same flags and parent, so the shape id write changes only the offset. */
    if (!RSHAPE_DIRECT_CHILD_P((shape_id_t)before, (shape_id_t)after)) return 0;

    rb_shape_t *shape = RSHAPE((shape_id_t)after);
    if (shape->type != SHAPE_IVAR || shape->edge_name != (ID)id) return 0;
    /* One field more: the slot is the first unused, none left uninitialized. */
    if (shape->next_field_index != RSHAPE_LEN((shape_id_t)before) + 1) return 0;

    attr_index_t slot = shape->next_field_index - 1;
    /* When obj_field_set reallocates the fields (variable.c:1957): not raw. */
    if (slot >= RSHAPE_CAPACITY((shape_id_t)before)) return 0;

    *index = (int)slot;
    return 1;
}

void
rpyyarv_array_layout(int *out)
{
    out[0] = (int)RARRAY_EMBED_FLAG;
    out[1] = (int)RARRAY_EMBED_LEN_SHIFT;
    out[2] = (int)RARRAY_EMBED_LEN_MASK;
    out[3] = (int)(offsetof(struct RArray, as.heap.len) / SIZEOF_VALUE);
    out[4] = (int)(offsetof(struct RArray, as.heap.ptr) / SIZEOF_VALUE);
    out[5] = (int)(offsetof(struct RArray, as.ary) / SIZEOF_VALUE);
    out[6] = (int)RARRAY_SHARED_FLAG;
    out[7] = (int)RARRAY_SHARED_ROOT_FLAG;
    out[8] = (int)(offsetof(struct RArray, as.heap.aux.capa) / SIZEOF_VALUE);
    out[9] = (int)T_ARRAY;
}

void
rpyyarv_struct_layout(int *out)
{
    out[0] = (int)RSTRUCT_EMBED_LEN_MASK;
    out[1] = (int)RSTRUCT_EMBED_LEN_SHIFT;
    out[2] = (int)(offsetof(struct RStruct, as.heap.len) / SIZEOF_VALUE);
    out[3] = (int)(offsetof(struct RStruct, as.heap.ptr) / SIZEOF_VALUE);
    out[4] = (int)(offsetof(struct RStruct, as.ary) / SIZEOF_VALUE);
    out[5] = (int)T_STRUCT;
}

/* vm_opt_str_eq (vm_insnhelper.c:2540); rb_str_eql_internal cannot raise. */
uintptr_t
rpyyarv_str_eq(uintptr_t a, uintptr_t b)
{
    VALUE x = (VALUE)a, y = (VALUE)b;
    if (x == y) return (uintptr_t)Qtrue;
    if (!RB_TYPE_P(y, T_STRING)) return (uintptr_t)Qundef;
    return (uintptr_t)rb_str_eql_internal(x, y);
}

static VALUE
ary_resurrect_body(VALUE argp)
{
    struct obj_args *p = (struct obj_args *)argp;
    return rb_ary_resurrect(p->a);
}

uintptr_t
rpyyarv_ary_resurrect(uintptr_t ary, int *state)
{
    struct obj_args a;
    a.a = (VALUE)ary;
    *state = 0;
    VALUE r = rb_protect(ary_resurrect_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

struct ary_store_args {
    VALUE ary;
    VALUE val;
    long  idx;
};

static VALUE
ary_store_body(VALUE argp)
{
    struct ary_store_args *p = (struct ary_store_args *)argp;
    rb_ary_store(p->ary, p->idx, p->val);
    return Qnil;
}

void
rpyyarv_ary_store(uintptr_t ary, long idx, uintptr_t val, int *state)
{
    struct ary_store_args a;
    a.ary = (VALUE)ary;
    a.val = (VALUE)val;
    a.idx = idx;
    *state = 0;
    rb_protect(ary_store_body, (VALUE)&a, state);
}

static VALUE
ary_new_capa_body(VALUE argp)
{
    struct ary_store_args *p = (struct ary_store_args *)argp;
    return rb_ary_new_capa(p->idx);
}

uintptr_t
rpyyarv_ary_new_capa(long capa, int *state)
{
    struct ary_store_args a;
    a.idx = capa;
    *state = 0;
    VALUE r = rb_protect(ary_new_capa_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

/* No rb_protect: interp.py checks 0 <= capa; only NoMemoryError remains. */
uintptr_t
rpyyarv_ary_new_capa_fast(long capa)
{
    return (uintptr_t)rb_ary_new_capa(capa);
}

/* No rb_protect: a fresh array, unfrozen, unshared, 0 <= idx < capacity. */
void
rpyyarv_ary_store_fresh(uintptr_t ary, long idx, uintptr_t val)
{
    rb_ary_store((VALUE)ary, idx, (VALUE)val);
}

/* rb_ary_initialize's non-block half (array.c:1194): one VALUE, not copies. */
static VALUE
ary_new_filled_body(VALUE argp)
{
    struct ary_store_args *p = (struct ary_store_args *)argp;
    VALUE ary = rb_ary_resize(rb_ary_new_capa(p->idx), p->idx);
    if (p->val != Qnil) {
        /* ary_memfill: one barrier covers n copies of the same VALUE. */
        RARRAY_PTR_USE(ary, ptr, {
            for (long i = 0; i < p->idx; i++) ptr[i] = p->val;
            RB_OBJ_WRITTEN(ary, Qundef, p->val);
        });
    }
    return ary;
}

uintptr_t
rpyyarv_ary_new_filled(long len, uintptr_t val, int *state)
{
    struct ary_store_args a;
    a.val = (VALUE)val;
    a.idx = len;
    *state = 0;
    VALUE r = rb_protect(ary_new_filled_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

/* No rb_protect: 0 <= len <= ARY_NEW_FILL_MAX, so only NoMemoryError. */
uintptr_t
rpyyarv_ary_new_filled_fast(long len, uintptr_t val)
{
    struct ary_store_args a;
    a.val = (VALUE)val;
    a.idx = len;
    return (uintptr_t)ary_new_filled_body((VALUE)&a);
}

struct ary_cat_args {
    VALUE ary;
    const VALUE *elems;
    long n;
};

static VALUE
ary_cat_body(VALUE argp)
{
    struct ary_cat_args *p = (struct ary_cat_args *)argp;
    return rb_ary_cat(p->ary, p->elems, p->n);
}

void
rpyyarv_ary_cat(uintptr_t ary, int n, const uintptr_t *elems, int *state)
{
    VALUE buf[RPYYARV_MAX_ARGC];
    struct ary_cat_args a;
    int i;

    if (n < 0 || n > RPYYARV_MAX_ARGC) { *state = -1; return; }
    for (i = 0; i < n; i++) buf[i] = (VALUE)elems[i];

    a.ary = (VALUE)ary;
    a.elems = buf;
    a.n = n;
    *state = 0;
    rb_protect(ary_cat_body, (VALUE)&a, state);
}

struct range_args {
    VALUE low;
    VALUE high;
    int   excl;
};

static VALUE
range_new_body(VALUE argp)
{
    struct range_args *p = (struct range_args *)argp;
    return rb_range_new(p->low, p->high, p->excl);
}

uintptr_t
rpyyarv_range_new(uintptr_t low, uintptr_t high, int excl, int *state)
{
    struct range_args a;
    a.low = (VALUE)low;
    a.high = (VALUE)high;
    a.excl = excl;
    *state = 0;
    VALUE r = rb_protect(range_new_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

struct gvar_args {
    const char *name;
    VALUE val;
};

static VALUE
gvar_get_body(VALUE argp)
{
    struct gvar_args *p = (struct gvar_args *)argp;
    return rb_gv_get(p->name);
}

uintptr_t
rpyyarv_gvar_get(const char *name, int *state)
{
    struct gvar_args a;
    a.name = name;
    *state = 0;
    VALUE r = rb_protect(gvar_get_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

int
rpyyarv_gvar_defined(const char *name)
{
    return RTEST(rb_rpyyarv_gvar_defined(rb_intern(name))) ? 1 : 0;
}

static VALUE
gvar_set_body(VALUE argp)
{
    struct gvar_args *p = (struct gvar_args *)argp;
    return rb_gv_set(p->name, p->val);
}

void
rpyyarv_gvar_set(const char *name, uintptr_t val, int *state)
{
    struct gvar_args a;
    a.name = name;
    a.val = (VALUE)val;
    *state = 0;
    rb_protect(gvar_set_body, (VALUE)&a, state);
}

static rpyyarv_block_fn block_callback;

void
rpyyarv_set_block_callback(rpyyarv_block_fn fn)
{
    block_callback = fn;
}

/* Kept alive by the ifunc (imemo.c marks ifunc->data); dfree queues it. */
static long *dead_handles;
static int n_dead, cap_dead;

static void
handle_owner_dfree(void *p)
{
    if (n_dead == cap_dead) {
        int cap = cap_dead ? cap_dead * 2 : 64;
        long *grown = realloc(dead_handles, cap * sizeof(long));
        if (!grown) return; /* leak the slot rather than crash in sweep */
        dead_handles = grown;
        cap_dead = cap;
    }
    dead_handles[n_dead++] = (long)(uintptr_t)p - 1;
}

/* Swapped here, not in RPython: the copy needs none of our frames on stack. */
static rpyyarv_fiber_save_fn fiber_park_callback;
static rpyyarv_fiber_arrive_fn fiber_unpark_callback;
static rpyyarv_fiber_key_fn fiber_died_callback;
static long *foreign_dead_fibers;
static int n_foreign_dead, cap_foreign_dead;
static void **fiber_ss_base;
static void **fiber_ss_top;

static void
fiber_park(long key)
{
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
    char *buf = fiber_unpark_callback(key, stack_base, stack_size);
    char *base = (char *)*fiber_ss_base;
    long len;
    if (!buf) return;             /* a fiber that never parked: nothing saved */
    len = *(long *)buf;
    memcpy(base, buf + sizeof(long), (size_t)len);
    *fiber_ss_top = base + len;
    *(long *)buf = 0;             /* the copy is live again; trace nothing */
}

/* 4.1 frees a retiring Ractor's fibers on its own thread, which must not
 * run RPython: queue those keys for the main thread's next death notice. */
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
    hooks.park = fiber_park;
    hooks.unpark = fiber_unpark;
    hooks.born = born;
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

/* The owner traces its block's frames, so an unheld Proc dies with them. */
static void
handle_owner_dmark(void *p)
{
    if (handle_mark_callback)
        handle_mark_callback((long)(uintptr_t)p - 1);
}

static const rb_data_type_t handle_owner_type = {
    "rpyyarv/block_handle",
    { handle_owner_dmark, handle_owner_dfree, 0 },
    /* It holds a handle, no VALUE, so freezing it really does share it. */
    0, 0, RUBY_TYPED_FREE_IMMEDIATELY | RUBY_TYPED_FROZEN_SHAREABLE
};

long
rpyyarv_pop_dead_handle(void)
{
    return n_dead ? dead_handles[--n_dead] : -1;
}

long
rpyyarv_dead_handle_count(void)
{
    return n_dead;
}

/* Handle procs capture this self: a rebind test that no receiver collides. */
static VALUE block_self_sentinel = Qnil;

static VALUE
sentinel_self(void)
{
    if (NIL_P(block_self_sentinel)) {
        block_self_sentinel = rb_obj_alloc(rb_cBasicObject);
        /* Frozen so Ractor.make_shareable can walk a handle Proc's self. */
        rb_obj_freeze(block_self_sentinel);
        rb_gc_register_mark_object(block_self_sentinel);
    }
    return block_self_sentinel;
}

uintptr_t
rpyyarv_block_sentinel(void)
{
    return (uintptr_t)sentinel_self();
}

int
rpyyarv_kw_hash_p(uintptr_t h)
{
    return (RB_TYPE_P((VALUE)h, T_HASH) &&
            (RBASIC((VALUE)h)->flags & RHASH_PASS_AS_KEYWORDS)) ? 1 : 0;
}

static VALUE
kw_hash_dup_body(VALUE h)
{
    VALUE dup = rb_hash_dup(h);
    FL_SET(dup, RHASH_PASS_AS_KEYWORDS);
    return dup;
}

/* A flagged copy, as Hash.ruby2_keywords_hash makes; the input is unharmed. */
uintptr_t
rpyyarv_kw_hash_dup(uintptr_t h, int *state)
{
    *state = 0;
    VALUE r = rb_protect(kw_hash_dup_body, (VALUE)h, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

static VALUE
block_yielder(RB_BLOCK_CALL_FUNC_ARGLIST(yielded, callback_arg))
{
    /* On the machine stack: the yielded values stay scannable until copied. */
    VALUE buf[RPYYARV_MAX_ARGC];
    int i, n = argc;
    VALUE r, here;
    int acquired;

    (void)yielded;
    (void)blockarg;
    if (!block_callback) return Qnil;
    acquired = enter_rpython(
        FIXNUM_P(callback_arg) ? (long)FIX2LONG(callback_arg) :
        (long)(uintptr_t)RTYPEDDATA_DATA(callback_arg) - 1);
    if (n < 0) n = 0;
    if (n > RPYYARV_MAX_ARGC) n = RPYYARV_MAX_ARGC;
    for (i = 0; i < n; i++) buf[i] = argv[i];
    /* A Fixnum handle is permanent (proc_new); a TypedData one is GC-owned. */
    here = rb_current_receiver();
    {
        VALUE bowner = Qnil;
        ID bmid = 0;
        VALUE bproc = Qnil;
        /* Run as a bmethod, the proc IS the method: super needs its identity.
           The proc must be this very handle-proc, not an enclosing bmethod. */
        if (rb_rpyyarv_frame_bmethod(&bowner, &bmid, &bproc) &&
            rb_rpyyarv_ifunc_data(bproc, block_yielder) != callback_arg) {
            bowner = Qnil;
            bmid = 0;
        }
        r = (VALUE)block_callback(FIXNUM_P(callback_arg)
                              ? (long)FIX2LONG(callback_arg)
                              : (long)(uintptr_t)RTYPEDDATA_DATA(callback_arg) - 1,
                              n, (uintptr_t *)buf, (uintptr_t)here,
                              (uintptr_t)bowner, (uintptr_t)bmid,
                              rb_keyword_given_p() ? 1 : 0);
    }
    /* The block left early and parked why; abort the CRuby method. */
    if (block_unwind) {
        int how = block_unwind;
        block_unwind = 0;
        leave_rpython(acquired);
        if (how == 2) {
            int tag = pending_tag;
            pending_tag = 0;
            /* Our frames are gone; the tag can finish the jump it started. */
            if (tag) rb_jump_tag(tag);
        }
        if (how == 3) {
            VALUE e = block_exc;
            block_exc = Qnil;
            rb_exc_raise(e);
        }
        rb_raise(unwind_class(), "rpyyarv: non-local exit from a block");
    }
    leave_rpython(acquired);
    return r;
}

struct blockcall_args {
    VALUE recv;
    ID    mid;
    int   argc;
    const VALUE *argv;
    long  handle;
    void *native_iseq;
    void *native_cref;
    /* RB_PASS_KEYWORDS when the last argument is a keyword Hash. */
    int   kw_splat;
};

static VALUE
call_with_block_body(VALUE argp)
{
    struct blockcall_args *a = (struct blockcall_args *)argp;
    if (a->recv == rb_cRactor && a->mid == rb_intern("new") &&
            a->native_iseq) {
        VALUE proc = native_proc_for(a->native_iseq, a->native_cref);
        return rb_rpyyarv_call_with_proc_kw(a->recv, a->mid, a->argc,
                                            a->argv, proc, a->kw_splat);
    }
    VALUE owner = TypedData_Wrap_Struct(0, &handle_owner_type,
                                        (void *)(uintptr_t)(a->handle + 1));
    /* FCALL like rb_block_call, but the block self is the rebind sentinel. */
    return rb_rpyyarv_block_call_kw(a->recv, a->mid, a->argc, a->argv,
                                    block_yielder, owner, a->kw_splat,
                                    sentinel_self());
}

struct proccall_args {
    VALUE recv;
    ID    mid;
    int   argc;
    const VALUE *argv;
    VALUE proc;
    int   kw_splat;
};

static VALUE
call_with_proc_body(VALUE argp)
{
    struct proccall_args *a = (struct proccall_args *)argp;
    /* Private-allowed like rb_funcallv; funcall_with_block is public-only. */
    return rb_rpyyarv_call_with_proc_kw(a->recv, a->mid, a->argc, a->argv,
                                        a->proc, a->kw_splat);
}

/* The Proc itself, not an ifunc: a bounce through RPyYARV loses its cref. */
uintptr_t
rpyyarv_call_with_proc(uintptr_t recv, uintptr_t mid, int argc,
                       const uintptr_t *argv, uintptr_t proc, int kw,
                       int *state)
{
    VALUE buf[RPYYARV_MAX_ARGC];
    struct proccall_args a;
    int i;

    if (argc < 0 || argc > RPYYARV_MAX_ARGC) {
        *state = -1;
        return (uintptr_t)Qnil;
    }
    for (i = 0; i < argc; i++) buf[i] = (VALUE)argv[i];

    a.recv = (VALUE)recv;
    a.mid = (ID)mid;
    a.argc = argc;
    a.argv = buf;
    a.proc = proc ? (VALUE)proc : Qnil;
    a.kw_splat = kw ? RB_PASS_KEYWORDS : RB_NO_KEYWORDS;

    *state = 0;
    VALUE r = protect_send(call_with_proc_body, (VALUE)&a, state);
    /* A foreign Proc's break/return names a frame outside ours. Park the tag
       for the trampoline to re-issue; errinfo holds the throw's target, so it
       is left alone and never read as an exception. */
    if (*state && *state != RUBY_TAG_RAISE) {
        pending_tag = *state;
        *state = RPYYARV_PARKED_TAG;
        return (uintptr_t)Qnil;
    }
    absorb_unwind(state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

uintptr_t
rpyyarv_call_with_block(uintptr_t recv, uintptr_t mid, int argc,
                        const uintptr_t *argv, long handle, void *native_iseq,
                        void *native_cref, int kw, int *state)
{
    VALUE buf[RPYYARV_MAX_ARGC];
    struct blockcall_args a;
    int i;

    if (argc < 0 || argc > RPYYARV_MAX_ARGC) {
        *state = -1;
        return (uintptr_t)Qnil;
    }
    for (i = 0; i < argc; i++) buf[i] = (VALUE)argv[i];

    a.recv = (VALUE)recv;
    a.mid = (ID)mid;
    a.argc = argc;
    a.argv = buf;
    a.handle = handle;
    a.native_iseq = native_iseq;
    a.native_cref = native_cref;
    a.kw_splat = kw ? RB_PASS_KEYWORDS : RB_NO_KEYWORDS;

    int ractor_new = (VALUE)recv == rb_cRactor &&
                     (ID)mid == rb_intern("new");
    if (ractor_new && native_iseq) prepare_native_ractors();
    if (ractor_new && !native_iseq) prepare_ractor_block(handle);
    *state = 0;
    VALUE r = protect_send(call_with_block_body, (VALUE)&a, state);
    if (ractor_new && native_iseq && !*state) remember_native_ractor(r);
    if (ractor_new && !native_iseq && *state) cancel_ractor_block(handle);
    absorb_unwind(state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

static rpyyarv_tramp_fn tramp_callback;

void
rpyyarv_set_trampoline_callback(rpyyarv_tramp_fn fn)
{
    tramp_callback = fn;
    rb_rpyyarv_set_iseq_hook(fn ? native_iseq_for : NULL);
}

struct yield_args {
    int argc;
    const VALUE *argv;
    int kw;
};

static VALUE
yield_body(VALUE argp)
{
    struct yield_args *p = (struct yield_args *)argp;
    if (p->kw) return rb_yield_values_kw(p->argc, p->argv, RB_PASS_KEYWORDS);
    return rb_yield_values2(p->argc, p->argv);
}

/* Yield to the block of the trampoline frame we are still inside, so that a
   CRuby block's rb_iter_break finds its own frame as the target. Calling a
   proc-ized copy instead leaves vm_throw with no matching frame.
   state: 0 value, 1 the block broke, 2 it raised. */
uintptr_t
rpyyarv_yield_values(int argc, const uintptr_t *argv, int kw, int *state)
{
    struct yield_args a;
    int st = 0;
    VALUE r;
    a.argc = argc;
    a.argv = (const VALUE *)argv;
    a.kw = kw;
    *state = 0;
    VALUE saved = rb_errinfo();
    r = rb_protect(yield_body, (VALUE)&a, &st);
    if (st == 0) return (uintptr_t)r;
    if (st == RUBY_TAG_RAISE) {
        *state = 2;
        return (uintptr_t)Qnil;
    }
    if (st == RUBY_TAG_BREAK) {
        /* The value rides in the tag, which rb_protect does not hand back;
           every CRuby iterator that breaks ignores what `each` returned. */
        *state = 1;
        rb_set_errinfo(saved);
        return (uintptr_t)Qnil;
    }
    /* return/next/redo/retry/throw belong to a frame further out. Park the
       tag and re-issue it once the RPython frames have unwound. */
    pending_tag = st;
    *state = 3;
    return (uintptr_t)Qnil;
}

static VALUE
rpyyarv_trampoline(int argc, VALUE *argv, VALUE self)
{
    /* argv is on the VM stack, already covered by rb_execution_context_mark. */
    ID mid = rb_frame_this_func();
    /* super/bind_call name an owner; resolving from self would re-derive. */
    VALUE owner = rb_rpyyarv_frame_owner();
    /* The def survives alias/define_method copies where (owner, mid) lies. */
    uintptr_t defkey = (uintptr_t)rb_rpyyarv_frame_method_def();
    VALUE blockproc = rb_block_given_p() ? rb_block_proc() : Qnil;
    /* A -1 cfunc gets the keyword Hash as a positional; only this flags it. */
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
    acquired = enter_rpython(-1);
    r = (VALUE)tramp_callback((uintptr_t)self, (uintptr_t)mid,
                              (uintptr_t)owner, defkey, argc,
                              (uintptr_t *)argv, (uintptr_t)blockproc, kw,
                              &status, (uintptr_t *)&err);
    leave_rpython(acquired);
    /* Raised here: an RPython exception must not unwind through this frame. */
    if (status == RPYYARV_TRAMP_RAISE) rb_exc_raise(err);
    if (status == RPYYARV_TRAMP_UNWIND) {
        rb_raise(unwind_class(), "rpyyarv: non-local exit from a method");
    }
    if (status == RPYYARV_TRAMP_JUMPTAG) {
        int tag = pending_tag;
        pending_tag = 0;
        /* Our frames are gone; the tag can finish the jump it started. */
        if (tag) rb_jump_tag(tag);
    }
    if (status != RPYYARV_TRAMP_OK) {
        rb_exc_raise(rb_exc_new_str(rb_eNotImpError, err));
    }
    return r;
}

struct defmeth_args {
    VALUE klass;
    ID    mid;
    int   visibility;   /* 0 public, 1 private, 2 protected */
    const rb_iseq_t *native_iseq;
    const void *native_cref;
    const void *def;
};

static VALUE
define_method_body(VALUE argp)
{
    struct defmeth_args *p = (struct defmeth_args *)argp;
    /* Visibility up front, and the def before method_added: CRuby sets both
       that way, and a hook that replaces the method must not steal our def. */
    p->def = rb_rpyyarv_add_cfunc(
        p->klass, p->mid, RUBY_METHOD_FUNC(rpyyarv_trampoline),
        p->visibility == 2 ? METHOD_VISI_PROTECTED :
        (p->visibility == 1 ? METHOD_VISI_PRIVATE : METHOD_VISI_PUBLIC));
    if (p->native_iseq) {
        struct rpyyarv_native_method *entry = malloc(sizeof(*entry));
        if (!entry) rb_memerror();
        entry->def = p->def;
        entry->klass = p->klass;
        entry->mid = p->mid;
        entry->iseq = p->native_iseq;
        entry->cref = p->native_cref;
        entry->me = NULL;
        pthread_mutex_lock(&rpyyarv_native_lock);
        entry->next = rpyyarv_native_methods;
        rpyyarv_native_methods = entry;
        if (!rpyyarv_native_by_def) rpyyarv_native_by_def = st_init_numtable();
        st_insert(rpyyarv_native_by_def, (st_data_t)p->def,
                  (st_data_t)p->native_iseq);
        pthread_mutex_unlock(&rpyyarv_native_lock);
    }
    return Qnil;
}

uintptr_t
rpyyarv_define_method(uintptr_t klass, uintptr_t mid, int visibility,
                      void *native_iseq, void *native_cref, int *state)
{
    struct defmeth_args a;
    a.klass = (VALUE)klass;
    a.mid = (ID)mid;
    a.visibility = visibility;
    a.native_iseq = native_iseq;
    a.native_cref = native_cref;
    a.def = NULL;
    *state = 0;
    rb_protect(define_method_body, (VALUE)&a, state);
    if (*state) return 0;
    /* The def identity aliases and define_method(Method) copies share. */
    return (uintptr_t)a.def;
}

static VALUE
proc_new_body(VALUE handle)
{
    /* The ifunc marks its data (imemo.c), so the owner lives with the Proc. */
    VALUE owner = TypedData_Wrap_Struct(0, &handle_owner_type,
                                        (void *)(uintptr_t)(FIX2LONG(handle) + 1));
    return rb_rpyyarv_proc_new(block_yielder, owner, sentinel_self());
}

uintptr_t
rpyyarv_proc_new(long handle, int *state)
{
    *state = 0;
    VALUE r = rb_protect(proc_new_body, LONG2FIX(handle), state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

int
rpyyarv_is_proc(uintptr_t v)
{
    return rb_obj_is_proc((VALUE)v) == Qtrue ? 1 : 0;
}

const char *
rpyyarv_id_name(uintptr_t id)
{
    return rb_id2name((ID)id);
}

/* The handle a live handle-proc stands for, from the proc itself; -1 else. */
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

int
rpyyarv_is_class(uintptr_t v)
{
    VALUE val = (VALUE)v;
    if (SPECIAL_CONST_P(val)) return 0;
    return (RB_TYPE_P(val, T_CLASS) || RB_TYPE_P(val, T_MODULE)) ? 1 : 0;
}

void
rpyyarv_gc_register_mark_object(uintptr_t v)
{
    if (SPECIAL_CONST_P((VALUE)v)) return;
    rb_gc_register_mark_object((VALUE)v);
}

uintptr_t
rpyyarv_swap_errinfo(uintptr_t v)
{
    VALUE prev = rb_errinfo();
    rb_set_errinfo((VALUE)v);
    return (uintptr_t)prev;
}

static VALUE
obj_is_kind_of_body(VALUE argp)
{
    struct obj_args *p = (struct obj_args *)argp;
    return rb_obj_is_kind_of(p->a, p->b);
}

int
rpyyarv_obj_is_kind_of(uintptr_t obj, uintptr_t klass, int *state)
{
    struct obj_args a;
    a.a = (VALUE)obj;
    a.b = (VALUE)klass;
    *state = 0;
    VALUE r = rb_protect(obj_is_kind_of_body, (VALUE)&a, state);
    if (*state) return 0;
    return RTEST(r) ? 1 : 0;
}

int
rpyyarv_cleanup_with_error(uintptr_t err)
{
    rb_set_errinfo((VALUE)err);
    return ruby_cleanup(6);      /* RUBY_TAG_RAISE */
}

struct hash_args {
    VALUE hash;
    VALUE key;
    VALUE val;
    long  capa;
};

static VALUE
hash_new_capa_body(VALUE argp)
{
    struct hash_args *p = (struct hash_args *)argp;
    return rb_hash_new_capa(p->capa);
}

uintptr_t
rpyyarv_hash_new_capa(long capa, int *state)
{
    struct hash_args a;
    a.capa = capa;
    *state = 0;
    VALUE r = rb_protect(hash_new_capa_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

static VALUE
hash_aset_body(VALUE argp)
{
    struct hash_args *p = (struct hash_args *)argp;
    return rb_hash_aset(p->hash, p->key, p->val);
}

void
rpyyarv_hash_aset(uintptr_t hash, uintptr_t key, uintptr_t val, int *state)
{
    struct hash_args a;
    a.hash = (VALUE)hash;
    a.key = (VALUE)key;
    a.val = (VALUE)val;
    *state = 0;
    rb_protect(hash_aset_body, (VALUE)&a, state);
}

static VALUE
hash_resurrect_body(VALUE argp)
{
    struct hash_args *p = (struct hash_args *)argp;
    return rb_hash_dup(p->hash);
}

uintptr_t
rpyyarv_hash_resurrect(uintptr_t hash, int *state)
{
    struct hash_args a;
    a.hash = (VALUE)hash;
    *state = 0;
    VALUE r = rb_protect(hash_resurrect_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

long
rpyyarv_hash_size(uintptr_t hash)
{
    /* Not RHASH_SIZE: internal/hash.h undefines it. */
    return (long)rb_hash_size_num((VALUE)hash);
}

static VALUE
hash_lookup_body(VALUE argp)
{
    struct hash_args *p = (struct hash_args *)argp;
    return rb_hash_lookup2(p->hash, p->key, Qundef);
}

uintptr_t
rpyyarv_hash_lookup(uintptr_t hash, uintptr_t key, int *state)
{
    struct hash_args a;
    a.hash = (VALUE)hash;
    a.key = (VALUE)key;
    *state = 0;
    VALUE r = rb_protect(hash_lookup_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qundef;
    return (uintptr_t)r;
}

static VALUE
hash_delete_body(VALUE argp)
{
    struct hash_args *p = (struct hash_args *)argp;
    return rb_hash_delete(p->hash, p->key);
}

void
rpyyarv_hash_delete(uintptr_t hash, uintptr_t key, int *state)
{
    struct hash_args a;
    a.hash = (VALUE)hash;
    a.key = (VALUE)key;
    *state = 0;
    rb_protect(hash_delete_body, (VALUE)&a, state);
}

static VALUE
hash_aref_body(VALUE argp)
{
    struct hash_args *p = (struct hash_args *)argp;
    return rb_hash_aref(p->hash, p->key);
}

/* Hash#[] whole: hit, miss and the default, in one protected call. */
uintptr_t
rpyyarv_hash_aref_v(uintptr_t hash, uintptr_t key, int *state)
{
    struct hash_args a;
    a.hash = (VALUE)hash;
    a.key = (VALUE)key;
    *state = 0;
    VALUE r = rb_protect(hash_aref_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

/* An immediate or String key cannot reenter Ruby; Qundef on miss. */
uintptr_t
rpyyarv_hash_lookup_fast(uintptr_t hash, uintptr_t key)
{
    return (uintptr_t)rb_hash_lookup2((VALUE)hash, (VALUE)key, Qundef);
}

/* As above for store; the caller already checked the frozen bit. */
uintptr_t
rpyyarv_hash_aset_fast(uintptr_t hash, uintptr_t key, uintptr_t val)
{
    return (uintptr_t)rb_hash_aset((VALUE)hash, (VALUE)key, (VALUE)val);
}

static int
hash_pairs_i(VALUE key, VALUE val, VALUE out)
{
    rb_ary_push(out, key);
    rb_ary_push(out, val);
    return ST_CONTINUE;
}

static VALUE
hash_pairs_body(VALUE h)
{
    VALUE out = rb_ary_new_capa(2 * (long)rb_hash_size_num(h));
    rb_hash_foreach(h, hash_pairs_i, out);
    return out;
}

/* [k0, v0, k1, v1, ...] in entry order: one call, one Array. */
uintptr_t
rpyyarv_hash_pairs(uintptr_t hash, int *state)
{
    *state = 0;
    VALUE r = rb_protect(hash_pairs_body, (VALUE)hash, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

struct alias_var_args {
    VALUE sym1;
    VALUE sym2;
};

static VALUE
alias_variable_body(VALUE argp)
{
    struct alias_var_args *a = (struct alias_var_args *)argp;
    rb_alias_variable(SYM2ID(a->sym1), SYM2ID(a->sym2));
    return Qnil;
}

/* `alias $new $old` (vm.c m_core_set_variable_alias). */
uintptr_t
rpyyarv_alias_variable(uintptr_t sym1, uintptr_t sym2, int *state)
{
    struct alias_var_args a;
    a.sym1 = (VALUE)sym1;
    a.sym2 = (VALUE)sym2;
    *state = 0;
    VALUE r = rb_protect(alias_variable_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

static VALUE
set_include_body(VALUE argp)
{
    struct hash_args *p = (struct hash_args *)argp;
    return rb_set_lookup(p->hash, p->key) ? Qtrue : Qfalse;
}

/* Set#include? of an exact core Set; #hash may be Ruby, so protected. */
uintptr_t
rpyyarv_set_include(uintptr_t set, uintptr_t elt, int *state)
{
    VALUE s = (VALUE)set;
    struct hash_args a;
    *state = 0;
    if (SPECIAL_CONST_P(s) || rb_class_of(s) != rb_cSet)
        return (uintptr_t)Qundef;
    a.hash = s;
    a.key = (VALUE)elt;
    VALUE r = rb_protect(set_include_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

static VALUE
str_push_body(VALUE argp)
{
    struct hash_args *p = (struct hash_args *)argp;
    return rb_str_concat(p->hash, p->key);
}

/* String#<< needing encoding negotiation or the frozen check: both raise. */
uintptr_t
rpyyarv_str_push(uintptr_t str, uintptr_t other, int *state)
{
    struct hash_args a;
    *state = 0;
    if (!RB_TYPE_P((VALUE)str, T_STRING) || !RB_TYPE_P((VALUE)other, T_STRING))
        return (uintptr_t)Qundef;
    a.hash = (VALUE)str;
    a.key = (VALUE)other;
    VALUE r = rb_protect(str_push_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

/* Integer#to_s, no base: rb_fix2str never re-enters Ruby for a FIXNUM. */
uintptr_t
rpyyarv_int_to_s(uintptr_t v)
{
    if (!FIXNUM_P((VALUE)v)) return (uintptr_t)Qundef;
    return (uintptr_t)rb_fix2str((VALUE)v, 10);
}

/* String#casecmp of two 7-bit Strings: the ASCII fold CRuby uses there. */
uintptr_t
rpyyarv_str_casecmp(uintptr_t a, uintptr_t b)
{
    VALUE s1 = (VALUE)a, s2 = (VALUE)b;
    const char *p1, *p2;
    long l1, l2, i, n;
    if (!RB_TYPE_P(s1, T_STRING) || !RB_TYPE_P(s2, T_STRING))
        return (uintptr_t)Qundef;
    if (rb_enc_str_coderange(s1) != ENC_CODERANGE_7BIT ||
        rb_enc_str_coderange(s2) != ENC_CODERANGE_7BIT)
        return (uintptr_t)Qundef;
    p1 = RSTRING_PTR(s1); p2 = RSTRING_PTR(s2);
    l1 = RSTRING_LEN(s1); l2 = RSTRING_LEN(s2);
    n = l1 < l2 ? l1 : l2;
    for (i = 0; i < n; i++) {
        int c1 = p1[i], c2 = p2[i];
        if (c1 >= 'A' && c1 <= 'Z') c1 += 32;
        if (c2 >= 'A' && c2 <= 'Z') c2 += 32;
        if (c1 != c2) return (uintptr_t)INT2FIX(c1 < c2 ? -1 : 1);
    }
    if (l1 != l2) return (uintptr_t)INT2FIX(l1 < l2 ? -1 : 1);
    return (uintptr_t)INT2FIX(0);
}

struct gsub2_args {
    VALUE recv;
    VALUE pat;
    VALUE rep;
    ID mid;
};

static VALUE
str_gsub2_body(VALUE argp)
{
    struct gsub2_args *a = (struct gsub2_args *)argp;
    VALUE argv[2];
    argv[0] = a->pat;
    argv[1] = a->rep;
    return rb_funcallv(a->recv, a->mid, 2, argv);
}

/* gsub/sub, backref-free replacement: only encoding and timeout raise. */
uintptr_t
rpyyarv_str_gsub2(uintptr_t str, uintptr_t pat, uintptr_t rep, uintptr_t mid,
                  int *state)
{
    VALUE s = (VALUE)str, p = (VALUE)pat, r = (VALUE)rep;
    struct gsub2_args a;
    const char *rp;
    long rl;
    *state = 0;
    if (!RB_TYPE_P(s, T_STRING) || !RB_TYPE_P(r, T_STRING))
        return (uintptr_t)Qundef;
    if (!RB_TYPE_P(p, T_REGEXP) && !RB_TYPE_P(p, T_STRING))
        return (uintptr_t)Qundef;
    RSTRING_GETMEM(r, rp, rl);
    if (memchr(rp, '\\', rl))
        return (uintptr_t)Qundef;
    if (!rb_enc_compatible(s, p) || !rb_enc_compatible(s, r))
        return (uintptr_t)Qundef;
    a.recv = s; a.pat = p; a.rep = r; a.mid = (ID)mid;
    {
        VALUE ret = rb_protect(str_gsub2_body, (VALUE)&a, state);
        if (*state) return (uintptr_t)Qnil;
        return (uintptr_t)ret;
    }
}

/* String#<=> for two Strings. */
uintptr_t
rpyyarv_str_cmp(uintptr_t a, uintptr_t b)
{
    if (!RB_TYPE_P((VALUE)a, T_STRING) || !RB_TYPE_P((VALUE)b, T_STRING))
        return (uintptr_t)Qundef;
    return (uintptr_t)INT2FIX(rb_str_cmp((VALUE)a, (VALUE)b));
}

/* String#downcase/#upcase and bang forms for 7-bit strings: a byte map. */
static uintptr_t
str_change_case(uintptr_t str, int up, int bang)
{
    VALUE s = (VALUE)str;
    long i, len;
    char *p;
    int changed = 0;
    if (!RB_TYPE_P(s, T_STRING)) return (uintptr_t)Qundef;
    if (rb_enc_str_coderange(s) != ENC_CODERANGE_7BIT)
        return (uintptr_t)Qundef;
    if (bang && OBJ_FROZEN(s)) return (uintptr_t)Qundef;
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
    if (bang && !changed) return (uintptr_t)Qnil;
    return (uintptr_t)s;
}

uintptr_t
rpyyarv_str_downcase(uintptr_t s) { return str_change_case(s, 0, 0); }
uintptr_t
rpyyarv_str_downcase_bang(uintptr_t s) { return str_change_case(s, 0, 1); }
uintptr_t
rpyyarv_str_upcase(uintptr_t s) { return str_change_case(s, 1, 0); }
uintptr_t
rpyyarv_str_upcase_bang(uintptr_t s) { return str_change_case(s, 1, 1); }

/* Symbol#to_s itself: chilled on 4.0, the frozen name on 4.1. */
uintptr_t
rpyyarv_sym_to_s(uintptr_t v)
{
    if (!SYMBOL_P((VALUE)v)) return (uintptr_t)Qundef;
    return (uintptr_t)rb_sym_to_s((VALUE)v);
}

/* String#dup on the exact class, whose initialize_copy is C. */
uintptr_t
rpyyarv_str_dup(uintptr_t v)
{
    VALUE s = (VALUE)v;
    if (!RB_TYPE_P(s, T_STRING) || rb_obj_class(s) != rb_cString)
        return (uintptr_t)Qundef;
    return (uintptr_t)rb_str_dup(s);
}

/* putstring/putchilledstring: rb_ec_str_resurrect, which libruby keeps local. */
uintptr_t
rpyyarv_str_resurrect(uintptr_t v, int chilled)
{
    VALUE s = rb_str_resurrect((VALUE)v);
    if (chilled) FL_SET_RAW(s, STR_CHILLED_LITERAL);
    return (uintptr_t)s;
}

/* String#start_with? of a same-encoding String: a byte compare, no raise. */
uintptr_t
rpyyarv_str_start_with(uintptr_t str, uintptr_t prefix)
{
    VALUE s = (VALUE)str;
    VALUE p = (VALUE)prefix;
    long ls, lp;
    if (!RB_TYPE_P(s, T_STRING) || !RB_TYPE_P(p, T_STRING))
        return (uintptr_t)Qundef;
    if (ENCODING_GET(s) != ENCODING_GET(p))
        return (uintptr_t)Qundef;
    ls = RSTRING_LEN(s);
    lp = RSTRING_LEN(p);
    if (lp > ls) return (uintptr_t)Qfalse;
    return memcmp(RSTRING_PTR(s), RSTRING_PTR(p), lp) == 0
        ? (uintptr_t)Qtrue : (uintptr_t)Qfalse;
}

static VALUE
to_hash_type_body(VALUE argp)
{
    struct hash_args *p = (struct hash_args *)argp;
    /* What rb_to_hash_type is (hash.c:1869); that one is not exported. */
    return rb_convert_type(p->hash, T_HASH, "Hash", "to_hash");
}

uintptr_t
rpyyarv_to_hash_type(uintptr_t v, int *state)
{
    struct hash_args a;
    a.hash = (VALUE)v;
    *state = 0;
    VALUE r = rb_protect(to_hash_type_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

static VALUE
hash_keys_body(VALUE argp)
{
    struct hash_args *p = (struct hash_args *)argp;
    return rb_funcall(p->hash, rb_intern("keys"), 0);
}

uintptr_t
rpyyarv_hash_keys(uintptr_t hash, int *state)
{
    struct hash_args a;
    a.hash = (VALUE)hash;
    *state = 0;
    VALUE r = rb_protect(hash_keys_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

/* rb_check_to_array is internal; this is the same to_a conversion. */
static VALUE
check_to_array(VALUE v)
{
    return rb_check_convert_type(v, T_ARRAY, "Array", "to_a");
}

struct splat_args {
    VALUE ary;
    int   flag;
};

/* vm_splat_array, minus the frozen-empty-array shortcut it takes at flag==0. */
static VALUE
splat_array_body(VALUE argp)
{
    struct splat_args *p = (struct splat_args *)argp;
    VALUE tmp;
    if (NIL_P(p->ary)) return rb_ary_new();
    /* to_a, as rb_check_to_array does; to_ary leaves a Range as [range]. */
    tmp = check_to_array(p->ary);
    if (NIL_P(tmp)) return rb_ary_new3(1, p->ary);
    if (p->flag) return rb_ary_dup(tmp);
    return tmp;
}

uintptr_t
rpyyarv_splat_array(uintptr_t ary, int flag, int *state)
{
    struct splat_args a;
    a.ary = (VALUE)ary;
    a.flag = flag;
    *state = 0;
    VALUE r = rb_protect(splat_array_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

struct concat_args {
    VALUE ary1, ary2;
    int   to;
};

/* vm_concat_array and vm_concat_to_array (vm_insnhelper.c:5692). */
static VALUE
concat_array_body(VALUE argp)
{
    struct concat_args *p = (struct concat_args *)argp;
    VALUE tmp1, tmp2;
    if (p->to) {
        if (NIL_P(p->ary2)) return p->ary1;
        tmp2 = check_to_array(p->ary2);
        if (NIL_P(tmp2)) return rb_ary_push(p->ary1, p->ary2);
        return rb_ary_concat(p->ary1, tmp2);
    }
    tmp1 = check_to_array(p->ary1);
    tmp2 = check_to_array(p->ary2);
    if (NIL_P(tmp1)) tmp1 = rb_ary_new3(1, p->ary1);
    if (tmp1 == p->ary1) tmp1 = rb_ary_dup(p->ary1);
    if (NIL_P(tmp2)) return rb_ary_push(tmp1, p->ary2);
    return rb_ary_concat(tmp1, tmp2);
}

uintptr_t
rpyyarv_concat_array(uintptr_t ary1, uintptr_t ary2, int to, int *state)
{
    struct concat_args a;
    a.ary1 = (VALUE)ary1;
    a.ary2 = (VALUE)ary2;
    a.to = to;
    *state = 0;
    VALUE r = rb_protect(concat_array_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

/* FrozenCore has no constant (vm.c:4274); only the exported variable. */
extern VALUE rb_mRubyVMFrozenCore;

uintptr_t
rpyyarv_vm_core(void)
{
    return (uintptr_t)rb_mRubyVMFrozenCore;
}

/* 4.0's core#hash_merge_ptr merges into its argument; f01bf185f6 made it
   copy and moved the in-place merge to core#hash_merge_bang_ptr. */
int
rpyyarv_vmcore_merge_ptr_in_place(void)
{
    VALUE args[3] = { rb_hash_new(), ID2SYM(rb_intern("k")), Qnil };
    return rb_funcallv(rb_mRubyVMFrozenCore, rb_intern("core#hash_merge_ptr"),
                       3, args) == args[0];
}

struct arity_args {
    int given;
    int min;
    int max;
};

struct kwerr_args {
    const char *kind;
    VALUE keys;
};

/* rb_keyword_error_new (class.c:2859), which libruby does not export. */
static VALUE
keyword_error_body(VALUE argp)
{
    struct kwerr_args *p = (struct kwerr_args *)argp;
    long i = 0, len = RARRAY_LEN(p->keys);
    VALUE mesg = rb_sprintf("%s keyword%.*s", p->kind, len > 1, "s");

    if (len > 0) {
        rb_str_cat_cstr(mesg, ": ");
        while (1) {
            rb_str_append(mesg, rb_inspect(RARRAY_AREF(p->keys, i)));
            if (++i >= len) break;
            rb_str_cat_cstr(mesg, ", ");
        }
    }
    return rb_exc_new_str(rb_eArgError, mesg);
}

/* rb_arity_error_new (vm_insnhelper.c:487), which is static there. */
static VALUE
arity_error_body(VALUE argp)
{
    struct arity_args *p = (struct arity_args *)argp;
    VALUE mesg = rb_sprintf("wrong number of arguments (given %d, expected %d",
                            p->given, p->min);
    if (p->min == p->max) {
        /* max is not needed */
    }
    else if (p->max < 0) {
        rb_str_cat_cstr(mesg, "+");
    }
    else {
        rb_str_catf(mesg, "..%d", p->max);
    }
    rb_str_cat_cstr(mesg, ")");
    return rb_exc_new_str(rb_eArgError, mesg);
}

struct localjump_args {
    const char *mesg;
    VALUE value;
    int reason;
};

/* make_localjump_error (vm.c:2175), which is static there. */
static VALUE
local_jump_error_body(VALUE argp)
{
    struct localjump_args *p = (struct localjump_args *)argp;
    VALUE exc = rb_exc_new2(rb_eLocalJumpError, p->mesg);
    const char *reason = "noreason";
    switch (p->reason) {
      case 1: reason = "return"; break;
      case 2: reason = "break";  break;
      case 3: reason = "next";   break;
      case 4: reason = "retry";  break;
      case 5: reason = "redo";   break;
      default: break;
    }
    rb_iv_set(exc, "@exit_value", p->value);
    rb_iv_set(exc, "@reason", ID2SYM(rb_intern(reason)));
    return exc;
}

uintptr_t
rpyyarv_local_jump_error(const char *mesg, uintptr_t value, int reason,
                         int *state)
{
    struct localjump_args a;
    a.mesg = mesg;
    a.value = (VALUE)value;
    a.reason = reason;
    *state = 0;
    VALUE r = rb_protect(local_jump_error_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

/* class.c's rb_keyword_error_new, the one vm_args.c raises: same message. */
uintptr_t
rpyyarv_keyword_error(const char *kind, uintptr_t keys, int *state)
{
    struct kwerr_args a;
    a.kind = kind;
    a.keys = (VALUE)keys;
    *state = 0;
    VALUE r = rb_protect(keyword_error_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

uintptr_t
rpyyarv_arity_error(int given, int min, int max, int *state)
{
    struct arity_args a;
    a.given = given;
    a.min = min;
    a.max = max;
    *state = 0;
    VALUE r = rb_protect(arity_error_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

/* ruby_vm_redefined_flag is hidden; vm.c:2341 asks it per entry. */
uintptr_t
rpyyarv_bop_mask(int *count)
{
    uintptr_t mask = 0;
    int i = 0;

#define BOP(klass, name)                                              \
    do {                                                              \
        if (!rb_method_basic_definition_p((klass), rb_intern(name)))  \
            mask |= ((uintptr_t)1 << i);                              \
        i++;                                                          \
    } while (0)

    BOP(rb_cInteger, "+");
    BOP(rb_cInteger, "-");
    BOP(rb_cInteger, "*");
    BOP(rb_cInteger, "/");
    BOP(rb_cInteger, "%");
    BOP(rb_cInteger, "==");
    BOP(rb_cInteger, "<");
    BOP(rb_cInteger, "<=");
    BOP(rb_cInteger, ">");
    BOP(rb_cInteger, ">=");
    BOP(rb_cInteger, "&");
    BOP(rb_cInteger, "|");
    BOP(rb_cInteger, "^");
    BOP(rb_cInteger, ">>");
    BOP(rb_cArray, "[]");
    BOP(rb_cArray, "[]=");
    BOP(rb_cArray, "length");
    BOP(rb_cArray, "size");
    BOP(rb_cArray, "empty?");
    BOP(rb_cSymbol, "==");
    BOP(rb_cRange, "begin");
    BOP(rb_cRange, "end");
    BOP(rb_cRange, "exclude_end?");
    BOP(rb_cFloat, "+");
    BOP(rb_cFloat, "-");
    BOP(rb_cFloat, "*");
    BOP(rb_cFloat, "/");
    BOP(rb_cFloat, "<");
    BOP(rb_cFloat, "<=");
    BOP(rb_cFloat, ">");
    BOP(rb_cFloat, ">=");
    BOP(rb_cFloat, "==");
    /* Math.sqrt is a singleton method, so the pair is its metaclass. */
    BOP(CLASS_OF(rb_mMath), "sqrt");
    BOP(CLASS_OF(rb_cArray), "new");
    BOP(rb_cArray, "initialize");
    BOP(rb_cNilClass, "nil?");
    BOP(rb_cString, "freeze");
    BOP(rb_cString, "==");
    BOP(rb_mKernel, "send");
    BOP(rb_cBasicObject, "__send__");
    BOP(rb_cArray, "<<");
    BOP(rb_cFloat, "**");
    BOP(rb_cInteger, "**");
    BOP(CLASS_OF(rb_mMath), "cos");
    BOP(rb_cInteger, "to_f");
    BOP(rb_cFloat, "to_f");
    BOP(rb_cSymbol, "name");
    BOP(rb_cBasicObject, "initialize");
    BOP(rb_cString, "<<");
    BOP(rb_mKernel, "nil?");
    BOP(rb_cBasicObject, "instance_eval");
    BOP(rb_cBasicObject, "instance_exec");
    BOP(rb_cHash, "[]");
    BOP(rb_cString, "to_s");
    BOP(rb_mKernel, "===");
    BOP(rb_mKernel, "kind_of?");
    BOP(rb_mKernel, "is_a?");
    BOP(rb_cHash, "[]=");
    BOP(rb_cHash, "key?");
    BOP(rb_cHash, "has_key?");
    BOP(rb_cSet, "include?");
    BOP(rb_cString, "===");
    BOP(rb_cString, "start_with?");
    BOP(rb_mKernel, "public_send");
#undef BOP

    /* The count is an out-parameter, so every bit stays free for the mask. */
    *count = i;
    return mask;
}

/* Qundef unless a direct Range; fields from internal/range.h, no layout. */
uintptr_t
rpyyarv_range_part(uintptr_t range, int which)
{
    VALUE r = (VALUE)range;
    if (SPECIAL_CONST_P(r) || !RB_TYPE_P(r, T_STRUCT)) return (uintptr_t)Qundef;
    if (rb_obj_class(r) != rb_cRange) return (uintptr_t)Qundef;
    switch (which) {
      case RPYYARV_RANGE_BEG:  return (uintptr_t)RANGE_BEG(r);
      case RPYYARV_RANGE_END:  return (uintptr_t)RANGE_END(r);
      case RPYYARV_RANGE_EXCL: return (uintptr_t)RANGE_EXCL(r);
      default: return (uintptr_t)Qundef;
    }
}

struct struct_member_args {
    VALUE klass;
    ID id;
};

static VALUE
struct_member_index_body(VALUE argp)
{
    struct struct_member_args *a = (struct struct_member_args *)argp;
    VALUE members = rb_struct_s_members(a->klass);
    long i;
    for (i = 0; i < RARRAY_LEN(members); i++) {
        if (SYM2ID(RARRAY_AREF(members, i)) == a->id) return LONG2FIX(i);
    }
    return INT2FIX(-1);
}

int
rpyyarv_struct_member_index(uintptr_t klass, uintptr_t id)
{
    struct struct_member_args a;
    int state = 0;
    VALUE out;
    a.klass = (VALUE)klass;
    a.id = (ID)id;
    out = protect_keeping_errinfo(struct_member_index_body, (VALUE)&a, &state);
    if (state) {
        return -1;
    }
    return FIX2INT(out);
}

uintptr_t
rpyyarv_struct_get(uintptr_t obj, int index)
{
    VALUE st = (VALUE)obj;
    if (SPECIAL_CONST_P(st) || !RB_TYPE_P(st, T_STRUCT) ||
        index < 0 || index >= RSTRUCT_LEN(st)) return (uintptr_t)Qundef;
    return (uintptr_t)RSTRUCT_GET(st, index);
}

void
rpyyarv_struct_set(uintptr_t obj, int index, uintptr_t val)
{
    RSTRUCT_SET((VALUE)obj, index, (VALUE)val);
}

static VALUE
struct_arity_body(VALUE k)
{
    VALUE members = rb_struct_s_members(k);
    VALUE m;
    /* keyword_init: new takes a Hash, so the positional path is not it. */
    if (RTEST(rb_funcall(k, rb_intern("keyword_init?"), 0))) return Qnil;
    if (!RB_TYPE_P(members, T_ARRAY)) return Qnil;
    /* struct.c installs a C `new`; a `def self.new` has a source location. */
    m = rb_funcall(k, rb_intern("method"), 1, ID2SYM(rb_intern("new")));
    if (!NIL_P(rb_funcall(m, rb_intern("source_location"), 0))) return Qnil;
    return LONG2NUM(RARRAY_LEN(members));
}

/* Members of a positional Struct class, -1 for anything else. Asked once. */
long
rpyyarv_struct_arity(uintptr_t klass)
{
    VALUE k = (VALUE)klass;
    int state = 0;
    VALUE n;
    if (SPECIAL_CONST_P(k) || !RB_TYPE_P(k, T_CLASS)
        || RCLASS_SINGLETON_P(k) || !RCLASS_INITIALIZED_P(k)
        || rb_get_alloc_func(k) == 0)
        return -1;
    n = protect_keeping_errinfo(struct_arity_body, k, &state);
    if (state) {
        return -1;
    }
    if (!RB_INTEGER_TYPE_P(n)) return -1;
    return NUM2LONG(n);
}

/* Unprotected: only for a class rpyyarv_struct_arity has already blessed. */
uintptr_t
rpyyarv_struct_alloc(uintptr_t klass)
{
    VALUE k = (VALUE)klass;
    if (SPECIAL_CONST_P(k) || !RB_TYPE_P(k, T_CLASS)
        || RCLASS_SINGLETON_P(k) || !RCLASS_INITIALIZED_P(k))
        return (uintptr_t)Qundef;
    return (uintptr_t)rb_obj_alloc(k);
}

uintptr_t
rpyyarv_class_ivar_get(uintptr_t obj, uintptr_t id)
{
    VALUE recv = (VALUE)obj;
    if (SPECIAL_CONST_P(recv) ||
        !(RB_TYPE_P(recv, T_CLASS) || RB_TYPE_P(recv, T_MODULE)))
        return (uintptr_t)Qundef;
    return (uintptr_t)rb_attr_get(recv, (ID)id);
}

int
rpyyarv_ivar_defined(uintptr_t obj, uintptr_t id)
{
    return RTEST(rb_ivar_defined((VALUE)obj, (ID)id)) ? 1 : 0;
}

int
rpyyarv_const_defined(uintptr_t klass, uintptr_t id, int inherit)
{
    /* 2 is vm_get_ev_const's cbase form: a hit on Object does not count. */
    if (inherit == 2) return rb_const_defined_from((VALUE)klass, (ID)id) ? 1 : 0;
    return (inherit ? rb_const_defined((VALUE)klass, (ID)id)
                    : rb_const_defined_at((VALUE)klass, (ID)id)) ? 1 : 0;
}

int
rpyyarv_method_defined(uintptr_t obj, uintptr_t id, int include_private)
{
    return rb_obj_respond_to((VALUE)obj, (ID)id, include_private) ? 1 : 0;
}

uintptr_t
rpyyarv_str_getbyte(uintptr_t str, uintptr_t index)
{
    VALUE s = (VALUE)str;
    VALUE i = (VALUE)index;
    long offset;
    long len;
    if (!RB_TYPE_P(s, T_STRING) || !RB_FIXNUM_P(i)) return (uintptr_t)Qundef;
    offset = FIX2LONG(i);
    len = RSTRING_LEN(s);
    if (offset < 0) offset += len;
    if (offset < 0 || offset >= len) return (uintptr_t)Qnil;
    return (uintptr_t)INT2FIX((unsigned char)RSTRING_PTR(s)[offset]);
}

static VALUE
class_le_body(VALUE argp)
{
    struct owner_args *p = (struct owner_args *)argp;
    /* Module#<=: true when klass is target or below, nil when unrelated. */
    return rb_funcall(p->klass, rb_intern("<="), 1, (VALUE)p->id);
}

int
rpyyarv_class_le(uintptr_t klass, uintptr_t target)
{
    struct owner_args a;
    int state = 0;
    VALUE r;
    a.klass = (VALUE)klass;
    a.id = (ID)target;
    r = protect_keeping_errinfo(class_le_body, (VALUE)&a, &state);
    if (state) {
        return -1;
    }
    if (NIL_P(r)) return 0;
    return RTEST(r) ? 1 : 0;
}

uintptr_t
rpyyarv_str_append(uintptr_t str, uintptr_t other)
{
    VALUE s = (VALUE)str;
    VALUE o = (VALUE)other;
    if (!RB_TYPE_P(s, T_STRING) || RB_OBJ_FROZEN_RAW(s)) return (uintptr_t)Qundef;
    if (RB_FIXNUM_P(o)) {
        /* rb_str_concat's codepoint arm: binary receiver, one-byte value. */
        long n = FIX2LONG(o);
        char c;
        if (n < 0 || n > 0xff) return (uintptr_t)Qundef;
        if (ENCODING_GET(s) != rb_ascii8bit_encindex()) return (uintptr_t)Qundef;
        c = (char)n;
        return (uintptr_t)rb_str_cat(s, &c, 1);
    }
    if (!RB_TYPE_P(o, T_STRING)) return (uintptr_t)Qundef;
    /* Same encoding: rb_str_buf_append would negotiate one and can raise. */
    if (ENCODING_GET(s) != ENCODING_GET(o)) return (uintptr_t)Qundef;
    return (uintptr_t)rb_str_buf_append(s, o);
}

uintptr_t
rpyyarv_str_setbyte(uintptr_t str, uintptr_t index, uintptr_t value)
{
    VALUE s = (VALUE)str;
    VALUE i = (VALUE)index;
    VALUE v = (VALUE)value;
    long offset;
    long len;
    if (!RB_TYPE_P(s, T_STRING) || !RB_FIXNUM_P(i) || !RB_FIXNUM_P(v) ||
        RB_OBJ_FROZEN_RAW(s)) return (uintptr_t)Qundef;
    offset = FIX2LONG(i);
    len = RSTRING_LEN(s);
    if (offset < 0) offset += len;
    if (offset < 0 || offset >= len) return (uintptr_t)Qundef;
    rb_str_modify(s);
    RSTRING_PTR(s)[offset] = (char)(FIX2LONG(v) & 0xff);
    ENC_CODERANGE_CLEAR(s);
    return (uintptr_t)v;
}

uintptr_t
rpyyarv_str_concat(int n, const uintptr_t *parts)
{
    VALUE buf[RPYYARV_MAX_ARGC];
    VALUE out;
    int i;
    if (n < 0 || n > RPYYARV_MAX_ARGC) return (uintptr_t)Qundef;
    for (i = 0; i < n; i++) buf[i] = (VALUE)parts[i];
    out = rb_str_new(0, 0);
    for (i = 0; i < n; i++) rb_str_append(out, buf[i]);
    return (uintptr_t)out;
}

/* Only .rb: an extension RPyYARV cannot compile itself stays CRuby's. */
static const char *const rpyyarv_rb_ext[] = {".rb", NULL};

struct require_args {
    VALUE fname;
    VALUE path;
    int kind;
};

/* load.c:1067 search_required, restricted to the cases that answer 'r'. */
static VALUE
require_resolve_body(VALUE argp)
{
    struct require_args *a = (struct require_args *)argp;
    VALUE fname = rb_get_path(a->fname);
    const char *ftptr = RSTRING_PTR(fname);
    const char *ext = strrchr(ftptr, '.');
    const char *loading;
    VALUE tmp;

    a->kind = RPYYARV_REQ_FOREIGN;
    if (ext && !strchr(ext, '/')) {
        if (strcmp(ext, ".rb") != 0) return Qnil;
        if (rb_feature_provided(ftptr, &loading)) {
            a->kind = RPYYARV_REQ_LOADED;
            return Qnil;
        }
        tmp = rb_find_file(fname);
        if (!tmp) return Qnil;
    }
    else {
        if (rb_feature_provided(ftptr, &loading)) {
            a->kind = RPYYARV_REQ_LOADED;
            return Qnil;
        }
        tmp = fname;
        if (!rb_find_file_ext(&tmp, rpyyarv_rb_ext)) return Qnil;
    }
    if (rb_feature_provided(RSTRING_PTR(tmp), &loading)) {
        a->kind = RPYYARV_REQ_LOADED;
        return Qnil;
    }
    a->path = tmp;
    a->kind = RPYYARV_REQ_RB;
    return Qnil;
}

int
rpyyarv_require_resolve(uintptr_t fname, uintptr_t *path_out, int *state)
{
    struct require_args a;
    a.fname = (VALUE)fname;
    a.path = Qnil;
    a.kind = RPYYARV_REQ_FOREIGN;
    *state = 0;
    rb_protect(require_resolve_body, (VALUE)&a, state);
    if (*state) return RPYYARV_REQ_FOREIGN;
    *path_out = (uintptr_t)a.path;
    return a.kind;
}

static VALUE
provide_body(VALUE argp)
{
    /* Not rb_provide: rb_fstring_cstr keeps bytes the GC frees under it. */
    rb_ary_push(rb_gv_get("$LOADED_FEATURES"),
                rb_str_new_frozen(rb_get_path((VALUE)argp)));
    return Qnil;
}

void
rpyyarv_provide(uintptr_t path, int *state)
{
    *state = 0;
    rb_protect(provide_body, (VALUE)path, state);
}

static VALUE
absolute_path_body(VALUE argp)
{
    struct obj_args *p = (struct obj_args *)argp;
    return rb_file_absolute_path(p->a, p->b);
}

uintptr_t
rpyyarv_absolute_path(uintptr_t fname, uintptr_t base, int *state)
{
    struct obj_args a;
    a.a = (VALUE)fname;
    a.b = (VALUE)base;
    *state = 0;
    VALUE r = rb_protect(absolute_path_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

/* String#length: rb_str_strlen counts characters without allocating. */
uintptr_t
rpyyarv_str_length(uintptr_t v)
{
    if (!RB_TYPE_P((VALUE)v, T_STRING)) return (uintptr_t)Qundef;
    return (uintptr_t)LONG2FIX(rb_str_strlen((VALUE)v));
}

/* String#tr with two single-byte sets on a 7-bit string: mail's dasherize. */
uintptr_t
rpyyarv_str_tr1(uintptr_t str, uintptr_t from, uintptr_t to)
{
    VALUE s = (VALUE)str, f = (VALUE)from, t = (VALUE)to;
    VALUE out;
    char *p, cf, ct;
    long i, len;
    if (!RB_TYPE_P(s, T_STRING) || !RB_TYPE_P(f, T_STRING) ||
        !RB_TYPE_P(t, T_STRING))
        return (uintptr_t)Qundef;
    if (RSTRING_LEN(f) != 1 || RSTRING_LEN(t) != 1)
        return (uintptr_t)Qundef;
    cf = RSTRING_PTR(f)[0];
    ct = RSTRING_PTR(t)[0];
    /* ^ or - or \ would make the one byte a pattern, not a byte. */
    if (cf == '^' || cf == '-' || cf == '\\' ||
        ct == '^' || ct == '-' || ct == '\\')
        return (uintptr_t)Qundef;
    if (rb_enc_str_coderange(s) != ENC_CODERANGE_7BIT ||
        (unsigned char)cf > 127 || (unsigned char)ct > 127)
        return (uintptr_t)Qundef;
    out = rb_str_dup(s);
    rb_str_modify(out);
    p = RSTRING_PTR(out);
    len = RSTRING_LEN(out);
    for (i = 0; i < len; i++) {
        if (p[i] == cf) p[i] = ct;
    }
    return (uintptr_t)out;
}

/* String#index of a String needle in a 7-bit haystack, no offset. */
uintptr_t
rpyyarv_str_index_of(uintptr_t str, uintptr_t needle)
{
    VALUE s = (VALUE)str, n = (VALUE)needle;
    const char *ps, *pn, *found;
    long ls, ln;
    if (!RB_TYPE_P(s, T_STRING) || !RB_TYPE_P(n, T_STRING))
        return (uintptr_t)Qundef;
    if (rb_enc_str_coderange(s) != ENC_CODERANGE_7BIT ||
        rb_enc_str_coderange(n) != ENC_CODERANGE_7BIT)
        return (uintptr_t)Qundef;
    ps = RSTRING_PTR(s); ls = RSTRING_LEN(s);
    pn = RSTRING_PTR(n); ln = RSTRING_LEN(n);
    if (ln == 0) return (uintptr_t)INT2FIX(0);
    if (ln > ls) return (uintptr_t)Qnil;
    found = memmem(ps, ls, pn, ln);
    if (!found) return (uintptr_t)Qnil;
    return (uintptr_t)LONG2FIX((long)(found - ps));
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

struct matchp_args {
    VALUE str;
    VALUE re;
};

static VALUE
str_match_p_body(VALUE argp)
{
    struct matchp_args *a = (struct matchp_args *)argp;
    return rb_reg_onig_match(a->re, a->str, matchp_search, NULL, NULL)
           == ONIG_MISMATCH ? Qfalse : Qtrue;
}

/* String#match?, no offset: no backref; only the search runs protected. */
uintptr_t
rpyyarv_str_match_p(uintptr_t str, uintptr_t re, int *state)
{
    struct matchp_args a;
    VALUE r;
    *state = 0;
    if (!RB_TYPE_P((VALUE)str, T_STRING) || !RB_TYPE_P((VALUE)re, T_REGEXP))
        return (uintptr_t)Qundef;
    a.str = (VALUE)str;
    a.re = (VALUE)re;
    r = rb_protect(str_match_p_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

struct eq_tilde_args {
    VALUE str;
    VALUE re;
};

static VALUE
eq_tilde_body(VALUE argp)
{
    struct eq_tilde_args *a = (struct eq_tilde_args *)argp;
    return rb_reg_match(a->re, a->str);
}

/* =~ either way: rb_reg_match is the whole method and sets $~ itself. */
uintptr_t
rpyyarv_str_eq_tilde(uintptr_t a, uintptr_t b, int *state)
{
    struct eq_tilde_args args;
    VALUE va = (VALUE)a, vb = (VALUE)b;
    *state = 0;
    if (RB_TYPE_P(va, T_STRING) && CLASS_OF(vb) == rb_cRegexp) {
        args.str = va; args.re = vb;
    } else if (RB_TYPE_P(vb, T_STRING) && CLASS_OF(va) == rb_cRegexp) {
        args.str = vb; args.re = va;
    } else {
        return (uintptr_t)Qundef;
    }
    {
        VALUE ret = rb_protect(eq_tilde_body, (VALUE)&args, state);
        if (*state) return (uintptr_t)Qnil;
        return (uintptr_t)ret;
    }
}

/* Regexp#=== String: the rb_reg_match core as =~, true/false instead. */
uintptr_t
rpyyarv_reg_eqq(uintptr_t re, uintptr_t str, int *state)
{
    struct eq_tilde_args args;
    VALUE r;
    *state = 0;
    if (CLASS_OF((VALUE)re) != rb_cRegexp || !RB_TYPE_P((VALUE)str, T_STRING))
        return (uintptr_t)Qundef;
    args.str = (VALUE)str; args.re = (VALUE)re;
    r = rb_protect(eq_tilde_body, (VALUE)&args, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)(NIL_P(r) ? Qfalse : Qtrue);
}

/* rb_backref_get plus rb_match_busy (re.c match_getter): no later mutation. */
uintptr_t
rpyyarv_last_match0(void)
{
    VALUE md = rb_backref_get();
    if (NIL_P(md)) return (uintptr_t)Qnil;
    rb_match_busy(md);
    return (uintptr_t)md;
}

/* rb_reg_nth_match answers nil for an out-of-range n, so nothing raises. */
uintptr_t
rpyyarv_last_match1(uintptr_t n)
{
    VALUE md;
    if (!FIXNUM_P((VALUE)n)) return (uintptr_t)Qundef;
    md = rb_backref_get();
    if (NIL_P(md)) return (uintptr_t)Qnil;
    return (uintptr_t)rb_reg_nth_match(FIX2INT((VALUE)n), md);
}

static VALUE
str_match_body(VALUE argp)
{
    struct eq_tilde_args *a = (struct eq_tilde_args *)argp;
    VALUE md;
    rb_reg_match(a->re, a->str);
    md = rb_backref_get();
    if (!NIL_P(md)) rb_match_busy(md);
    return md;
}

/* String#match, no offset or block: rb_reg_match sets $~ as Regexp#match. */
uintptr_t
rpyyarv_str_match(uintptr_t str, uintptr_t re, int *state)
{
    struct eq_tilde_args args;
    VALUE r;
    *state = 0;
    if (!RB_TYPE_P((VALUE)str, T_STRING) || CLASS_OF((VALUE)re) != rb_cRegexp)
        return (uintptr_t)Qundef;
    args.str = (VALUE)str; args.re = (VALUE)re;
    r = rb_protect(str_match_body, (VALUE)&args, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

uintptr_t
rpyyarv_str_empty_p(uintptr_t v)
{
    if (!RB_TYPE_P((VALUE)v, T_STRING)) return (uintptr_t)Qundef;
    return (uintptr_t)(RSTRING_LEN((VALUE)v) == 0 ? Qtrue : Qfalse);
}

uintptr_t
rpyyarv_hash_empty_p(uintptr_t v)
{
    if (!RB_TYPE_P((VALUE)v, T_HASH)) return (uintptr_t)Qundef;
    return (uintptr_t)(rb_hash_size_num((VALUE)v) == 0 ? Qtrue : Qfalse);
}

/* String#-@: the deduplicated frozen copy, or the receiver if interned. */
uintptr_t
rpyyarv_str_uminus(uintptr_t v)
{
    if (!RB_TYPE_P((VALUE)v, T_STRING)) return (uintptr_t)Qundef;
    return (uintptr_t)rb_str_to_interned_str((VALUE)v);
}

uintptr_t
rpyyarv_ary_pop_fast(uintptr_t v)
{
    VALUE a = (VALUE)v;
    if (!RB_TYPE_P(a, T_ARRAY) || OBJ_FROZEN(a)) return (uintptr_t)Qundef;
    return (uintptr_t)rb_ary_pop(a);
}

uintptr_t
rpyyarv_ary_shift_fast(uintptr_t v)
{
    VALUE a = (VALUE)v;
    if (!RB_TYPE_P(a, T_ARRAY) || OBJ_FROZEN(a)) return (uintptr_t)Qundef;
    return (uintptr_t)rb_ary_shift(a);
}

uintptr_t
rpyyarv_ary_unshift1(uintptr_t v, uintptr_t elt)
{
    VALUE a = (VALUE)v;
    if (!RB_TYPE_P(a, T_ARRAY) || OBJ_FROZEN(a)) return (uintptr_t)Qundef;
    return (uintptr_t)rb_ary_unshift(a, (VALUE)elt);
}

/* Array/Hash#freeze: OBJ_FREEZE_RAW cannot re-enter Ruby for either. */
uintptr_t
rpyyarv_obj_freeze(uintptr_t v)
{
    VALUE o = (VALUE)v;
    if (SPECIAL_CONST_P(o)) return (uintptr_t)o;
    return (uintptr_t)rb_obj_freeze(o);
}

uintptr_t
rpyyarv_ary_hash_freeze(uintptr_t v)
{
    VALUE o = (VALUE)v;
    if (!RB_TYPE_P(o, T_ARRAY) && !RB_TYPE_P(o, T_HASH)) return (uintptr_t)Qundef;
    return (uintptr_t)rb_obj_freeze(o);
}

static int
hash_keys_fast_i(VALUE key, VALUE val, VALUE out)
{
    (void)val;
    rb_ary_push(out, key);
    return ST_CONTINUE;
}

static VALUE
hash_keys_fast_body(VALUE h)
{
    VALUE out = rb_ary_new_capa((long)rb_hash_size_num(h));
    rb_hash_foreach(h, hash_keys_fast_i, out);
    return out;
}

/* Hash#keys in entry order by rb_hash_foreach, not rpyyarv_hash_keys. */
uintptr_t
rpyyarv_hash_keys_fast(uintptr_t hash, int *state)
{
    *state = 0;
    VALUE r = rb_protect(hash_keys_fast_body, (VALUE)hash, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

/* Array#flatten! one level, literal Arrays only; Q_UNDEF otherwise. */
uintptr_t
rpyyarv_ary_flatten_bang1(uintptr_t v)
{
    VALUE a = (VALUE)v;
    VALUE out;
    long i, n, j, m;
    int any_array = 0, any_nested = 0;
    if (!RB_TYPE_P(a, T_ARRAY) || OBJ_FROZEN(a)) return (uintptr_t)Qundef;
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
    if (any_nested) return (uintptr_t)Qundef;
    if (!any_array) return (uintptr_t)Qnil;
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
    return (uintptr_t)a;
}

uintptr_t
rpyyarv_ary_push1(uintptr_t v, uintptr_t elt)
{
    VALUE a = (VALUE)v;
    if (!RB_TYPE_P(a, T_ARRAY) || OBJ_FROZEN(a)) return (uintptr_t)Qundef;
    return (uintptr_t)rb_ary_push(a, (VALUE)elt);
}

/* Mirrors ext/strscan/strscan.c's struct strscanner; ss_of checks the name. */
struct rpyyarv_ss {
    unsigned long flags;      /* bit 0: matched */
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
    /* 4.1 embeds strscan's struct: RTYPEDDATA_DATA is external only. */
    p = RTYPEDDATA_GET_DATA(v);
    if (!p || !RB_TYPE_P(p->str, T_STRING)) return NULL;
    return p;
}

uintptr_t
rpyyarv_ss_pos(uintptr_t v)
{
    struct rpyyarv_ss *p = ss_of((VALUE)v);
    if (!p) return (uintptr_t)Qundef;
    return (uintptr_t)LONG2FIX(p->curr);
}

uintptr_t
rpyyarv_ss_set_pos(uintptr_t v, uintptr_t posv)
{
    struct rpyyarv_ss *p = ss_of((VALUE)v);
    long i;
    if (!p || !FIXNUM_P((VALUE)posv)) return (uintptr_t)Qundef;
    i = FIX2LONG((VALUE)posv);
    if (i < 0) i += RSTRING_LEN(p->str);
    /* Out of range raises upstream. */
    if (i < 0 || i > RSTRING_LEN(p->str)) return (uintptr_t)Qundef;
    p->curr = i;
    return (uintptr_t)LONG2FIX(i);
}

uintptr_t
rpyyarv_ss_eos_p(uintptr_t v)
{
    struct rpyyarv_ss *p = ss_of((VALUE)v);
    if (!p) return (uintptr_t)Qundef;
    return (uintptr_t)(p->curr >= RSTRING_LEN(p->str) ? Qtrue : Qfalse);
}

uintptr_t
rpyyarv_ss_matched_size(uintptr_t v)
{
    struct rpyyarv_ss *p = ss_of((VALUE)v);
    if (!p) return (uintptr_t)Qundef;
    if (!(p->flags & 1UL)) return (uintptr_t)Qnil;
    return (uintptr_t)LONG2FIX(p->regs.end[0] - p->regs.beg[0]);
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

struct ss_skip_args {
    struct rpyyarv_ss *p;
    VALUE re;
};

static VALUE
ss_skip_body(VALUE argp)
{
    struct ss_skip_args *a = (struct ss_skip_args *)argp;
    struct rpyyarv_ss *p = a->p;
    OnigPosition ret = rb_reg_onig_match(a->re, p->str, ss_match_head,
                                         p, &p->regs);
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

/* StringScanner#skip: strscan_do_scan(headonly, succptr, no getstr). */
uintptr_t
rpyyarv_ss_skip(uintptr_t v, uintptr_t re, int *state)
{
    struct ss_skip_args a;
    struct rpyyarv_ss *p;
    VALUE r;
    *state = 0;
    p = ss_of((VALUE)v);
    if (!p || !RB_TYPE_P((VALUE)re, T_REGEXP)) return (uintptr_t)Qundef;
    p->flags &= ~1UL;
    RB_OBJ_WRITE((VALUE)v, &p->regex, (VALUE)re);
    a.p = p;
    a.re = (VALUE)re;
    r = rb_protect(ss_skip_body, (VALUE)&a, state);
    if (*state) return (uintptr_t)Qnil;
    return (uintptr_t)r;
}

/* String#byteslice of two Integers; rb_str_subseq indexes bytes, shares. */
uintptr_t
rpyyarv_str_byteslice2(uintptr_t str, uintptr_t begv, uintptr_t lenv)
{
    VALUE s = (VALUE)str;
    long beg, len, n;
    if (!RB_TYPE_P(s, T_STRING) || !FIXNUM_P((VALUE)begv)
        || !FIXNUM_P((VALUE)lenv))
        return (uintptr_t)Qundef;
    beg = FIX2LONG((VALUE)begv);
    len = FIX2LONG((VALUE)lenv);
    n = RSTRING_LEN(s);
    if (len < 0) return (uintptr_t)Qnil;
    if (beg < 0) beg += n;
    if (beg < 0 || beg > n) return (uintptr_t)Qnil;
    if (len > n - beg) len = n - beg;
    return (uintptr_t)rb_str_subseq(s, beg, len);
}

/* Unprotected: Qundef unless mask and encoding raises are ruled out. */
uintptr_t
rpyyarv_str_force_encoding_fast(uintptr_t str, uintptr_t enc)
{
    VALUE s = (VALUE)str, e = (VALUE)enc;
    rb_encoding *encoding;
    int idx, oldidx;
    if (!RB_TYPE_P(s, T_STRING)
        || FL_ANY_RAW(s, FL_FREEZE | FL_USER7 | STR_CHILLED)
        || !rb_obj_is_kind_of(e, rb_cEncoding))
        return (uintptr_t)Qundef;
    idx = rb_to_encoding_index(e);
    if (idx < 0) return (uintptr_t)Qundef;
    oldidx = ENCODING_GET(s);
    if (oldidx == idx) return (uintptr_t)s;
    encoding = rb_enc_from_index(idx);
    if (!encoding
        || rb_enc_mbminlen(encoding) != rb_enc_mbminlen(rb_enc_from_index(oldidx)))
        return (uintptr_t)Qundef;
    rb_enc_associate_index(s, idx);
    if (ENC_CODERANGE(s) == ENC_CODERANGE_7BIT && rb_enc_asciicompat(encoding))
        return (uintptr_t)s;
    ENC_CODERANGE_CLEAR(s);
    return (uintptr_t)s;
}

/* unpack1("E") only: Qundef unless 8 bytes fit; host assumed little-endian. */
uintptr_t
rpyyarv_unpack1_double(uintptr_t str, uintptr_t fmt, uintptr_t offv)
{
    VALUE s = (VALUE)str, f = (VALUE)fmt;
    double v;
    long off;
#ifdef WORDS_BIGENDIAN
    return (uintptr_t)Qundef;
#endif
    if (!RB_TYPE_P(s, T_STRING) || !RB_TYPE_P(f, T_STRING)
        || !FIXNUM_P((VALUE)offv)
        || RSTRING_LEN(f) != 1 || RSTRING_PTR(f)[0] != 'E')
        return (uintptr_t)Qundef;
    off = FIX2LONG((VALUE)offv);
    if (off < 0 || off > RSTRING_LEN(s) - 8)
        return (uintptr_t)Qundef;
    memcpy(&v, RSTRING_PTR(s) + off, 8);
    return (uintptr_t)rb_float_new(v);
}

/* rb_enc_str_coderange scans and caches in the flags: no alloc, no raise. */
uintptr_t
rpyyarv_str_ascii_only_p(uintptr_t str)
{
    VALUE s = (VALUE)str;
    if (!RB_TYPE_P(s, T_STRING)) return (uintptr_t)Qundef;
    return (uintptr_t)RBOOL(rb_enc_str_coderange(s) == ENC_CODERANGE_7BIT);
}

/* Unprotected: Qundef unless pack_pack's raises are out; host assumed LE. */
uintptr_t
rpyyarv_pack_double_into(uintptr_t ary, uintptr_t fmt, uintptr_t buf)
{
    VALUE a = (VALUE)ary, f = (VALUE)fmt, b = (VALUE)buf, from;
    double d;
#ifdef WORDS_BIGENDIAN
    return (uintptr_t)Qundef;
#endif
    if (!RB_TYPE_P(a, T_ARRAY) || RARRAY_LEN(a) < 1
        || !RB_TYPE_P(f, T_STRING) || RSTRING_LEN(f) != 1
        || RSTRING_PTR(f)[0] != 'E'
        || !RB_TYPE_P(b, T_STRING)
        || FL_ANY_RAW(b, FL_FREEZE | FL_USER7 | STR_CHILLED))
        return (uintptr_t)Qundef;
    from = RARRAY_AREF(a, 0);
    if (!RB_FLOAT_TYPE_P(from)) return (uintptr_t)Qundef;
    d = RFLOAT_VALUE(from);
    rb_str_modify(b);
    rb_str_buf_cat(b, (char *)&d, sizeof(double));
    return (uintptr_t)b;
}

struct sprintf_args {
    int argc;
    VALUE *argv;
    VALUE fmt;
};

static VALUE
sprintf_body(VALUE argp)
{
    struct sprintf_args *a = (struct sprintf_args *)argp;
    return rb_str_format(a->argc, a->argv, a->fmt);
}

/* rb_str_format itself; coercion may re-enter Ruby, so it runs protected. */
uintptr_t
rpyyarv_sprintf(int argc, const uintptr_t *argv, uintptr_t fmt, int *state)
{
    VALUE buf[RPYYARV_MAX_ARGC];
    struct sprintf_args a;
    int i;
    *state = 0;
    if (!RB_TYPE_P((VALUE)fmt, T_STRING) || argc < 0 || argc > RPYYARV_MAX_ARGC)
        return (uintptr_t)Qundef;
    for (i = 0; i < argc; i++) buf[i] = (VALUE)argv[i];
    a.argc = argc; a.argv = buf; a.fmt = (VALUE)fmt;
    {
        VALUE ret = rb_protect(sprintf_body, (VALUE)&a, state);
        if (*state) return (uintptr_t)Qnil;
        return (uintptr_t)ret;
    }
}

struct cgi_esc { unsigned char len; char str[6]; };

/* Mirrors ext/cgi/escape/escape.c's html_escape_table: five characters. */
static const struct cgi_esc cgi_html_escape_table[UCHAR_MAX + 1] = {
    ['\''] = {5, "&#39;"},
    ['&']  = {5, "&amp;"},
    ['"']  = {6, "&quot;"},
    ['<']  = {4, "&lt;"},
    ['>']  = {4, "&gt;"},
};

/* escape.c's optimized_escape_html loop, only when ascii-compatible. */
uintptr_t
rpyyarv_cgi_escape_html(uintptr_t str)
{
    VALUE s = (VALUE)str, escaped;
    rb_encoding *enc;
    const char *cstr, *end;
    char *buf, *dest;
    long len;
    if (!RB_TYPE_P(s, T_STRING)) return (uintptr_t)Qundef;
    enc = rb_enc_get(s);
    if (!rb_enc_asciicompat(enc)) return (uintptr_t)Qundef;
    len = RSTRING_LEN(s);
    if (len >= LONG_MAX / 6) return (uintptr_t)Qundef;
    buf = ALLOC_N(char, len * 6);
    cstr = RSTRING_PTR(s);
    end = cstr + len;
    dest = buf;
    while (cstr < end) {
        unsigned char c = (unsigned char)*cstr++;
        unsigned char l = cgi_html_escape_table[c].len;
        if (l) {
            memcpy(dest, cgi_html_escape_table[c].str, l);
            dest += l;
        }
        else {
            *dest++ = (char)c;
        }
    }
    if (len < dest - buf) {
        escaped = rb_str_new(buf, dest - buf);
        rb_enc_associate(escaped, enc);
    }
    else {
        escaped = rb_str_dup(s);
    }
    xfree(buf);
    return (uintptr_t)escaped;
}

/* Unprotected: encodings equal and rb_reg_timeout_p says no timeout armed. */
extern bool rb_reg_timeout_p(regex_t *reg, void *end_time);

uintptr_t
rpyyarv_str_match_p_fast(uintptr_t str, uintptr_t re)
{
    VALUE s = (VALUE)str, r = (VALUE)re;
    regex_t *reg;
    rb_hrtime_t end_time = 0;
    if (!RB_TYPE_P(s, T_STRING) || !RB_TYPE_P(r, T_REGEXP))
        return (uintptr_t)Qundef;
    if (rb_enc_str_coderange(s) == ENC_CODERANGE_BROKEN)
        return (uintptr_t)Qundef;
    reg = RREGEXP_PTR(r);
    if (reg->enc != rb_enc_get(s))
        return (uintptr_t)Qundef;
    rb_reg_timeout_p(reg, &end_time);
    if (end_time != RB_HRTIME_MAX)
        return (uintptr_t)Qundef;
    return matchp_search(reg, s, NULL, NULL) == ONIG_MISMATCH
           ? (uintptr_t)Qfalse : (uintptr_t)Qtrue;
}
