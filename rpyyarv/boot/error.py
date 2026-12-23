from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot._core import (_ext, _v, VALUE, INTP, _enter_status,
                                _leave_status, _failed, rb_swap_errinfo)
from rpyyarv.boot._shim import shim


cleanup_with_error = shim('cleanup_with_error', 'VALUE v', 'int', '''
    rb_set_errinfo(v);
    return ruby_cleanup(6);''', raises=False)

refuse_rescue_pattern = shim('refuse_rescue_pattern', '', 'void', '''
    rb_raise(rb_eTypeError, "class or module required for rescue clause");''',
    protect='rescue')

refuse_super = shim('refuse_super', '', 'VALUE', '''
    rb_raise(rb_eNoMethodError, "super called outside of method");''',
    protect='super')


rb_arity_error = _ext('rpyyarv_arity_error',
                      [rffi.INT, rffi.INT, rffi.INT, INTP], VALUE,
                      reenters=True)


rb_keyword_error = _ext('rpyyarv_keyword_error',
                        [rffi.CCHARP, VALUE, INTP], VALUE, reenters=True)


rb_local_jump_error = _ext('rpyyarv_local_jump_error',
                           [rffi.CCHARP, VALUE, rffi.INT, INTP], VALUE,
                           reenters=True)


def swap_errinfo(v):
    return rffi.cast(lltype.Signed, rb_swap_errinfo(_v(v)))


def keyword_error(kind, keys):
    state = _enter_status()
    with rffi.scoped_str2charp(kind) as c_kind:
        v = rb_keyword_error(c_kind, _v(keys), state)
    failed = _leave_status(state)
    ret = rffi.cast(lltype.Signed, v)
    if failed:
        _failed('ArgumentError')
    return ret


def arity_error(given, min_argc, max_argc):
    state = _enter_status()
    v = rb_arity_error(rffi.cast(rffi.INT, given),
                       rffi.cast(rffi.INT, min_argc),
                       rffi.cast(rffi.INT, max_argc), state)
    failed = _leave_status(state)
    ret = rffi.cast(lltype.Signed, v)
    if failed:
        _failed('ArgumentError')
    return ret


def local_jump_error(mesg, val, reason):
    state = _enter_status()
    with rffi.scoped_str2charp(mesg) as c_mesg:
        v = rb_local_jump_error(c_mesg, _v(val),
                                rffi.cast(rffi.INT, reason), state)
    failed = _leave_status(state)
    ret = rffi.cast(lltype.Signed, v)
    if failed:
        _failed('LocalJumpError')
    return ret
