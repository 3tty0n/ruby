from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv import symbols
from rpyyarv.rlib import always_inline, unroll_safe
from rpyyarv.value import Q_NIL, Q_UNDEF
from rpyyarv.boot._core import (_ext, VALUE, BLOCK_HOOK, TRAMP_HOOK, _failed,
                                RubyError)
from rpyyarv.boot._shim import shim
from rpyyarv.boot.klass import entry_arity, entry_code


CALL_KW = 2
SCOPED_KW, SCOPED_FCALL, SCOPED_UNDER_CREF = 1, 2, 4

is_proc = shim('is_proc', 'VALUE v', 'bool', 'rb_obj_is_proc(v) == Qtrue',
               reenters=False, gc=False)

kw_hash_dup = shim('kw_hash_dup', 'VALUE v', 'VALUE', '''
    VALUE dup = rb_hash_dup(v);
    FL_SET(dup, RHASH_PASS_AS_KEYWORDS);
    return dup;''', protect='kw_hash_dup')

_call0 = shim('call0', 'VALUE recv, str mid', 'VALUE',
              'rb_funcallv(recv, rb_intern(mid), 0, NULL)', otherwise='Qundef')

funcalln = shim('funcalln',
                'VALUE recv, ID rid, VALUE a0, VALUE a1, VALUE a2, int argc, '
                'mid mid, flag blocking, flag kw', 'VALUE', """
    const VALUE args[3] = {a0, a1, a2};
    return funcallv_caught(recv, rid, argc, args, blocking, kw);""",
                fail_arg='mid', catches=True)

_funcallv = shim('funcallv', 'VALUE recv, ID rid, VALUES args, mid mid, '
                 'flag blocking, flag kw', 'VALUE',
                 'funcallv_caught(recv, rid, nargs, args, blocking, kw)',
                 fail_arg='mid', catches=True)

_call_entryv = shim('call_entryv', 'VALUE recv, ID rid, VALUE klass, '
                    'VALUE cme, VALUES args, mid mid, flag kw', 'VALUE', """
    int state = 0;
    VALUE r = rb_rpyyarv_call_entry(recv, rid, klass, (const void *)cme, nargs,
                                    args, kw, &state);
    note_failure(state);
    return state ? RPYYARV_FAILED : r;""", fail_arg='mid', catches=True)

cross_entry3 = always_inline(shim(
    'cross_entry3', 'VALUE recv, VALUE klass, VALUE cme, int mode, VALUE a0, '
    'VALUE a1, VALUE a2', 'VALUE',
    'rpyyarv_cross_entry_cached(recv, klass, (const void *)cme, mode, '
    'a0, a1, a2)', raises=False))

_cross_code3 = always_inline(shim(
    'cross_code3', 'VALUE recv, VALUE klass, VALUE cme, int mode, VALUE func, '
    'VALUE invoker, VALUE a0, VALUE a1, VALUE a2', 'VALUE', """
    return rb_rpyyarv_cross_code(rpyyarv_ec_get(), recv, klass,
                                 (const void *)cme, mode,
                                 (VALUE (*)(ANYARGS))func,
                                 (rpyyarv_invoker_t)invoker, a0, a1, a2);""",
    raises=False))

cross_block3 = always_inline(shim(
    'cross_block3', 'VALUE recv, VALUE klass, VALUE cme, int mode, VALUE a0, '
    'VALUE a1, VALUE a2, long handle', 'VALUE', """
    const VALUE args[3] = {a0, a1, a2};
    struct cross_lend l = {handle, 0, 0};
    VALUE r = rpyyarv_cross_block_cached(recv, klass, (const void *)cme, mode,
                                         args, cross_lend_proc, &l);
    settle_lent_proc(l.owner, l.proc);
    return r;""", raises=False))

_cross_fault = shim('rpyyarv_cross_fault', '', 'int', reenters=False, gc=False)

call_with_proc = shim('call_with_proc', 'VALUE recv, ID rid, VALUES args, '
                      'VALUE proc, mid mid, flag kw, int refusal', 'VALUE', """
    return rb_rpyyarv_call_with_proc_kw(recv, rid, nargs, args,
                                        proc ? proc : Qnil, kw, refusal);""",
                      fail_arg='mid')

call_with_block = shim('call_with_block', 'VALUE recv, ID rid, VALUES args, '
                       'long handle, ptr native, ptr native_cref, mid mid, '
                       'flag kw, VALUE klass, VALUE cme', 'VALUE', """
    return call_with_block(recv, rid, nargs, args, handle, native, native_cref,
                           kw, klass, (const void *)cme);""",
                       fail_arg='mid', catches=True)

scoped_call = shim('scoped_call', 'VALUE self_v, VALUE recv, ID rid, '
                   'VALUE refs, ptr cref, VALUES args, VALUE proc, mid mid, '
                   'int flags', 'VALUE', """
    int kw = (flags & %d) != 0, fcall = (flags & %d) != 0;
    if (!proc) proc = Qnil;
    if (flags & %d)
        return rb_rpyyarv_call_under_cref(cref, self_v, recv, rid, nargs, args,
                                          proc, kw, fcall);
    return rb_rpyyarv_refined_call(self_v, recv, rid, refs, nargs, args, proc,
                                   kw, fcall);"""
                   % (SCOPED_KW, SCOPED_FCALL, SCOPED_UNDER_CREF),
                   fail_arg='mid')

