"""proc.c + vm_method.c: Proc, blocks, and the C trampoline."""
from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv import symbols
from rpyyarv.boot._core import (_ext, _v, VALUE, VALUEP, INTP, MAX_ARGC,
                                BLOCK_HOOK, TRAMP_HOOK, _enter_status,
                                _leave_status, _leave_status_code,
                                _enter_argv, _leave_argv, _current_nesting,
                                _leave_status_code_at,
                                _enter_status_at, _leave_status_at,
                                _enter_argv_at, _leave_argv_at,
                                _failed, _failed_mid, RubyError,
                                ForeignJump, FOREIGN_TAG)
from rpyyarv.boot._shim import shim


is_proc = shim('is_proc', 'VALUE v', 'bool', 'rb_obj_is_proc(v) == Qtrue',
               reenters=False, gc=False)

# RHASH_PASS_AS_KEYWORDS: a ruby2_keywords-forwarded Hash.
kw_hash_p = shim('kw_hash_p', 'VALUE v', 'bool',
                 'RB_TYPE_P(v, T_HASH) && (RBASIC(v)->flags & '
                 'RHASH_PASS_AS_KEYWORDS)', reenters=False, gc=False)

# A flagged copy, as Hash.ruby2_keywords_hash makes; the input is unharmed.
kw_hash_dup = shim('kw_hash_dup', 'VALUE v', 'VALUE', '''
    VALUE dup = rb_hash_dup(v);
    FL_SET(dup, RHASH_PASS_AS_KEYWORDS);
    return dup;''', protect='kw_hash_dup')


rb_call0 = _ext('rpyyarv_call0', [VALUE, rffi.CCHARP, INTP], VALUE, reenters=True)


rb_funcallv_id = _ext('rpyyarv_funcallv_id',
                      [VALUE, VALUE, rffi.INT, VALUEP, INTP], VALUE, reenters=True)


rb_funcallv_id_blocking = _ext(
    'rpyyarv_funcallv_id_blocking',
    [VALUE, VALUE, rffi.INT, VALUEP, INTP], VALUE, reenters=True)


rb_funcall3_id = _ext('rpyyarv_funcall3_id',
                      [VALUE, VALUE, rffi.INT, VALUE, VALUE, VALUE, rffi.INT,
                       INTP], VALUE, reenters=True)

rb_funcallv_public_id = _ext('rpyyarv_funcallv_public_id',
                             [VALUE, VALUE, rffi.INT, VALUEP, INTP], VALUE,
                             reenters=True)


rb_funcallv_public_id_blocking = _ext(
    'rpyyarv_funcallv_public_id_blocking',
    [VALUE, VALUE, rffi.INT, VALUEP, INTP], VALUE, reenters=True,
    releasegil=False)


rb_funcallv_kw_id = _ext('rpyyarv_funcallv_kw_id',
                         [VALUE, VALUE, rffi.INT, VALUEP, rffi.INT, INTP],
                         VALUE, reenters=True)


rb_set_block_callback = _ext('rpyyarv_set_block_callback', [BLOCK_HOOK],
                             lltype.Void, reenters=False)


rb_call_with_block = _ext('rpyyarv_call_with_block',
                          [VALUE, VALUE, rffi.INT, VALUEP, rffi.LONG,
                           rffi.VOIDP, rffi.VOIDP, rffi.INT, INTP], VALUE,
                          reenters=True)


rb_call_with_proc = _ext('rpyyarv_call_with_proc',
                         [VALUE, VALUE, rffi.INT, VALUEP, VALUE,
                          rffi.INT, INTP], VALUE, reenters=True)


rb_set_trampoline_callback = _ext('rpyyarv_set_trampoline_callback',
                                  [TRAMP_HOOK], lltype.Void, reenters=False)


rb_define_method_id = _ext('rpyyarv_define_method',
                           [VALUE, VALUE, rffi.INT, rffi.VOIDP, rffi.VOIDP,
                            INTP], VALUE, reenters=True)


rb_proc_new = _ext('rpyyarv_proc_new', [rffi.LONG, INTP], VALUE, reenters=True)


rb_pop_dead_handle = _ext('rpyyarv_pop_dead_handle', [], rffi.LONG,
                          reenters=False, gc=False)


rb_dead_handle_count = _ext('rpyyarv_dead_handle_count', [], rffi.LONG,
                            reenters=False, gc=False)


rb_block_sentinel = _ext('rpyyarv_block_sentinel', [], VALUE, reenters=True)


rb_proc_handle = _ext('rpyyarv_proc_handle', [VALUE], rffi.LONG,
                      reenters=False, gc=False)


rb_yield_values = _ext('rpyyarv_yield_values',
                       [rffi.INT, VALUEP, rffi.INT, INTP], VALUE,
                       reenters=True)


YIELD_OK = 0
YIELD_BREAK = 1
YIELD_RAISE = 2
YIELD_TAG = 3


