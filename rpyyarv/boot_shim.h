/*
 * Thin C layer over CRuby APIs that cannot be called through an FFI:
 * macros (RUBY_INIT_STACK, RARRAY_LEN, RB_TYPE_P), the variadic rb_funcall,
 * and anything that may longjmp past the caller's frame.
 *
 * Shared by boot.py (rffi) and test/test_boot_ctypes.py (ctypes).
 */
#ifndef RPYYARV_BOOT_SHIM_H
#define RPYYARV_BOOT_SHIM_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/*
 * Boot CRuby and return the compiled ISeq of the main script, unexecuted.
 * Runs ruby_sysinit -> ruby_init_stack -> ruby_init -> ruby_options, but
 * never ruby_run_node, so CRuby does not execute the script.
 *
 * ruby_init_stack needs an address on the machine stack; passing a heap
 * address breaks the conservative GC scan range. Hence this wrapper.
 *
 * Returns NULL when ruby_options yields no ISeq (--version, syntax error);
 * *status_out then holds the exit status.
 */
void *rpyyarv_boot(int argc, char **argv, int *status_out);

int rpyyarv_cleanup(int status);

/* Zero-arg method call guarded by rb_protect. *state is non-zero on raise. */
uintptr_t rpyyarv_call0(uintptr_t recv, const char *mid, int *state);
int rpyyarv_require(const char *path);

/* rb_iseq_t is incomplete here, so the ISeq crosses the FFI as void *. */
uintptr_t rpyyarv_iseqw_new(void *iseq);

const char *rpyyarv_cstr(uintptr_t str);
const char *rpyyarv_inspect_cstr(uintptr_t obj);

long      rpyyarv_ary_len(uintptr_t ary);
uintptr_t rpyyarv_ary_entry(uintptr_t ary, long idx);

int rpyyarv_is_array(uintptr_t v);
int rpyyarv_is_symbol(uintptr_t v);
int rpyyarv_is_fixnum(uintptr_t v);
int rpyyarv_is_float(uintptr_t v);
int rpyyarv_is_string(uintptr_t v);
int rpyyarv_is_hash(uintptr_t v);
int rpyyarv_is_nil(uintptr_t v);
int rpyyarv_is_true(uintptr_t v);
int rpyyarv_is_false(uintptr_t v);

long rpyyarv_num2long(uintptr_t v);
double rpyyarv_num2dbl(uintptr_t v);

/* hash[:key], for the to_a side tables (misc, params, call data). */
uintptr_t rpyyarv_hash_aref(uintptr_t hash, const char *key);

/* Symbol#to_s without a rb_funcall round trip. */
const char *rpyyarv_sym_cstr(uintptr_t sym);

/* "%.<prec>f" % x as CRuby's String#% writes it, through its own dtoa,
   which rounds near-ties to even unlike C's printf. snprintf's return. */
int rpyyarv_format_fixed(char *buf, size_t size, int prec, double x);

/* Integer(str) for a NUL-terminated ptr: 1 and *out for a Fixnum,
   0 for an invalid String, 2 for a Bignum. */
int rpyyarv_str_to_fixnum(const char *ptr, long len, long *out);

/* RubyVM::InstructionSequence.compile_file(path), guarded by rb_protect.
   *state is non-zero on raise. */
uintptr_t rpyyarv_compile_file(const char *path, int *state);

/* Sets up --delegate and returns CRuby's main object, or 0 when this CRuby
   encodes false, nil, true or undef differently from the given words. */
uintptr_t rpyyarv_delegation_init(uintptr_t qfalse, uintptr_t qnil,
                                  uintptr_t qtrue, uintptr_t qundef);

uintptr_t rpyyarv_intern(const char *name);

/* recv.mid(a0, ..., a{argc-1}) on CRuby, argc <= 3, guarded by rb_protect.
   Returns Qundef on raise; rpyyarv_delegation_error() then describes it. */
uintptr_t rpyyarv_call(uintptr_t recv, uintptr_t mid, int argc,
                       uintptr_t a0, uintptr_t a1, uintptr_t a2);
const char *rpyyarv_delegation_error(void);
/* The exception the last call raised, nil for a non-local jump, and the
   @token of an RPyYARV::Error, else -1 */
uintptr_t rpyyarv_delegation_exception(void);
long rpyyarv_error_token(void);

/* The constant id directly under cbase, Object when cbase is nil, guarded
   by rb_protect like rpyyarv_call. */
uintptr_t rpyyarv_const_get(uintptr_t cbase, uintptr_t id);

/* rpyyarv_call passing block: nil, a CRuby Proc, or an RPyYARV::Proxy of an
   RPyYARV Proc, whose block calls back */
uintptr_t rpyyarv_call_with_block(uintptr_t recv, uintptr_t mid, int argc,
                                  uintptr_t a0, uintptr_t a1, uintptr_t a2,
                                  uintptr_t block);

/* argv is copied first: a C method reads the argv it is given, and a
   callback it makes may reuse the slots rpyyarv_argv() points at. */
uintptr_t *rpyyarv_argv(void);
uintptr_t rpyyarv_callv(uintptr_t recv, uintptr_t mid, int argc,
                        uintptr_t *argv, uintptr_t block);

