from rpython.rlib.jit import (
    JitDriver, elidable, gc_mark_state, promote, unroll_safe,
    dont_look_inside, hint, isconstant, not_in_trace, set_user_param,
    we_are_jitted)
from rpython.rlib.objectmodel import (always_inline, compute_identity_hash,
                                      move_to_end, newlist_hint,
                                      specialize)
from rpython.rlib.unroll import unrolling_iterable
from rpython.rlib.longlong2float import float2longlong, longlong2float
from rpython.rlib.rarithmetic import LONG_BIT, intmask, ovfcheck, r_uint
from rpython.rlib.rfloat import INFINITY, NAN
from rpython.rlib.rstackovf import StackOverflow, check_stack_overflow
from rpython.rlib import rgc, rstack
from rpython.rlib.rgc import no_host_collect
from rpython.rlib.rtime import time as _clock
from rpython.rtyper.annlowlevel import cast_instance_to_gcref
from rpython.rtyper.lltypesystem import llmemory, lltype, rffi
from rpython.rtyper.lltypesystem.lloperation import llop

NULL_GCREF = lltype.nullptr(llmemory.GCREF.TO)


def as_gcref(obj):
    return cast_instance_to_gcref(obj)


def set_stack_length(nbytes):
    cur = rstack._stack_get_length()
    if cur > 0 and nbytes > cur:
        rstack._stack_set_length_fraction(float(nbytes) / float(cur))
    return rstack._stack_get_length()


def on_foreign_stack():
    current = llop.stack_current(lltype.Signed)
    return r_uint(rstack._stack_get_end() - current) \
        > r_uint(rstack._stack_get_length())


def unchecked_stack_start():
    rstack._stack_criticalcode_start()


def unchecked_stack_stop():
    rstack._stack_criticalcode_stop()


_HEADERP = lltype.Ptr(lltype.Array(rffi.LONG, hints={
    'nolength': True, 'cache_raw_reads': True}))


def header_word(addr, index):
    return rffi.cast(lltype.Signed, rffi.cast(_HEADERP, addr)[index])


_HEADER_HALFP = lltype.Ptr(lltype.Array(rffi.UINT, hints={
    'nolength': True, 'cache_raw_reads': True}))


def header_half(addr, index):
    return rffi.cast(lltype.Signed,
                     rffi.cast(_HEADER_HALFP, addr)[index])


_WORDP = rffi.CArrayPtr(rffi.LONG)
_HALFP = rffi.CArrayPtr(rffi.UINT)
_SHORTP = rffi.CArrayPtr(rffi.SHORT)


def raw_word(addr, index):
    return rffi.cast(lltype.Signed, rffi.cast(_WORDP, addr)[index])


def set_raw_word(addr, index, v):
    rffi.cast(_WORDP, addr)[index] = rffi.cast(rffi.LONG, v)


def set_raw_half(addr, index, v):
    rffi.cast(_HALFP, addr)[index] = rffi.cast(rffi.UINT, v)


def raw_counters(count):
    return lltype.malloc(rffi.CArray(lltype.Signed), count, flavor='raw',
                         zero=True, immortal=True)


def raw_short(addr, index):
    return rffi.cast(lltype.Signed, rffi.cast(_SHORTP, addr)[index])


def bits2float(w):
    return longlong2float(rffi.cast(rffi.LONGLONG, w))


def float2bits(f):
    return rffi.cast(lltype.Signed, float2longlong(f))


def clock_ns():
    return int(_clock() * 1000000000.0)


def rpython_heap_bytes():
    return rgc.get_stats(rgc.TOTAL_MEMORY)


def rpython_gc_collect():
    rgc.collect()
