"""proc.c + vm_method.c: Proc, blocks, and the C trampoline."""
from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv import symbols
from rpyyarv.rlib import always_inline
from rpyyarv.boot._core import (_ext, _v, VALUE, VALUEP, INTP, MAX_ARGC,
                                BLOCK_HOOK, TRAMP_HOOK, _enter_status,
                                _leave_status,
                                _current_nesting,
                                _leave_status_code_at,
                                _enter_status_at,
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


# flags: boot_shim.h RPYYARV_CALL_{PUBLIC,KW,BLOCKING}.
CALL_PUBLIC, CALL_KW, CALL_BLOCKING = 1, 2, 4
rb_funcallv_id = _ext('rpyyarv_funcallv_id',
                      [VALUE, VALUE, rffi.INT, VALUEP, rffi.INT, INTP], VALUE,
                      reenters=True)


rb_funcall3_id = _ext('rpyyarv_funcall3_id',
                      [VALUE, VALUE, rffi.INT, VALUE, VALUE, VALUE, rffi.INT,
                       INTP], VALUE, reenters=True)

rb_call_entry3 = _ext('rpyyarv_call_entry3',
                      [VALUE, VALUE, VALUE, VALUE, rffi.INT, VALUE, VALUE,
                       VALUE, rffi.INT, INTP], VALUE, reenters=True)

rb_call_entryv = _ext('rpyyarv_call_entryv',
                      [VALUE, VALUE, VALUE, VALUE, rffi.INT, VALUEP, rffi.INT,
                       INTP], VALUE, reenters=True)

rb_set_block_callback = _ext('rpyyarv_set_block_callback', [BLOCK_HOOK],
                             lltype.Void, reenters=False)


rb_call_with_block = _ext('rpyyarv_call_with_block',
                          [VALUE, VALUE, rffi.INT, VALUEP, rffi.LONG,
                           rffi.VOIDP, rffi.VOIDP, rffi.INT, VALUE, VALUE,
                           INTP], VALUE,
                          reenters=True)


rb_call_with_proc = _ext('rpyyarv_call_with_proc',
                         [VALUE, VALUE, rffi.INT, VALUEP, VALUE,
                          rffi.INT, INTP], VALUE, reenters=True)


rb_scoped_call = _ext('rpyyarv_scoped_call',
                      [VALUE, VALUE, VALUE, VALUE, rffi.VOIDP, rffi.INT,
                       VALUEP, VALUE, rffi.INT, INTP], VALUE, reenters=True)

# boot_shim.h RPYYARV_SCOPED_*.
SCOPED_KW, SCOPED_FCALL, SCOPED_UNDER_CREF = 1, 2, 4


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


def _pack(nesting, args):
    """Borrow scratch space until the matching status is consumed.
    The shim copies these unscanned words before it can re-enter Ruby.
    """
    argv = _enter_argv_at(nesting, len(args))
    i = 0
    while i < len(args):
        argv[i] = _v(args[i])
        i += 1
    return argv


def _begin_call(nesting, args, mid):
    if len(args) > MAX_ARGC:
        raise RubyError(symbols.name_of(mid))
    return _pack(nesting, args)


@always_inline
def _finish_call(nesting, argv, state, result, mid):
    # Release both cells before translating a host exit into an exception.
    code = _leave_status_code_at(nesting, state)
    if argv:
        _leave_argv_at(nesting, argv)
    if code == FOREIGN_TAG:
        raise ForeignJump()
    if code != 0:
        _failed_mid(mid)
    return rffi.cast(lltype.Signed, result)


def yield_values(args, kw):
    """Yield has its own exit protocol, but shares the nested scratch pools."""
    argc = len(args)
    if argc > MAX_ARGC:
        raise RubyError('yield')
    nesting = _current_nesting()
    argv = _pack(nesting, args)
    st = _enter_status_at(nesting)
    v = rb_yield_values(rffi.cast(rffi.INT, argc), argv,
                        rffi.cast(rffi.INT, 1 if kw else 0), st)
    state = _leave_status_code_at(nesting, st)
    _leave_argv_at(nesting, argv)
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


def _call_flags(public_only, blocking, kw):
    flags = CALL_PUBLIC if public_only else 0
    if blocking:
        flags |= CALL_BLOCKING
    if kw:
        flags |= CALL_KW
    return flags


def funcallv(recv, rid, args, mid, public_only=False, blocking=False, kw=False):
    """Select the ABI after splat expansion and keyword packing."""
    argc = len(args)
    if kw and argc == 0:
        raise RubyError(symbols.name_of(mid))
    if argc <= 3:
        return funcalln(recv, rid, args[0] if argc else 0,
                        args[1] if argc > 1 else 0, args[2] if argc > 2 else 0,
                        argc, mid, public_only, blocking, kw)
    flags = _call_flags(public_only, blocking, kw)
    nesting = _current_nesting()
    argv = _begin_call(nesting, args, mid)
    state = _enter_status_at(nesting)
    v = rb_funcallv_id(_v(recv), _v(rid), rffi.cast(rffi.INT, argc), argv,
                       rffi.cast(rffi.INT, flags), state)
    return _finish_call(nesting, argv, state, v, mid)


def funcalln(recv, rid, a0, a1, a2, argc, mid, public_only=False,
             blocking=False, kw=False):
    """Pass up to three words without borrowing an argument buffer."""
    assert 0 <= argc <= 3
    flags = _call_flags(public_only, blocking, kw)
    nesting = _current_nesting()
    state = _enter_status_at(nesting)
    v = rb_funcall3_id(_v(recv), _v(rid), rffi.cast(rffi.INT, argc),
                       _v(a0), _v(a1), _v(a2), rffi.cast(rffi.INT, flags), state)
    return _finish_call(nesting, lltype.nullptr(VALUEP.TO), state, v, mid)


def callee_flags(explicit, kw):
    """An explicit receiver refuses a private callee; kw as for funcallv."""
    return _call_flags(explicit, False, kw)


@always_inline
def call_entryn(recv, rid, klass, cme, a0, a1, a2, argc, mid, flags):
    """funcalln into the method entry klass resolved rid to: the host skips
    its lookup, and redoes the generic send if klass or cme went stale."""
    assert 0 <= argc <= 3
    nesting = _current_nesting()
    state = _enter_status_at(nesting)
    v = rb_call_entry3(_v(recv), _v(rid), _v(klass), _v(cme),
                       rffi.cast(rffi.INT, argc), _v(a0), _v(a1), _v(a2),
                       rffi.cast(rffi.INT, flags), state)
    return _finish_call(nesting, lltype.nullptr(VALUEP.TO), state, v, mid)


def call_entryv(recv, rid, klass, cme, args, mid, flags):
    """call_entryn for an argument list; with CALL_KW args[-1] is keywords."""
    if (flags & CALL_KW) and len(args) == 0:
        raise RubyError(symbols.name_of(mid))
    nesting = _current_nesting()
    argv = _begin_call(nesting, args, mid)
    state = _enter_status_at(nesting)
    v = rb_call_entryv(_v(recv), _v(rid), _v(klass), _v(cme),
                       rffi.cast(rffi.INT, len(args)), argv,
                       rffi.cast(rffi.INT, flags), state)
    return _finish_call(nesting, argv, state, v, mid)


def call_with_proc(recv, rid, args, proc, mid, kw=False):
    """CRuby runs the Proc itself, so its cref and break/return stay CRuby's."""
    argc = len(args)
    nesting = _current_nesting()
    argv = _begin_call(nesting, args, mid)
    state = _enter_status_at(nesting)
    v = rb_call_with_proc(_v(recv), _v(rid),
                          rffi.cast(rffi.INT, argc), argv, _v(proc),
                          rffi.cast(rffi.INT, 1 if kw else 0), state)
    return _finish_call(nesting, argv, state, v, mid)


def scoped_call(self_v, recv, rid, refs, cref, args, proc, mid, flags):
    """A send under a refinement scope: resolved under refs (a refinements
    Hash), or with SCOPED_UNDER_CREF from under a frame whose cref is cref."""
    argc = len(args)
    nesting = _current_nesting()
    argv = _begin_call(nesting, args, mid)
    state = _enter_status_at(nesting)
    v = rb_scoped_call(_v(self_v), _v(recv), _v(rid), _v(refs),
                       rffi.cast(rffi.VOIDP, cref), rffi.cast(rffi.INT, argc),
                       argv, _v(proc), rffi.cast(rffi.INT, flags), state)
    return _finish_call(nesting, argv, state, v, mid)


def call_with_block(recv, rid, args, handle, native, native_cref, mid,
                    kw=False, klass=0, cme=0):
    """kw: args[-1] is a Hash the callee should see as keywords. klass and
    cme: the send entry to enter in place of rb_call's lookup, or 0."""
    argc = len(args)
    nesting = _current_nesting()
    argv = _begin_call(nesting, args, mid)
    state = _enter_status_at(nesting)
    v = rb_call_with_block(_v(recv), _v(rid),
                           rffi.cast(rffi.INT, argc), argv,
                           rffi.cast(rffi.LONG, handle),
                           rffi.cast(rffi.VOIDP, native),
                           rffi.cast(rffi.VOIDP, native_cref),
                           rffi.cast(rffi.INT, 1 if kw else 0),
                           _v(klass), _v(cme), state)
    return _finish_call(nesting, argv, state, v, mid)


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
    nesting = _current_nesting()
    argv = _begin_call(nesting, args, mid)
    state = _enter_status_at(nesting)
    v = rb_call_super_method(rffi.cast(VALUE, m), rffi.cast(VALUE, recv),
                             rffi.cast(rffi.INT, argc), argv,
                             rffi.cast(rffi.INT, 1 if kw else 0),
                             rffi.cast(VALUE, proc), state)
    return _finish_call(nesting, argv, state, v, mid)


rb_call_super_entry = _ext('rpyyarv_call_super_entry',
                           [VALUE, VALUE, VALUE, VALUE, rffi.INT, VALUEP,
                            rffi.INT, VALUE, INTP], VALUE, reenters=True)


def call_super_entry(recv, rid, klass, cme, args, mid, kw=False, proc=0):
    """super onto the entry super_entry resolved; Qundef when it went
    stale, having done nothing."""
    argc = len(args)
    nesting = _current_nesting()
    argv = _begin_call(nesting, args, mid)
    state = _enter_status_at(nesting)
    v = rb_call_super_entry(_v(recv), _v(rid), _v(klass), _v(cme),
                            rffi.cast(rffi.INT, argc), argv,
                            rffi.cast(rffi.INT, 1 if kw else 0),
                            rffi.cast(VALUE, proc), state)
    return _finish_call(nesting, argv, state, v, mid)


rb_call_super_lent = _ext('rpyyarv_call_super_lent',
                          [VALUE, VALUE, VALUE, VALUE, VALUE, rffi.INT, VALUEP,
                           rffi.INT, rffi.LONG, INTP], VALUE, reenters=True)


def call_super_lent(recv, rid, klass, cme, m, args, mid, kw, handle):
    """super with the block lent as a handle Proc: the entry (klass, cme)
    when fresh, else bind_call through m. Qundef when neither applies,
    having called nothing."""
    argc = len(args)
    nesting = _current_nesting()
    argv = _begin_call(nesting, args, mid)
    state = _enter_status_at(nesting)
    v = rb_call_super_lent(_v(recv), _v(rid), _v(klass), _v(cme), _v(m),
                           rffi.cast(rffi.INT, argc), argv,
                           rffi.cast(rffi.INT, 1 if kw else 0),
                           rffi.cast(rffi.LONG, handle), state)
    return _finish_call(nesting, argv, state, v, mid)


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