/* --delegate-direct, through hooks only the patched vm.c exports.
   rpyyarv_direct_compile returns the YJIT entry of recv.mid, compiling it
   now, 0 when YJIT gives none, 1 on raise, or 2 when recv.mid is not
   defined in Ruby or forwards its arguments with (...). rpyyarv_direct_run
   runs recv.mid through that entry and returns Qundef on raise or, with
   rpyyarv_direct_stale() set, when the entry is no longer the method's.
   Unlike rpyyarv_callv, the *v forms need not copy argv: the hooks push it
   onto CRuby's VM stack before anything runs. */
uintptr_t rpyyarv_direct_compile(uintptr_t recv, uintptr_t mid, int argc,
                                 uintptr_t a0, uintptr_t a1, uintptr_t a2);
uintptr_t rpyyarv_direct_run(uintptr_t entry, uintptr_t recv, uintptr_t mid,
                             int argc, uintptr_t a0, uintptr_t a1,
                             uintptr_t a2);
uintptr_t rpyyarv_direct_compilev(uintptr_t recv, uintptr_t mid, int argc,
                                  uintptr_t *argv);
uintptr_t rpyyarv_direct_runv(uintptr_t entry, uintptr_t recv,
                              uintptr_t mid, int argc, uintptr_t *argv);
int rpyyarv_direct_stale(void);

/* --delegate copies immutable values by value. A *_arg function makes the
   VALUE for argument slot 0..2, or 3 for the receiver, and keeps it alive
   until the slot is reused; the result of the last call is kept the same
   way, and rpyyarv_integer_cstr's buffer until its next call. */
#define RPYYARV_MAX_ARGC 128    /* VM_ARGC_STACK_MAX */
#define RPYYARV_ARGV_SLOT 5
#define RPYYARV_SLOTS (RPYYARV_ARGV_SLOT + RPYYARV_MAX_ARGC)
#define RPYYARV_BLOCK_SLOT 4
uintptr_t rpyyarv_float_arg(int slot, double x);
uintptr_t rpyyarv_integer_arg(int slot, const char *decimal);
uintptr_t rpyyarv_string_arg(int slot, const char *ptr, long len, int binary,
                             int frozen);
uintptr_t rpyyarv_id2sym(uintptr_t id);

enum {
    RPYYARV_KIND_OTHER,
    RPYYARV_KIND_FLOAT,
    RPYYARV_KIND_BIGNUM,
    RPYYARV_KIND_SYMBOL,
    RPYYARV_KIND_STRING_UTF8,
    RPYYARV_KIND_STRING_BINARY,
    RPYYARV_KIND_STRING_OTHER,
    RPYYARV_KIND_PROXY,
    RPYYARV_KIND_UNFROZEN = 0x10    /* or'd into a String's kind */
};
int rpyyarv_value_kind(uintptr_t v);
double rpyyarv_float_value(uintptr_t v);
const char *rpyyarv_integer_cstr(uintptr_t v);
long rpyyarv_string_len(uintptr_t v);
const char *rpyyarv_string_ptr(uintptr_t v);
const char *rpyyarv_encoding_name(uintptr_t v);

/* Mutable objects cross as proxies. RPyYARV holds a CRuby object by an
   index into a registered Array: rpyyarv_hold makes one, rpyyarv_release
   frees it. CRuby holds an RPyYARV object as an RPyYARV::Proxy wrapping a
   handle into RPyYARV's own table; once CRuby's GC frees the proxy,
   rpyyarv_dropped_pop returns its handle, or -1 when there is none. */
long rpyyarv_hold(uintptr_t v);
uintptr_t rpyyarv_held(long i);
void rpyyarv_release(long i);
uintptr_t rpyyarv_proxy_class_new(void);
uintptr_t rpyyarv_proxy_arg(int slot, long handle, uintptr_t klass);
long rpyyarv_proxy_handle(uintptr_t v);
long rpyyarv_dropped_pop(void);

/* A call on a proxy runs callback(handle, mid, argc, argv, block, &status)
   in RPyYARV, block being nil or the call's block as a Proc, and argc -1
   asking whether the object has mid. A status other
   than OK raises in CRuby, after RPyYARV has returned: RAISE raises the
   returned exception, JUMP resumes the break, return or throw
   a call RPyYARV made stopped, ERROR an RPyYARV::Error with the message
   rpyyarv_set_callback_error gave and the returned Fixnum as @token, by
   which RPyYARV knows its own error when it comes back. */
enum {
    RPYYARV_CALLBACK_OK,
    RPYYARV_CALLBACK_NO_METHOD,
    RPYYARV_CALLBACK_ERROR,
    RPYYARV_CALLBACK_RAISE,
    RPYYARV_CALLBACK_JUMP
};
typedef uintptr_t (*rpyyarv_callback_t)(long handle, uintptr_t mid, int argc,
                                        uintptr_t *argv, uintptr_t block,
                                        int *status);
void rpyyarv_set_callback(rpyyarv_callback_t f);
void rpyyarv_set_callback_error(const char *msg);

#ifdef __cplusplus
}
#endif

#endif /* RPYYARV_BOOT_SHIM_H */
