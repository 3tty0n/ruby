from rpython.rlib import jit
from rpython.rlib import rgc
from rpython.rlib import rstack
from rpython.rlib._stacklet_shadowstack import (STACKLET, alloc_stacklet,
                                                lambda_customtrace)
from rpython.rtyper.lltypesystem import llmemory, lltype, rffi
from rpython.rtyper.lltypesystem.lloperation import llop

from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import requires
from rpyyarv import rubycall
from rpyyarv import threading
from rpyyarv.rlib import (raw_word, set_raw_word, unchecked_stack_start,
                          unchecked_stack_stop)

SIZEADDR = llmemory.sizeof(llmemory.Address)


class _Anchors(object):

    def __init__(self):
        self.end_adr = 0
        self.length_adr = 0
        self.main_end = 0
        self.main_length = 0


anchors = _Anchors()


def _anchor_stack(base, size):
    if anchors.end_adr == 0:
        return
    if base == 0:
        set_raw_word(anchors.end_adr, 0, anchors.main_end)
        set_raw_word(anchors.length_adr, 0, anchors.main_length)
    else:
        set_raw_word(anchors.end_adr, 0, base + size)
        set_raw_word(anchors.length_adr, 0, size - (size >> 2))


class FiberState(object):

    def __init__(self):
        self.ss = alloc_stacklet()
        self.cap = 0
        self.dead = False
        self.top = jit.vref_None
        self.stack = 0
        self.status_depth = boot.SHIM_DEPTH
        self.argv_depth = boot.SHIM_DEPTH
        self.foreign_depth = 0
        self.files = []
        self.relative = ''


class _Registry(object):
    def __init__(self):
        self.states = {}
        self.dead = 0


registry = _Registry()


def _reap():
    if registry.dead == 0:
        return
    registry.dead = 0
    for key in registry.states.keys():
        if registry.states[key].dead:
            del registry.states[key]


def _state_for(key):
    if key in registry.states:
        st = registry.states[key]
        if not st.dead:
            return st
        _reap()
    st = FiberState()
    registry.states[key] = st
    return st


def _save(st):
    st.top = gcroots.state.top
    st.stack = gcroots.state.stack
    st.status_depth, st.argv_depth = boot.nesting_depths()
    st.foreign_depth = boot.foreign_depth()
    st.files = requires.files.stack
    st.relative = rubycall.relative.path


def _restore(st):
    gcroots.state.top = st.top
    gcroots.state.stack = st.stack
    st.top = jit.vref_None
    boot.set_nesting_depths(st.status_depth, st.argv_depth)
    boot.set_foreign_depth(st.foreign_depth)
    requires.files.stack = st.files
    rubycall.relative.path = st.relative
    if st.foreign_depth > 0:
        unchecked_stack_start()
    else:
        unchecked_stack_stop()


def park(key):
    st = _state_for(key)
    _save(st)
    top = llop.gc_adr_of_root_stack_top(llmemory.Address).address[0]
    base = llop.gc_adr_of_root_stack_base(llmemory.Address).address[0]
    length = top - base
    buf = st.ss.s_sscopy
    if length > st.cap or not buf:
        st.ss.s_sscopy = llmemory.NULL
        if buf:
            llmemory.raw_free(buf)
        st.cap = 0
        buf = llmemory.raw_malloc(SIZEADDR + length)
        if not buf:
            return lltype.nullptr(rffi.VOIDP.TO)
        st.cap = length
    buf.signed[0] = 0
    st.ss.s_sscopy = buf
    llop.gc_writebarrier(lltype.Void, llmemory.cast_ptr_to_adr(st.ss))
    llop.gc_modified_shadowstack(lltype.Void)
    return rffi.cast(rffi.VOIDP, buf)


def unpark(key, stack_base, stack_size):
    _anchor_stack(stack_base, stack_size)
    if key not in registry.states:
        return lltype.nullptr(rffi.VOIDP.TO)
    st = registry.states[key]
    _restore(st)
    llop.gc_modified_shadowstack(lltype.Void)
    return rffi.cast(rffi.VOIDP, st.ss.s_sscopy)


def born(key, stack_base, stack_size):
    _anchor_stack(stack_base, stack_size)
    _reap()
    st = _state_for(key)
    st.top = jit.vref_None
    st.status_depth = boot.SHIM_DEPTH
    st.argv_depth = boot.SHIM_DEPTH
    st.foreign_depth = 0
    st.files = []
    st.relative = ''
    _restore(st)
    gcroots.open_stack()
    llop.gc_modified_shadowstack(lltype.Void)


def died(key):
    if key not in registry.states:
        return
    st = registry.states[key]
    if st.dead:
        return
    st.dead = True
    st.top = jit.vref_None
    registry.dead += 1


def mark(key):
    st = registry.states.get(key, None)
    if st is not None:
        gcroots.mark_suspended(st)


install_park = boot.fiber_park(park)
install_unpark = boot.fiber_unpark(unpark)
install_born = boot.fiber_born(born)
install_died = boot.fiber_died(died)
install_mark = boot.fiber_mark(mark, threading.attached)


def install():
    gcroots.register_fibers(registry)
    rgc.register_custom_trace_hook(STACKLET, lambda_customtrace)
    anchors.end_adr = rstack._stack_get_end_adr()
    anchors.length_adr = rstack._stack_get_length_adr()
    if raw_word(anchors.end_adr, 0) == 0:
        rstack._stack_too_big_slowpath(llop.stack_current(lltype.Signed))
    anchors.main_end = raw_word(anchors.end_adr, 0)
    anchors.main_length = raw_word(anchors.length_adr, 0)
    base_slot = rffi.cast(rffi.VOIDPP,
                          llop.gc_adr_of_root_stack_base(llmemory.Address))
    top_slot = rffi.cast(rffi.VOIDPP,
                         llop.gc_adr_of_root_stack_top(llmemory.Address))
    install_park()
    install_unpark()
    install_born()
    install_died()
    install_mark()
    boot.install_fibers(base_slot, top_slot)
