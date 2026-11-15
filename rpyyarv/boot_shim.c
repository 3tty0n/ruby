#include <stdlib.h>
#include <ruby.h>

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
