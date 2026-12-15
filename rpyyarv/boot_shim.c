#include <stdlib.h>
#include <string.h>
#include <ruby.h>
#include <ruby/encoding.h>

#include "boot_shim.h"

/* Declared in the internal header iseq.h; forward-declared to avoid
   pulling in vm_core.h. */
struct rb_iseq_struct;
VALUE rb_iseqw_new(const struct rb_iseq_struct *iseq);

/* Declared in the internal header internal/bignum.h. */
VALUE rb_int_parse_cstr(const char *str, ssize_t len, char **endp,
                        size_t *ndigits, int base, int flags);
#define RB_INT_PARSE_DEFAULT 0x07

void *
rpyyarv_boot(int argc, char **argv, int *status_out)
{
    /* Must live on the machine stack: ruby_init_stack records its address
       as the lower bound of the conservative GC scan. */
    VALUE variable_in_this_stack_frame;

    ruby_sysinit(&argc, &argv);
    ruby_init_stack(&variable_in_this_stack_frame);
    ruby_init();

    void *n = ruby_options(argc, argv);

    /* ruby_options returns Qtrue/Qfalse/Fixnum instead of an ISeq for
       --version, --help and syntax errors. */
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
    return ruby_cleanup(status);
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
    VALUE r = rb_protect(call0_body, (VALUE)&a, state);
    if (*state) {
        /* Clear it, or the next call re-raises. */
        rb_set_errinfo(Qnil);
        return (uintptr_t)Qnil;
    }
    return (uintptr_t)r;
}

static VALUE
require_body(VALUE path)
{
    return rb_require_string(path);
}

/* CRuby's own require, so a file its require_relative already loaded is
   not evaluated a second time */
int
rpyyarv_require(const char *path)
{
    int state = 0;
    rb_protect(require_body, rb_str_new_cstr(path), &state);
    if (state)
        rb_set_errinfo(Qnil);
    return state;
}

uintptr_t
rpyyarv_iseqw_new(void *iseq)
{
    VALUE v = rb_iseqw_new((const struct rb_iseq_struct *)iseq);
    /* The wrapper is held only in FFI-side memory, which the GC never
       scans. Pin it (it also marks the wrapped iseq). Boot-once, so the
       permanent registration is fine. */
    rb_gc_register_mark_object(v);
    return (uintptr_t)v;
}

