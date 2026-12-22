from rpython.rlib import jit

from rpyyarv import boot
from rpyyarv import debug
from rpyyarv import host_effects
from rpyyarv.error import errinfos
from rpyyarv import threading
from rpyyarv import value
from rpyyarv.rlib import clock_ns, dont_look_inside, gc_mark_state
from rpyyarv.settle import make_settle_returning


class Registry(object):
    def __init__(self):
        self.top = jit.vref_None
        self.literal_slots = []
        self.consts = []
        self.pinned = []
        self.class_count = 0
        self.class_seen = {}
        self.held = []
        self.forever_count = 0
        self.free_slots = []
        self.blocks = None
        self.fibers = None
        self.const_cache = None
        self.bmethods = []


state = Registry()


def register_blocks(blocks):
    state.blocks = blocks


def register_fibers(registry):
    state.fibers = registry


def register_bmethod(w_block):
    capture(w_block)
    state.bmethods.append(w_block)


def capture(w_block):
    while w_block is not None:
        f = w_block.frame
        while f is not None and not f.captured:
            f.captured = True
            f = f.defining_frame
        w_block = w_block.outer


def _perm_add(v, tag):
    if tags.on and value.heap_type(v) == 0:
        debug.note('corpse in %s' % tag)
        return -1
    if len(state.free_slots) > 0:
        slot = state.free_slots.pop()
        boot.perm_root_set(slot, v)
        return slot
    return boot.perm_root_add(v)


def _perm_clear(slot):
    boot.perm_root_set(slot, value.Q_NIL)
    state.free_slots.append(slot)


def add_const_root(v):
    if value.is_immediate(v):
        return -1
    return _perm_add(v, 'const-cache')


def clear_const_root(slot):
    if slot >= 0:
        _perm_clear(slot)


def record_once(iseq, idx, v):
    slot = iseq.once_slots[idx]
    if value.is_immediate(v):
        if slot >= 0:
            _perm_clear(slot)
            iseq.once_slots[idx] = -1
    elif slot >= 0:
        boot.perm_root_set(slot, v)
    else:
        iseq.once_slots[idx] = _perm_add(v, 'once')


def register_class(v):
    if value.is_immediate(v) or v in state.class_seen:
        return
    state.class_seen[v] = None
    if boot.weak_class_p(v):
        boot.weak_class_add(v)
    else:
        state.class_count += 1
        _perm_add(v, 'classes')


def forget_class(v):
    if v in state.class_seen:
        del state.class_seen[v]


def seen_class(v):
    return v in state.class_seen


def register_literals(consts):
    for v in consts:
        if not value.is_immediate(v):
            slot = _perm_add(v, 'consts')
            if slot >= 0:
                state.literal_slots.append(slot)


def register_cache(consts):
    if len(consts) > 0:
        state.consts.append(consts)


def consts_mark():
    return len(state.consts), len(state.literal_slots)


def consts_rollback(mark):
    n, roots = mark
    while len(state.literal_slots) > roots:
        _perm_clear(state.literal_slots.pop())
    while len(state.consts) > n:
        state.consts.pop()


def keepalive(v):
    if not value.is_immediate(v):
        state.pinned.append(v)


def release_load_temporaries():
    state.pinned = []
    boot.unpin_load_trees()


def hold(v):
    state.held.append(v)


def pin_forever(v):
    state.forever_count += 1
    if not value.is_immediate(v):
        _perm_add(v, 'forever')


def release(v):
    held = state.held
    if len(held) > 0 and held[-1] == v:
        held.pop()
        return
    _release_below(v)


def _release_below(v):
    i = len(state.held) - 1
    while i >= 0:
        if state.held[i] == v:
            del state.held[i]
            return
        i -= 1


def push(frame):
    frame.f_backref = state.top
    frame.gc_pushed = True
    ref = jit.virtual_ref(frame)
    state.top = ref
    return ref


def pop(frame, ref):
    state.top = frame.f_backref
    frame.f_backref = jit.vref_None
    frame.gc_pushed = False
    jit.virtual_ref_finish(ref, frame)
    if frame.captured:
        frame.pc = frame.pc


def _captured(frame):
    return frame.captured


settle_returning = make_settle_returning(_captured)


def frames():
    out = []
    f = state.top()
    while f is not None:
        out.append(f)
        f = f.f_backref()
    return out


class _MarkTags(object):

    def __init__(self):
        self.on = False


tags = _MarkTags()


def _mark(v, tag):
    if tags.on and value.heap_type(v) == 0:
        debug.note('corpse in %s' % tag)
        return
    boot.gc_mark_value(v)


def _mark_array(a, tag):
    i = 0
    n = len(a)
    while i < n:
        v = a[i]
        if not value.is_immediate(v):
            _mark(v, tag)
        i += 1


