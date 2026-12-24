from rpython.rlib import jit

from rpyyarv import boot
from rpyyarv.block import BlockBreak
from rpyyarv import debug
from rpyyarv import host_effects
from rpyyarv.error import errinfos
from rpyyarv import threading
from rpyyarv import value
from rpyyarv.rlib import clock_ns, dont_look_inside, gc_mark_state, specialize, unroll_safe
from rpyyarv.settle import make_settle_returning
from rpyyarv.settled_walk import WalkClock, make_settled_walk


class Registry(object):
    def __init__(self):
        self.top = jit.vref_None
        self.stack = 0
        self.last_stack = 0
        self.literal_slots = []
        self.consts = []
        self.pinned = []
        self.class_count = 0
        self.class_seen = {}
        self.held = []
        self.forever_count = 0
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


def add_const_root(v):
    if value.is_immediate(v):
        return -1
    return boot.perm_root_add(v)


def clear_const_root(slot):
    if slot >= 0:
        boot.perm_root_clear(slot)


def record_once(iseq, idx, v):
    slot = iseq.once_slots[idx]
    clear_const_root(slot)
    iseq.once_slots[idx] = add_const_root(v)


def register_class(v):
    if value.is_immediate(v) or v in state.class_seen:
        return
    state.class_seen[v] = None
    if boot.weak_class_p(v):
        boot.weak_class_add(v)
    else:
        state.class_count += 1
        boot.perm_root_add(v)


def forget_class(v):
    if v in state.class_seen:
        del state.class_seen[v]


def seen_class(v):
    return v in state.class_seen


def register_literals(consts):
    for v in consts:
        slot = add_const_root(v)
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
        boot.perm_root_clear(state.literal_slots.pop())
    while len(state.consts) > n:
        state.consts.pop()


def keepalive(v):
    if not value.is_immediate(v):
        state.pinned.append(v)


def release_load_temporaries():
    state.pinned = []
    boot.unpin_load_trees()


class held(object):
    def __init__(self, v):
        self.v = v

    def __enter__(self):
        if self.v != 0:
            state.held.append(self.v)

    def __exit__(self, *args):
        if self.v != 0:
            _release(self.v)


class held_all(object):
    def __init__(self, words):
        self.words = words

    @unroll_safe
    def __enter__(self):
        for v in self.words:
            state.held.append(v)

    @unroll_safe
    def __exit__(self, *args):
        i = len(self.words) - 1
        while i >= 0:
            _release(self.words[i])
            i -= 1


def pin_forever(v):
    state.forever_count += 1
    add_const_root(v)


def _release(v):
    words = state.held
    if len(words) > 0 and words[-1] == v:
        words.pop()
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


def open_stack():
    state.last_stack += 1
    state.stack = state.last_stack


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
    if value.is_immediate(v):
        return True
    if tags.on and value.heap_type(v) == 0:
        debug.note('corpse in %s' % tag)
        return False
    return boot.gc_mark_value(v)


@specialize.arg(1)
def _mark_words(words, tag):
    i = 0
    n = len(words)
    while i < n:
        _mark(words[i], tag)
        i += 1


def _mark_frame_fixed(f):
    old = _mark(f.self_val, 'frame-self')
    c = f.cref
    if c is None and f.entry is not None:
        c = f.entry.lexical
    while c is not None:
        if not _mark(c.klass, 'frame-cref'):
            old = False
        c = c.outer
    return old


def _mark_frame_mutable(f):
    _mark_words(f.slots, 'frame-slots')
    s = f.shared
    if s is not None:
        _mark_words(s.values, 'frame-shared')
    if f.splat_args is not None:
        _mark_words(f.splat_args, 'frame-splat')
    _mark_block_proc(f.block)
    _mark_block_proc(f.own_block)
    pending = f.pending
    if pending is not None:
        _mark(pending.value, 'frame-pending')
        if isinstance(pending, BlockBreak):
            _mark_block_proc(pending.w_block)


def _mark_block_proc(w_block):
    if w_block is not None:
        _mark(w_block.proc_value, 'block-proc')


def _enclosing_frame(f):
    w_block = f.block
    if f.defining_frame is None and w_block is not None \
            and w_block.proc_value == 0:
        return w_block.frame
    return f.defining_frame


walk_clock = WalkClock()


_open_walk, _mark_frame = make_settled_walk(
    gc_mark_state, walk_clock, boot.atomic_mark_epoch, _mark_frame_fixed,
    _mark_frame_mutable, _enclosing_frame)


def _mark_block(w_block):
    _mark_block_proc(w_block)
    _mark_frame(w_block.frame)


@specialize.arg(0)
def _run_walk(walk, arg):
    acquired = threading.enter_callback()
    prev = gc_mark_state.marking
    _open_walk()
    gc_mark_state.marking = True
    try:
        walk(arg)
    finally:
        gc_mark_state.marking = prev
        threading.leave_callback(acquired)


@dont_look_inside
def mark_handle(h):
    _run_walk(_mark_handle, h)


def _mark_handle(h):
    b = state.blocks
    w_block = b.get(h) if b is not None else None
    if w_block is not None:
        _mark(b.word(h), 'handle-self')
        _mark_block(w_block)


def _mark_word(w):
    if not value.is_immediate(w):
        boot.gc_mark_maybe(w)


gc_mark_state.mark_word = _mark_word


class _MarkCost(object):

    def __init__(self):
        self.walks = 0
        self.ns = 0


mark_cost = _MarkCost()


@dont_look_inside
def mark_roots():
    host_effects.witness.note(host_effects.COLLECTIONS)
    _run_walk(_mark_roots, state)


def _mark_roots(roots):
    started = clock_ns()
    _mark_words(roots.pinned, 'pinned')
    _mark_words(roots.held, 'held')
    _mark_words(errinfos.stack, 'errinfo')
    i = 0
    while i < len(roots.bmethods):
        _mark_block(roots.bmethods[i])
        i += 1
    _mark_chain(roots.top)
    mark_cost.walks += 1
    mark_cost.ns += clock_ns() - started


def _mark_chain(ref):
    f = ref()
    while f is not None:
        _mark_frame(f)
        f = f.f_backref()


def mark_suspended(ref):
    _run_walk(_mark_chain, ref)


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
            'forever %d, bmethods %d, const cache %d, weak classes %d, '
            'perm roots %d barriered %d unbarriered'
            % (state.class_count, len(state.literal_slots), len(state.consts), pools,
               len(state.pinned), len(state.held), state.forever_count,
               len(state.bmethods), cached,
               len(state.class_seen) - state.class_count,
               boot.perm_root_count(0), boot.perm_root_count(1)))


jit.register_gc_mark_hook(mark_roots)
jit.register_gc_mark_hook(mark_handle)


def install():
    boot.set_mark_hook(mark_roots)
    boot.set_handle_mark(mark_handle)