call_super_method = shim('call_super_method', 'VALUE m, VALUE recv, '
                         'VALUES args, mid mid, flag kw, VALUE proc', 'VALUE',
                         'call_super_method(m, recv, nargs, args, kw, proc)',
                         fail_arg='mid', before='if (NIL_P(m)) return Qundef;')

call_super_entry = shim('call_super_entry', 'VALUE recv, ID rid, VALUE klass, '
                        'VALUE cme, VALUES args, mid mid, flag kw, VALUE proc',
                        'VALUE', """
    return rb_rpyyarv_enter_super(recv, rid, klass, (const void *)cme, nargs,
                                  args, kw, proc ? proc : Qnil);""",
                        fail_arg='mid')

call_super_lent = shim('call_super_lent', 'VALUE recv, ID rid, VALUE klass, '
                       'VALUE cme, VALUE m, VALUES args, mid mid, flag kw, '
                       'long handle', 'VALUE', """
    return call_super_lent(recv, rid, klass, (const void *)cme, m, nargs, args,
                           kw, handle);""", fail_arg='mid', catches=True)

yield_values = shim('yield_values', 'VALUES args, flag kw', 'VALUE', """
    return kw ? rb_yield_values_kw(nargs, args, RB_PASS_KEYWORDS)
              : rb_yield_values2(nargs, args);""", protect='yield')

define_method_entry = shim(
    'define_method', 'VALUE klass, ID rid, int visibility, ptr native, '
    'ptr native_cref', 'VALUE',
    'define_method(klass, rid, visibility, native, native_cref)',
    protect='define_method')

proc_new = shim('proc_new', 'long handle', 'VALUE', """
    VALUE owner = TypedData_Wrap_Struct(0, &handle_owner_type,
                                        (void *)(uintptr_t)(handle + 1));
    FL_SET_RAW(owner, OWNER_ESCAPED);
    return rb_rpyyarv_proc_new(block_yielder, owner, sentinel_self());""",
                protect='Proc.new')

install_block_callback = _ext('rpyyarv_set_block_callback', [BLOCK_HOOK],
                              lltype.Void, reenters=False)

install_trampoline_callback = _ext('rpyyarv_set_trampoline_callback',
                                   [TRAMP_HOOK], lltype.Void, reenters=False)

pop_dead_handle = shim('pop_dead_handle', '', 'long',
                       'index_list_pop(&dead_handles)',
                       reenters=False, gc=False)

dead_handle_count = shim('dead_handle_count', '', 'long', 'dead_handles.n',
                         reenters=False, gc=False)

block_sentinel = shim('block_sentinel', '', 'VALUE', 'sentinel_self()',
                      raises=False)

proc_handle = shim('rpyyarv_proc_handle', 'VALUE v', 'long',
                   reenters=False, gc=False)


def call0(recv, mid):
    v = _call0(recv, mid)
    if v == Q_UNDEF:
        raise RubyError(mid)
    return v


def funcallv(recv, rid, args, mid, blocking=False, kw=False):
    argc = len(args)
    if kw and argc == 0:
        raise RubyError(symbols.name_of(mid))
    if argc <= 3:
        return funcalln(recv, rid, args[0] if argc else 0,
                        args[1] if argc > 1 else 0, args[2] if argc > 2 else 0,
                        argc, mid, blocking, kw)
    return _funcallv(recv, rid, args, mid, blocking, kw)


class CalleeCode(object):
    _immutable_fields_ = ['func', 'invoker', 'arity']

    def __init__(self, func, invoker, arity):
        self.func = func
        self.invoker = invoker
        self.arity = arity

    @always_inline
    def takes(self, count, mode):
        if mode & CALL_KW:
            return False
        return self.arity < 0 or self.arity == count


def callee_code(cme):
    func = entry_code(cme, 0)
    if func == 0:
        return None
    return CalleeCode(func, entry_code(cme, 1), entry_arity(cme))


@always_inline
def cross_code3(recv, klass, cme, code, mode, a0, a1, a2):
    return _cross_code3(recv, klass, cme, mode, code.func, code.invoker, a0,
                        a1, a2)


def cross_fault(mid):
    if _cross_fault() != 0:
        _failed(symbols.name_of(mid))
    return Q_NIL


def call_entryv(recv, rid, klass, cme, args, mid, flags):
    kw = flags & CALL_KW != 0
    if kw and len(args) == 0:
        raise RubyError(symbols.name_of(mid))
    return _call_entryv(recv, rid, klass, cme, args, mid, kw)


def as_signed(v):
    return rffi.cast(lltype.Signed, v)


def as_int(v):
    return rffi.cast(lltype.Signed, v)


def store_int(p, n):
    p[0] = rffi.cast(rffi.INT, n)


def store_value(p, v):
    p[0] = rffi.cast(VALUE, v)


@unroll_safe
def read_values(argv, argc):
    out = [0] * argc
    i = 0
    while i < argc:
        out[i] = read_value_at(argv, i)
        i += 1
    return out


def read_value_at(argv, i):
    return rffi.cast(lltype.Signed, argv[i])


def as_value(n):
    return rffi.cast(VALUE, n)