def _mark_frame(f):
    if f.marked_gen == gc_mark_state.generation:
        return
    f.marked_gen = gc_mark_state.generation
    _mark_frame_now(f)


def _mark_frame_now(f):
    _mark_array(f.slots, 'frame-slots')
    s = f.shared
    if s is not None:
        _mark_array(s.values, 'frame-shared')
    if not value.is_immediate(f.self_val):
        _mark(f.self_val, 'frame-self')
    c = f.cref
    if c is None and f.entry is not None:
        c = f.entry.lexical
    while c is not None:
        if not value.is_immediate(c.klass):
            _mark(c.klass, 'frame-cref')
        c = c.outer
    if not value.is_immediate(f.pending_value):
        _mark(f.pending_value, 'frame-pending')
    splat = f.splat_args
    if splat is not None:
        for v in splat:
            if not value.is_immediate(v):
                _mark(v, 'frame-splat')
    _mark_block_procs(f.block)
    _mark_block_procs(f.own_block)
    _mark_block_procs(f.pending_block)


def _mark_block_procs(w_block):
    while w_block is not None:
        if not value.is_immediate(w_block.proc_value):
            _mark(w_block.proc_value, 'block-proc')
        w_block = w_block.outer


def _mark_block_deep(w_block):
    while w_block is not None:
        if not value.is_immediate(w_block.proc_value):
            _mark(w_block.proc_value, 'block-deep-proc')
        f = w_block.frame
        while f is not None:
            _mark_frame(f)
            f = f.defining_frame
        w_block = w_block.outer


@dont_look_inside
def mark_handle(h):
    acquired = threading.enter_callback()
    try:
        _mark_handle(h)
    finally:
        threading.leave_callback(acquired)


def _mark_handle(h):
    b = state.blocks
    if b is None or h < 0 or h >= len(b.table):
        return
    w_block = b.table[h]
    if w_block is None:
        return
    prev = gc_mark_state.marking
    gc_mark_state.generation += 1
    gc_mark_state.marking = True
    try:
        v = b.selves[h]
        if not value.is_immediate(v):
            _mark(v, 'handle-self')
        _mark_block_deep(w_block)
    finally:
        gc_mark_state.marking = prev


def _mark_word(w):
    boot.gc_mark_maybe(w)


gc_mark_state.mark_word = _mark_word


class _MarkCost(object):

    def __init__(self):
        self.walks = 0
        self.ns = 0


mark_cost = _MarkCost()


@dont_look_inside
def mark_roots():
    host_effects.witness.collected()
    acquired = threading.enter_callback()
    started = clock_ns()
    try:
        _mark_roots()
    finally:
        mark_cost.walks += 1
        mark_cost.ns += clock_ns() - started
        threading.leave_callback(acquired)


def _mark_roots():
    prev = gc_mark_state.marking
    gc_mark_state.generation += 1
    gc_mark_state.marking = True
    try:
        _mark_all()
    finally:
        gc_mark_state.marking = prev


def _mark_all():
    pinned = state.pinned
    k = 0
    while k < len(pinned):
        v = pinned[k]
        if not value.is_immediate(v):
            _mark(v, 'pinned')
        k += 1
    held = state.held
    k = 0
    while k < len(held):
        v = held[k]
        if not value.is_immediate(v):
            _mark(v, 'held')
        k += 1
    errs = errinfos.stack
    k = 0
    while k < len(errs):
        v = errs[k]
        if not value.is_immediate(v):
            _mark(v, 'errinfo')
        k += 1
    bmethods = state.bmethods
    i = 0
    while i < len(bmethods):
        _mark_block_deep(bmethods[i])
        i += 1
    _mark_chain(state.top)


def _mark_chain(ref):
    f = ref()
    while f is not None:
        _mark_frame(f)
        f = f.f_backref()


def mark_suspended(ref):
    prev = gc_mark_state.marking
    gc_mark_state.generation += 1
    gc_mark_state.marking = True
    try:
        _mark_chain(ref)
    finally:
        gc_mark_state.marking = prev


def root_inventory():
    pools = 0
    i = 0
    while i < len(state.consts):
        pools += len(state.consts[i])
        i += 1
    cached = 0
    if state.const_cache is not None:
        cached = len(state.const_cache.entries) - state.const_cache.dead
    return ('classes %d, literal roots %d, once caches %d (%d values), pinned %d, held %d, '
            'forever %d, bmethods %d, const cache %d, weak classes %d'
            % (state.class_count, len(state.literal_slots), len(state.consts), pools,
               len(state.pinned), len(state.held), state.forever_count,
               len(state.bmethods), cached,
               len(state.class_seen) - state.class_count))


jit.register_gc_mark_hook(mark_roots)
jit.register_gc_mark_hook(mark_handle)


def install():
    boot.set_mark_hook(mark_roots)
    boot.set_handle_mark(mark_handle)