def yield_values(args, kw):
    """Yield to the block of the trampoline frame; (value, state)."""
    argc = len(args)
    if argc > MAX_ARGC:
        raise RubyError('yield')
    argv = _enter_argv(argc)
    i = 0
    while i < argc:
        argv[i] = rffi.cast(VALUE, args[i])
        i += 1
    with lltype.scoped_alloc(INTP.TO, 1) as st:
        st[0] = rffi.cast(rffi.INT, 0)
        v = rb_yield_values(rffi.cast(rffi.INT, argc), argv,
                            rffi.cast(rffi.INT, 1 if kw else 0), st)
        state = rffi.cast(lltype.Signed, st[0])
    _leave_argv(argv)
    if state == YIELD_RAISE:
        _failed('yield')
    return rffi.cast(lltype.Signed, v), state


rb_call_super_method = _ext('rpyyarv_call_super_method',
                            [VALUE, VALUE, rffi.INT, VALUEP, rffi.INT, VALUE,
                             INTP], VALUE, reenters=True)


def call0(recv, mid):
    with lltype.scoped_alloc(INTP.TO, 1) as state:
        state[0] = rffi.cast(rffi.INT, 0)
        with rffi.scoped_str2charp(mid) as c_mid:
            v = rb_call0(_v(recv), c_mid, state)
        code = rffi.cast(lltype.Signed, state[0])
        if code == FOREIGN_TAG:
            raise ForeignJump()
        if code != 0:
            raise RubyError(mid)
        return rffi.cast(lltype.Signed, v)


def funcallv(recv, rid, args, mid, public_only=False, blocking=False):
    """public_only picks rb_funcallv_public, which honours visibility."""
    argc = len(args)
    if argc > MAX_ARGC:
        raise RubyError(symbols.name_of(mid))
    nesting = _current_nesting()
    argv = _enter_argv_at(nesting, argc)
    i = 0
    while i < argc:
        argv[i] = rffi.cast(VALUE, args[i])
        i += 1
    return _funcallv_argv(nesting, argv, recv, rid, argc, mid, public_only,
                          blocking)


def funcalln(recv, rid, a0, a1, a2, argc, mid, public_only=False):
    """funcallv for argc <= 3, the args passed by value: no argv to fill."""
    nesting = _current_nesting()
    state = _enter_status_at(nesting)
    v = rb_funcall3_id(
        rffi.cast(VALUE, recv), rffi.cast(VALUE, rid),
        rffi.cast(rffi.INT, argc), rffi.cast(VALUE, a0),
        rffi.cast(VALUE, a1), rffi.cast(VALUE, a2),
        rffi.cast(rffi.INT, 1 if public_only else 0), state)
    code = _leave_status_code_at(nesting, state)
    if code == FOREIGN_TAG:
        raise ForeignJump()
    if code != 0:
        _failed_mid(mid)
    return rffi.cast(lltype.Signed, v)


def _funcallv_argv(nesting, argv, recv, rid, argc, mid, public_only, blocking):
    state = _enter_status_at(nesting)
    if public_only:
        fn = (rb_funcallv_public_id_blocking if blocking
              else rb_funcallv_public_id)
        v = fn(
            rffi.cast(VALUE, recv), rffi.cast(VALUE, rid),
            rffi.cast(rffi.INT, argc), argv, state)
    else:
        fn = rb_funcallv_id_blocking if blocking else rb_funcallv_id
        v = fn(
            rffi.cast(VALUE, recv), rffi.cast(VALUE, rid),
            rffi.cast(rffi.INT, argc), argv, state)
    code = _leave_status_code_at(nesting, state)
    ret = rffi.cast(lltype.Signed, v)
    _leave_argv_at(nesting, argv)
    if code == FOREIGN_TAG:
        raise ForeignJump()
    if code != 0:
        _failed_mid(mid)
    return ret


def funcallv_kw(recv, rid, args, mid, public_only=False):
    """args[-1] must be a Hash; it reaches the callee as keywords."""
    argc = len(args)
    if argc > MAX_ARGC or argc < 1:
        raise RubyError(symbols.name_of(mid))
    argv = _enter_argv(argc)
    i = 0
    while i < argc:
        argv[i] = rffi.cast(VALUE, args[i])
        i += 1
    state = _enter_status()
    v = rb_funcallv_kw_id(
        rffi.cast(VALUE, recv), rffi.cast(VALUE, rid),
        rffi.cast(rffi.INT, argc), argv,
        rffi.cast(rffi.INT, 1 if public_only else 0), state)
    code = _leave_status_code(state)
    ret = rffi.cast(lltype.Signed, v)
    _leave_argv(argv)
    if code == FOREIGN_TAG:
        raise ForeignJump()
    if code != 0:
        _failed_mid(mid)
    return ret