const char *
rpyyarv_cstr(uintptr_t str)
{
    VALUE v = (VALUE)str;
    if (!RB_TYPE_P(v, T_STRING)) return NULL;
    return rb_string_value_cstr(&v);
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
    rb_protect(inspect_body, (VALUE)&a, &state);
    if (state) {
        rb_set_errinfo(Qnil);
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

int rpyyarv_is_array(uintptr_t v)  { return RB_TYPE_P((VALUE)v, T_ARRAY) ? 1 : 0; }
int rpyyarv_is_symbol(uintptr_t v) { return SYMBOL_P((VALUE)v) ? 1 : 0; }
int rpyyarv_is_fixnum(uintptr_t v) { return FIXNUM_P((VALUE)v) ? 1 : 0; }
int rpyyarv_is_float(uintptr_t v)  { return RB_FLOAT_TYPE_P((VALUE)v) ? 1 : 0; }
int rpyyarv_is_string(uintptr_t v) { return RB_TYPE_P((VALUE)v, T_STRING) ? 1 : 0; }
int rpyyarv_is_hash(uintptr_t v)   { return RB_TYPE_P((VALUE)v, T_HASH) ? 1 : 0; }
int rpyyarv_is_nil(uintptr_t v)    { return NIL_P((VALUE)v) ? 1 : 0; }
int rpyyarv_is_true(uintptr_t v)   { return (VALUE)v == Qtrue ? 1 : 0; }
int rpyyarv_is_false(uintptr_t v)  { return (VALUE)v == Qfalse ? 1 : 0; }

long
rpyyarv_num2long(uintptr_t v)
{
    VALUE val = (VALUE)v;
    if (!RB_INTEGER_TYPE_P(val)) return 0;
    return NUM2LONG(val);
}

double
rpyyarv_num2dbl(uintptr_t v)
{
    VALUE val = (VALUE)v;
    if (!RB_FLOAT_TYPE_P(val)) return 0.0;
    return RFLOAT_VALUE(val);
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

int
rpyyarv_format_fixed(char *buf, size_t size, int prec, double x)
{
    return ruby_snprintf(buf, size, "%.*f", prec, x);
}

int
rpyyarv_str_to_fixnum(const char *ptr, long len, long *out)
{
    VALUE v = rb_int_parse_cstr(ptr, len, NULL, NULL, 0, RB_INT_PARSE_DEFAULT);
    if (NIL_P(v)) return 0;
    if (!FIXNUM_P(v)) return 2;
    *out = FIX2LONG(v);
    return 1;
}

static VALUE
compile_file_body(VALUE path)
{
    VALUE klass = rb_path2class("RubyVM::InstructionSequence");
    return rb_funcall(klass, rb_intern("compile_file"), 1, path);
}

uintptr_t
rpyyarv_compile_file(const char *path, int *state)
{
    *state = 0;
    VALUE v = rb_protect(compile_file_body, rb_str_new_cstr(path), state);
    if (*state) {
        rb_set_errinfo(Qnil);
        return (uintptr_t)Qnil;
    }
    /* Pinned like the main script's wrapper, once per required file. */
    rb_gc_register_mark_object(v);
    return (uintptr_t)v;
}

static VALUE delegation_error = Qnil;
static int delegation_jump;

static void
note_error(int state)
{
    VALUE err = rb_errinfo();
    /* break, return and throw leave an internal object here, which
       proxy_call's rb_jump_tag needs, so it stays */
    delegation_error = RB_TYPE_P(err, T_OBJECT) ? err : Qnil;
    delegation_jump = NIL_P(delegation_error) ? state : 0;
    if (!delegation_jump) rb_set_errinfo(Qnil);
}
/* Heap VALUEs made for the next call's receiver and arguments, its result,
   and a String read back; registered so no GC frees them in between. */
static VALUE delegation_slots[RPYYARV_SLOTS];
static VALUE delegation_result = Qnil;
static VALUE delegation_scratch = Qnil;

static VALUE held = Qnil;
static VALUE proxy_class = Qnil;
static ID id_call;
static VALUE error_class = Qnil;
static void define_proxy_class(void);

static VALUE
delegation_init_body(VALUE unused)
{
    (void)unused;
    define_proxy_class();
    VALUE binding = rb_const_get(rb_cObject, rb_intern("TOPLEVEL_BINDING"));
    /* RPyYARV writes fd 1 directly; a buffered $stdout would reorder output. */
    rb_funcall(rb_stdout, rb_intern("sync="), 1, Qtrue);
    return rb_funcall(binding, rb_intern("receiver"), 0);
}

uintptr_t
rpyyarv_delegation_init(uintptr_t qfalse, uintptr_t qnil, uintptr_t qtrue,
                        uintptr_t qundef)
{
    int state = 0;
    if (qfalse != Qfalse || qnil != Qnil || qtrue != Qtrue || qundef != Qundef)
        return 0;
    rb_gc_register_address(&delegation_error);
    rb_gc_register_address(&delegation_result);
    rb_gc_register_address(&delegation_scratch);
    rb_gc_register_address(&held);
    rb_gc_register_address(&proxy_class);
    rb_gc_register_address(&error_class);
    if (NIL_P(held)) held = rb_ary_new();
    for (int i = 0; i < RPYYARV_SLOTS; i++) {
        delegation_slots[i] = Qnil;
        rb_gc_register_address(&delegation_slots[i]);
    }
    VALUE main = rb_protect(delegation_init_body, Qnil, &state);
    if (state) {
        rb_set_errinfo(Qnil);
        return 0;
    }
    return (uintptr_t)main;
}

uintptr_t
rpyyarv_intern(const char *name)
{
    return (uintptr_t)rb_intern(name);
}

struct call_args {
    VALUE recv;
    ID mid;
    int argc;
    const VALUE *argv;
    VALUE block;
};

static VALUE proxy_block_body(RB_BLOCK_CALL_FUNC_ARGLIST(arg, proxy));

static VALUE
proc_block_body(RB_BLOCK_CALL_FUNC_ARGLIST(arg, proc))
{
    (void)arg;
    return rb_proc_call_with_block(proc, argc, argv, blockarg);
}

/* rb_block_call, unlike rb_funcall_with_block, may call a private method */
static VALUE
call_body(VALUE argp)
{
    struct call_args *a = (struct call_args *)argp;
    if (NIL_P(a->block))
        return rb_funcallv(a->recv, a->mid, a->argc, a->argv);
    if (rpyyarv_proxy_handle((uintptr_t)a->block) >= 0)
        return rb_block_call(a->recv, a->mid, a->argc, a->argv,
                             proxy_block_body, a->block);
    return rb_block_call(a->recv, a->mid, a->argc, a->argv, proc_block_body,
                         a->block);
}

uintptr_t
rpyyarv_call(uintptr_t recv, uintptr_t mid, int argc,
             uintptr_t a0, uintptr_t a1, uintptr_t a2)
{
    return rpyyarv_call_with_block(recv, mid, argc, a0, a1, a2,
                                   (uintptr_t)Qnil);
}

static uintptr_t
protect_call(uintptr_t recv, uintptr_t mid, int argc, const VALUE *argv,
             uintptr_t block)
{
    struct call_args a;
    int state = 0;
    a.block = (VALUE)block;
    a.recv = (VALUE)recv;
    a.mid = (ID)mid;
    a.argc = argc;
    a.argv = argv;
    VALUE r = rb_protect(call_body, (VALUE)&a, &state);
    if (state) {
        note_error(state);
        return (uintptr_t)Qundef;
    }
    delegation_result = r;
    return (uintptr_t)r;
}

uintptr_t
rpyyarv_call_with_block(uintptr_t recv, uintptr_t mid, int argc,
                        uintptr_t a0, uintptr_t a1, uintptr_t a2,
                        uintptr_t block)
{
    VALUE argv[3] = { (VALUE)a0, (VALUE)a1, (VALUE)a2 };
    return protect_call(recv, mid, argc, argv, block);
}

uintptr_t *
rpyyarv_argv(void)
{
    return (uintptr_t *)&delegation_slots[RPYYARV_ARGV_SLOT];
}

uintptr_t
rpyyarv_callv(uintptr_t recv, uintptr_t mid, int argc, uintptr_t *argv,
              uintptr_t block)
{
    VALUE buf[RPYYARV_MAX_ARGC];
    memcpy(buf, argv, argc * sizeof(VALUE));
    return protect_call(recv, mid, argc, buf, block);
}

const char *
rpyyarv_delegation_error(void)
{
    if (NIL_P(delegation_error)) return "a non-local jump";
    return rpyyarv_inspect_cstr((uintptr_t)delegation_error);
}

/* Exported by the patched vm.c for --delegate-direct */
void *rb_rpyyarv_yjit_compile(VALUE recv, ID mid, int argc, const VALUE *argv,
                              int *unsupported);
VALUE rb_rpyyarv_yjit_run(void *entry, VALUE recv, ID mid, int argc,
                          const VALUE *argv);

struct direct_args {
    struct call_args call;
    void *entry;
    int unsupported;
};

static int direct_stale = 0;
static int direct_raised = 0;

static VALUE
direct_compile_body(VALUE argp)
{
    struct direct_args *a = (struct direct_args *)argp;
    a->entry = rb_rpyyarv_yjit_compile(a->call.recv, a->call.mid,
                                       a->call.argc, a->call.argv,
                                       &a->unsupported);
    return Qnil;
}

static VALUE
direct_run_body(VALUE argp)
{
    struct direct_args *a = (struct direct_args *)argp;
    return rb_rpyyarv_yjit_run(a->entry, a->call.recv, a->call.mid,
                               a->call.argc, a->call.argv);
}

static VALUE
direct_protect(VALUE (*body)(VALUE), struct direct_args *a,
               uintptr_t recv, uintptr_t mid, int argc, const VALUE *argv)
{
    int state = 0;
    direct_raised = 0;
    a->call.recv = (VALUE)recv;
    a->call.mid = (ID)mid;
    a->call.argc = argc;
    a->call.argv = argv;
    a->call.block = Qnil;
    VALUE r = rb_protect(body, (VALUE)a, &state);
    if (state) {
        note_error(state);
        direct_raised = 1;
        return Qundef;
    }
    return r;
}

uintptr_t
rpyyarv_direct_compilev(uintptr_t recv, uintptr_t mid, int argc,
                        uintptr_t *argv)
{
    struct direct_args a;
    a.entry = NULL;
    a.unsupported = 0;
    if (RB_UNDEF_P(direct_protect(direct_compile_body, &a, recv, mid, argc,
                                  (const VALUE *)argv)))
        return 1;
    if (a.unsupported)
        return 2;
    return (uintptr_t)a.entry;
}

uintptr_t
rpyyarv_direct_compile(uintptr_t recv, uintptr_t mid, int argc,
                       uintptr_t a0, uintptr_t a1, uintptr_t a2)
{
    uintptr_t argv[3] = { a0, a1, a2 };
    return rpyyarv_direct_compilev(recv, mid, argc, argv);
}

uintptr_t
rpyyarv_direct_runv(uintptr_t entry, uintptr_t recv, uintptr_t mid,
                    int argc, uintptr_t *argv)
{
    struct direct_args a;
    a.entry = (void *)entry;
    direct_stale = 0;
    VALUE r = direct_protect(direct_run_body, &a, recv, mid, argc,
                             (const VALUE *)argv);
    /* rb_rpyyarv_yjit_run returns Qundef itself only for a stale entry */
    if (RB_UNDEF_P(r) && !direct_raised)
        direct_stale = 1;
    else if (!RB_UNDEF_P(r))
        delegation_result = r;
    return (uintptr_t)r;
}

uintptr_t
rpyyarv_direct_run(uintptr_t entry, uintptr_t recv, uintptr_t mid, int argc,
                   uintptr_t a0, uintptr_t a1, uintptr_t a2)
{
    uintptr_t argv[3] = { a0, a1, a2 };
    return rpyyarv_direct_runv(entry, recv, mid, argc, argv);
}

int
rpyyarv_direct_stale(void)
{
    return direct_stale;
}

uintptr_t
rpyyarv_float_arg(int slot, double x)
{
    return (uintptr_t)(delegation_slots[slot] = DBL2NUM(x));
}

uintptr_t
rpyyarv_integer_arg(int slot, const char *decimal)
{
    return (uintptr_t)(delegation_slots[slot] = rb_cstr2inum(decimal, 10));
}

uintptr_t
rpyyarv_string_arg(int slot, const char *ptr, long len, int binary,
                   int frozen)
{
    VALUE s = binary ? rb_str_new(ptr, len) : rb_utf8_str_new(ptr, len);
    if (frozen) rb_str_freeze(s);
    return (uintptr_t)(delegation_slots[slot] = s);
}

uintptr_t
rpyyarv_id2sym(uintptr_t id)
{
    return (uintptr_t)ID2SYM((ID)id);
}

int
rpyyarv_value_kind(uintptr_t value)
{
    VALUE v = (VALUE)value;
    if (RB_FLOAT_TYPE_P(v)) return RPYYARV_KIND_FLOAT;
    if (RB_TYPE_P(v, T_BIGNUM)) return RPYYARV_KIND_BIGNUM;
    if (RB_SYMBOL_P(v)) return RPYYARV_KIND_SYMBOL;
    if (rpyyarv_proxy_handle(value) >= 0) return RPYYARV_KIND_PROXY;
    if (!RB_TYPE_P(v, T_STRING)) return RPYYARV_KIND_OTHER;
    int unfrozen = OBJ_FROZEN(v) ? 0 : RPYYARV_KIND_UNFROZEN;
    rb_encoding *enc = rb_enc_get(v);
    if (enc == rb_utf8_encoding() || enc == rb_usascii_encoding())
        return RPYYARV_KIND_STRING_UTF8 | unfrozen;
    if (enc == rb_ascii8bit_encoding())
        return RPYYARV_KIND_STRING_BINARY | unfrozen;
    return RPYYARV_KIND_STRING_OTHER | unfrozen;
}

double
rpyyarv_float_value(uintptr_t v)
{
    return RFLOAT_VALUE((VALUE)v);
}

const char *
rpyyarv_integer_cstr(uintptr_t v)
{
    delegation_scratch = rb_big2str((VALUE)v, 10);
    return StringValueCStr(delegation_scratch);
}

long
rpyyarv_string_len(uintptr_t v)
{
    return RSTRING_LEN((VALUE)v);
}

const char *
rpyyarv_string_ptr(uintptr_t v)
{
    return RSTRING_PTR((VALUE)v);
}

const char *
rpyyarv_encoding_name(uintptr_t v)
{
    return rb_enc_name(rb_enc_get((VALUE)v));
}

/* Indices of held that RPyYARV no longer uses, or of dropped proxies */
struct index_stack {
    long *items;
    long len, cap;
};

static int
index_push(struct index_stack *st, long i)
{
    if (st->len == st->cap) {
        long cap = st->cap ? st->cap * 2 : 64;
        long *items = realloc(st->items, cap * sizeof(long));
        if (!items) return 0;
        st->items = items;
        st->cap = cap;
    }
    st->items[st->len++] = i;
    return 1;
}

static long
index_pop(struct index_stack *st)
{
    return st->len ? st->items[--st->len] : -1;
}

static struct index_stack held_free;
static struct index_stack dropped;
static struct index_stack released;

long
rpyyarv_hold(uintptr_t v)
{
    long i;
    while ((i = index_pop(&released)) >= 0) {
        rb_ary_store(held, i, Qnil);
        if (!index_push(&held_free, i))
            rb_bug("rpyyarv: out of memory releasing a held VALUE");
    }
    i = index_pop(&held_free);
    if (i < 0) {
        i = RARRAY_LEN(held);
        rb_ary_push(held, (VALUE)v);
    }
    else {
        rb_ary_store(held, i, (VALUE)v);
    }
    return i;
}

uintptr_t
rpyyarv_held(long i)
{
    return (uintptr_t)RARRAY_AREF(held, i);
}

/* Runs inside RPython's GC, so CRuby's heap is left to the next hold */
void
rpyyarv_release(long i)
{
    if (!index_push(&released, i))
        rb_bug("rpyyarv: out of memory releasing a held VALUE");
}

/* A proxy's data is its handle + 1, since GC skips dfree for a NULL one */
static void
proxy_free(void *data)
{
    if (!index_push(&dropped, (long)(intptr_t)data - 1))
        rb_bug("rpyyarv: out of memory dropping a proxy");
}

static const rb_data_type_t proxy_type = {
    "RPyYARV::Proxy",
    {0, proxy_free, 0, 0, {0}},
    0, 0, RUBY_TYPED_FREE_IMMEDIATELY | RUBY_TYPED_WB_PROTECTED
};

/* A subclass of RPyYARV::Proxy for one RPyYARV class, on which the methods
   CRuby has called get defined, so later calls skip method_missing */
uintptr_t
rpyyarv_proxy_class_new(void)
{
    return (uintptr_t)rb_class_new(proxy_class);
}

uintptr_t
rpyyarv_proxy_arg(int slot, long handle, uintptr_t klass)
{
    VALUE proxy = rb_data_typed_object_wrap(
        klass ? (VALUE)klass : proxy_class, (void *)(intptr_t)(handle + 1),
        &proxy_type);
    return (uintptr_t)(delegation_slots[slot] = proxy);
}

long
rpyyarv_proxy_handle(uintptr_t value)
{
    VALUE v = (VALUE)value;
    if (!RB_TYPE_P(v, T_DATA) || !RTYPEDDATA_P(v) ||
            RTYPEDDATA_TYPE(v) != &proxy_type)
        return -1;
    return (long)(intptr_t)RTYPEDDATA_GET_DATA(v) - 1;
}

long
rpyyarv_dropped_pop(void)
{
    return index_pop(&dropped);
}

static rpyyarv_callback_t callback = NULL;
static char *callback_error = NULL;

void
rpyyarv_set_callback(rpyyarv_callback_t f)
{
    callback = f;
}

void
rpyyarv_set_callback_error(const char *msg)
{
    free(callback_error);
    callback_error = strdup(msg);
}

static VALUE proxy_direct(int argc, VALUE *argv, VALUE self);

static VALUE
proxy_call(VALUE self, ID mid, int argc, const VALUE *argv, VALUE block,
           int learn)
{
    int status = RPYYARV_CALLBACK_OK;
    VALUE r = (VALUE)callback(rpyyarv_proxy_handle((uintptr_t)self),
                              (uintptr_t)mid, argc, (uintptr_t *)argv,
                              (uintptr_t)block, &status);
    if (learn && status != RPYYARV_CALLBACK_NO_METHOD) {
        VALUE klass = rb_obj_class(self);
        if (klass != proxy_class)
            rb_define_method_id(klass, mid, proxy_direct, -1);
    }
    if (status == RPYYARV_CALLBACK_NO_METHOD)
        rb_raise(rb_eNoMethodError, "undefined method '%s' for an RPyYARV "
                 "object", rb_id2name(mid));
    if (status == RPYYARV_CALLBACK_RAISE)
        rb_exc_raise(r);
    if (status == RPYYARV_CALLBACK_JUMP)
        rb_jump_tag(delegation_jump);
    if (status != RPYYARV_CALLBACK_OK) {
        VALUE exc = rb_exc_new_cstr(error_class, callback_error ?
                                    callback_error : "RPyYARV failed");
        rb_ivar_set(exc, rb_intern("@token"), r);
        rb_exc_raise(exc);
    }
    return r;
}

static VALUE
proxy_method_missing(int argc, VALUE *argv, VALUE self)
{
    if (argc < 1 || !RB_SYMBOL_P(argv[0]))
        rb_raise(rb_eArgError, "no method name given");
    VALUE block = rb_block_given_p() ? rb_block_proc() : Qnil;
    return proxy_call(self, SYM2ID(argv[0]), argc - 1, argv + 1, block, 1);
}

static VALUE
proxy_direct(int argc, VALUE *argv, VALUE self)
{
    VALUE block = rb_block_given_p() ? rb_block_proc() : Qnil;
    return proxy_call(self, rb_frame_callee(), argc, argv, block, 0);
}

/* The Proc that stands for an RPyYARV block calls it through its proxy */
static VALUE
proxy_block_body(RB_BLOCK_CALL_FUNC_ARGLIST(arg, proxy))
{
    (void)arg;
    return proxy_call(proxy, id_call, argc, argv, blockarg, 0);
}

/* argc -1 asks whether RPyYARV's object has the method */
static VALUE
proxy_respond_to_missing(VALUE self, VALUE name, VALUE priv)
{
    (void)priv;
    return proxy_call(self, rb_sym2id(name), -1, NULL, Qnil, 0);
}

static void
define_proxy_class(void)
{
    if (!NIL_P(proxy_class)) return;
    VALUE mod = rb_define_module("RPyYARV");
    error_class = rb_define_class_under(mod, "Error", rb_eStandardError);
    proxy_class = rb_define_class_under(mod, "Proxy", rb_cBasicObject);
    id_call = rb_intern("call");
    rb_undef_alloc_func(proxy_class);
    rb_define_private_method(proxy_class, "method_missing",
                             proxy_method_missing, -1);
    rb_define_private_method(proxy_class, "respond_to_missing?",
                             proxy_respond_to_missing, 2);
    /* RPyYARV answers these, not BasicObject's identity */
    rb_undef_method(proxy_class, "==");
    rb_undef_method(proxy_class, "!=");
    rb_undef_method(proxy_class, "!");
}

struct const_args {
    VALUE cbase;
    ID id;
};

static VALUE
const_get_body(VALUE argp)
{
    struct const_args *a = (struct const_args *)argp;
    return rb_const_get_at(NIL_P(a->cbase) ? rb_cObject : a->cbase, a->id);
}

uintptr_t
rpyyarv_const_get(uintptr_t cbase, uintptr_t id)
{
    struct const_args a;
    int state = 0;
    a.cbase = (VALUE)cbase;
    a.id = (ID)id;
    VALUE r = rb_protect(const_get_body, (VALUE)&a, &state);
    if (state) {
        delegation_error = rb_errinfo();
        rb_set_errinfo(Qnil);
        return (uintptr_t)Qundef;
    }
    delegation_result = r;
    return (uintptr_t)r;
}

uintptr_t
rpyyarv_delegation_exception(void)
{
    return (uintptr_t)delegation_error;
}

long
rpyyarv_error_token(void)
{
    if (NIL_P(error_class) || !rb_obj_is_kind_of(delegation_error, error_class))
        return -1;
    VALUE token = rb_attr_get(delegation_error, rb_intern("@token"));
    return FIXNUM_P(token) ? FIX2LONG(token) : -1;
}