def call_with_proc(recv, rid, args, proc, mid, kw=False):
    """CRuby runs the Proc itself, so its cref and break/return stay CRuby's."""
    argc = len(args)
    if argc > MAX_ARGC:
        raise RubyError(symbols.name_of(mid))
    argv = _enter_argv(argc)
    i = 0
    while i < argc:
        argv[i] = rffi.cast(VALUE, args[i])
        i += 1
    state = _enter_status()
    v = rb_call_with_proc(_v(recv), _v(rid),
                          rffi.cast(rffi.INT, argc), argv, _v(proc),
                          rffi.cast(rffi.INT, 1 if kw else 0), state)
    code = _leave_status_code(state)
    ret = rffi.cast(lltype.Signed, v)
    _leave_argv(argv)
    if code == FOREIGN_TAG:
        raise ForeignJump()
    if code != 0:
        _failed_mid(mid)
    return ret


def call_with_block(recv, rid, args, handle, native, native_cref, mid,
                    kw=False):
    """kw: args[-1] is a Hash the callee should see as keywords."""
    argc = len(args)
    if argc > MAX_ARGC:
        raise RubyError(symbols.name_of(mid))
    argv = _enter_argv(argc)
    i = 0
    while i < argc:
        argv[i] = rffi.cast(VALUE, args[i])
        i += 1
    state = _enter_status()
    v = rb_call_with_block(_v(recv), _v(rid),
                           rffi.cast(rffi.INT, argc), argv,
                           rffi.cast(rffi.LONG, handle),
                           rffi.cast(rffi.VOIDP, native),
                           rffi.cast(rffi.VOIDP, native_cref),
                           rffi.cast(rffi.INT, 1 if kw else 0), state)
    code = _leave_status_code(state)
    ret = rffi.cast(lltype.Signed, v)
    _leave_argv(argv)
    if code == FOREIGN_TAG:
        raise ForeignJump()
    if code != 0:
        _failed_mid(mid)
    return ret


def install_block_callback(fn):
    """Plain function, not an llhelper: rffi builds the enter-from-C wrapper."""
    rb_set_block_callback(fn)


def install_trampoline_callback(fn):
    rb_set_trampoline_callback(fn)


def define_method_entry(klass, rid, visibility, native, native_cref):
    """A CRuby method entry over the generic trampoline; returns its def key.
    visibility is 0 public, 1 private, 2 protected, as the shim spells it."""
    state = _enter_status()
    key = rb_define_method_id(_v(klass), _v(rid),
                              rffi.cast(rffi.INT, visibility),
                              rffi.cast(rffi.VOIDP, native),
                              rffi.cast(rffi.VOIDP, native_cref), state)
    failed = _leave_status(state)
    if failed:
        _failed('define_method')
    return rffi.cast(lltype.Signed, key)


def as_signed(v):
    return rffi.cast(lltype.Signed, v)


def as_int(v):
    """An rffi.INT from the shim, widened for RPython arithmetic."""
    return rffi.cast(lltype.Signed, v)


def store_int(p, n):
    p[0] = rffi.cast(rffi.INT, n)


def store_value(p, v):
    p[0] = rffi.cast(VALUE, v)


def read_values(argv, argc):
    """The yielded values out of the shim's machine-stack buffer."""
    n = rffi.cast(lltype.Signed, argc)
    out = [0] * n
    i = 0
    while i < n:
        out[i] = rffi.cast(lltype.Signed, argv[i])
        i += 1
    return out


def read_value_at(argv, i):
    """One argv slot, for a caller that writes straight into Frame locals."""
    return rffi.cast(lltype.Signed, argv[i])


def as_value(n):
    return rffi.cast(VALUE, n)


def call_super_method(m, recv, args, mid, kw=False, proc=0):
    """call_super through the UnboundMethod super_method resolved."""
    argc = len(args)
    if argc > MAX_ARGC:
        raise RubyError(symbols.name_of(mid))
    argv = _enter_argv(argc)
    i = 0
    while i < argc:
        argv[i] = rffi.cast(VALUE, args[i])
        i += 1
    state = _enter_status()
    v = rb_call_super_method(rffi.cast(VALUE, m), rffi.cast(VALUE, recv),
                             rffi.cast(rffi.INT, argc), argv,
                             rffi.cast(rffi.INT, 1 if kw else 0),
                             rffi.cast(VALUE, proc), state)
    failed = _leave_status(state)
    ret = rffi.cast(lltype.Signed, v)
    _leave_argv(argv)
    if failed:
        _failed_mid(mid)
    return ret


def block_sentinel():
    """The self handle procs capture; equality means CRuby did not rebind."""
    return rffi.cast(lltype.Signed, rb_block_sentinel())


def proc_handle(v):
    """The handle a live handle-proc stands for, from the proc itself."""
    return rffi.cast(lltype.Signed, rb_proc_handle(_v(v)))


def proc_new(handle):
    """A Proc whose call re-enters RPyYARV through the block callback."""
    state = _enter_status()
    v = rb_proc_new(rffi.cast(rffi.LONG, handle), state)
    failed = _leave_status(state)
    ret = rffi.cast(lltype.Signed, v)
    if failed:
        _failed('Proc.new')
    return ret


def pop_dead_handle():
    return rffi.cast(lltype.Signed, rb_pop_dead_handle())


def dead_handle_count():
    return rffi.cast(lltype.Signed, rb_dead_handle_count())
