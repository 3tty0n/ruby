"""RPython objects CRuby's stack scan misses, for the shim's mark hook."""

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
        self.top = jit.vref_None    # vref of the innermost live Frame
        self.literals = []      # non-immediate roots from immutable pools
        self.consts = []        # mutable once caches
        self.pinned = []        # VALUEs built during load, before their pool
        self.classes = []       # classes RPyYARV defined, keys of the registry
        # The same as a set, with the singleton classes the shim holds weakly.
        self.class_seen = {}
        self.held = []          # exception VALUEs parked outside any frame
        self.forever = []       # VALUEs rooted for the life of the process
        self.blocks = None      # interp's handle table, once it exists
        self.fibers = None      # fibers' registry, once it exists
        self.const_cache = None # dispatch.consts, whose entries hold VALUEs
        # ponytail: leaks redefined blocks, bounded by define_method count.
        self.bmethods = []


state = Registry()


def register_blocks(blocks):
    """Handle-reachable blocks: nothing else keeps their locals marked."""
    state.blocks = blocks


def register_fibers(registry):
    """fibers.registry, for R1 stats: gcroots must not import fibers."""
    state.fibers = registry


def register_bmethod(w_block):
    """A define_method body, kept alive for the life of the process."""
    capture(w_block)
    state.bmethods.append(w_block)


def capture(w_block):
    """Flag every frame _mark_block_deep will walk from w_block's handle."""
    while w_block is not None:
        f = w_block.frame
        while f is not None and not f.captured:
            f.captured = True
            f = f.defining_frame
        w_block = w_block.outer


def register_class(v):
    """Deduplicated; a singleton class of a plain object is held weakly."""
    if value.is_immediate(v) or v in state.class_seen:
        return
    state.class_seen[v] = None
    if boot.weak_class_p(v):
        boot.weak_class_add(v)
    else:
        state.classes.append(v)


def forget_class(v):
    if v in state.class_seen:
        del state.class_seen[v]


def seen_class(v):
    """True once a cache fill or a def has named this class."""
    return v in state.class_seen


def register_literals(consts):
    # Pool slots never change. Flatten only the references CRuby must pin.
    for v in consts:
        if not value.is_immediate(v):
            state.literals.append(v)


def register_cache(consts):
    if len(consts) > 0:
        state.consts.append(consts)


def consts_mark():
    """Where a file's pools start, so a delegated file can drop its own."""
    return len(state.consts), len(state.literals)


def consts_rollback(mark):
    """A delegated file leaves no live ISeq: its pools are dead weight."""
    n, roots = mark
    while len(state.literals) > roots:
        state.literals.pop()
    while len(state.consts) > n:
        state.consts.pop()


def keepalive(v):
    if not value.is_immediate(v):
        state.pinned.append(v)


def release_load_temporaries():
    state.pinned = []
    boot.unpin_load_trees()


def hold(v):
    """Keep a VALUE reachable while no frame covers it."""
    state.held.append(v)


def pin_forever(v):
    """A root with no scope; held is a stack that release() searches."""
    state.forever.append(v)


def release(v):
    # Loop-free top hit, so a trace pairs it with hold() inline.
    held = state.held
    if len(held) > 0 and held[-1] == v:
        held.pop()
        return
    _release_below(v)


def _release_below(v):
    # Backwards: hold/release nest, so the match is at or near the top.
    i = len(state.held) - 1
    while i >= 0:
        if state.held[i] == v:
            del state.held[i]
            return
        i -= 1


def push(frame):
    """PyPy's topframeref: a flush escapes one vref, the Frames stay virtual."""
    frame.f_backref = state.top
    ref = jit.virtual_ref(frame)
    state.top = ref
    return ref


def pop(frame, ref):
    state.top = frame.f_backref
    # A Proc's defining frame must not keep its callers alive.
    frame.f_backref = jit.vref_None
    jit.virtual_ref_finish(ref, frame)
    if frame.captured:
        # A compiled run leaves vable_token on its finished jitframe, and a
        # mark-time read walks every word of it (pypy-patches/0002): dead
        # spills, and slots never written this run that hold old nursery
        # words, rooted while the Proc lives. A plain access forces the
        # fields back from the resume data and clears the token.
        frame.pc = frame.pc


def _captured(frame):
    return frame.captured


# The last access to a frame that returns: a captured one is written back
# in the trace (settle.py), so pop() finds no token left to force. Without
# it, compiled code that returns from its own portal frame leaves
# vable_token on the finished jitframe (pyjitpl store_token_in_vable), and
# pop() forces the frame out of the resume data on every return.
settle_returning = make_settle_returning(_captured)


def frames():
    """The live Frames, innermost first; forces any still-virtual one."""
    out = []
    f = state.top()
    while f is not None:
        out.append(f)
        f = f.f_backref()
    return out


class _MarkTags(object):
    """RPYYARV_MARK_TAG=1: name the root set a swept slot came from."""

    def __init__(self):
        self.on = False


tags = _MarkTags()


def _mark(v, tag):
    """A swept slot is reported and skipped, not handed to rb_gc_mark."""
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
    # Its lexical classes: a weakly held singleton must outlive the frame.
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
    """Frames are marked elsewhere; only the Proc it carries is left."""
    while w_block is not None:
        if not value.is_immediate(w_block.proc_value):
            _mark(w_block.proc_value, 'block-proc')
        w_block = w_block.outer


def _mark_block_deep(w_block):
    """Undeduplicated: an incremental remark must see stores since pass 1."""
    while w_block is not None:
        # An ISEQ block's memoised Proc too: a dup may be what keeps us alive.
        if not value.is_immediate(w_block.proc_value):
            _mark(w_block.proc_value, 'block-deep-proc')
        f = w_block.frame
        while f is not None:
            _mark_frame_now(f)
            f = f.defining_frame
        w_block = w_block.outer


@dont_look_inside
def mark_handle(h):
    """One handle's env, alive exactly as long as its owner Proc."""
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


# Import time: force_now walks jitframe words (virtualizable.py, 0003).
gc_mark_state.mark_word = _mark_word


class _MarkCost(object):
    """Root-marking overhead; only the GC-time path ever writes it."""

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
    # Reading a frame mid-trace is not an escape; else every GC aborts it.
    # Restored, not cleared: a handle's dmark re-enters us from this walk.
    prev = gc_mark_state.marking
    gc_mark_state.generation += 1
    gc_mark_state.marking = True
    try:
        _mark_all()
    finally:
        gc_mark_state.marking = prev


def _mark_all():
    # Not _mark_array: resizable list, which the annotator keeps apart.
    pinned = state.pinned
    k = 0
    while k < len(pinned):
        v = pinned[k]
        if not value.is_immediate(v):
            _mark(v, 'pinned')
        k += 1
    klasses = state.classes
    k = 0
    while k < len(klasses):
        _mark(klasses[k], 'classes')
        k += 1
    held = state.held
    k = 0
    while k < len(held):
        v = held[k]
        if not value.is_immediate(v):
            _mark(v, 'held')
        k += 1
    forever = state.forever
    k = 0
    while k < len(forever):
        v = forever[k]
        if not value.is_immediate(v):
            _mark(v, 'forever')
        k += 1
    # $! of every running rescue: ec->errinfo no longer roots it.
    errs = errinfos.stack
    k = 0
    while k < len(errs):
        v = errs[k]
        if not value.is_immediate(v):
            _mark(v, 'errinfo')
        k += 1
    literals = state.literals
    i = 0
    while i < len(literals):
        _mark(literals[i], 'consts')
        i += 1
    pools = state.consts
    i = 0
    while i < len(pools):
        _mark_array(pools[i], 'consts')
        i += 1
    bmethods = state.bmethods
    i = 0
    while i < len(bmethods):
        _mark_block_deep(bmethods[i])
        i += 1
    # Cached constant values: the host marks them movable, so the walk
    # pins them while a cache or a trace can still read the address.
    cache = state.const_cache
    if cache is not None:
        entries = cache.entries
        i = 0
        while i < len(entries):
            e = entries[i]
            if e.live and not value.is_immediate(e.value):
                _mark(e.value, 'const-cache')
            i += 1
    # Not the handle table: mark_handle does it, so dead Procs can die.
    # A compiled frame is not forced; mark_word walks its jitframe words.
    _mark_chain(state.top)


def _mark_chain(ref):
    # Marking, vref() rebuilds a virtual Frame as a copy (pypy-patches/0005).
    f = ref()
    while f is not None:
        _mark_frame(f)
        f = f.f_backref()


def mark_suspended(ref):
    """A new generation: an incremental remark must see stores since pass 1."""
    prev = gc_mark_state.marking
    gc_mark_state.generation += 1
    gc_mark_state.marking = True
    try:
        _mark_chain(ref)
    finally:
        gc_mark_state.marking = prev


def root_inventory():
    """Sizes of every root set the mark hook walks, for the coverage report."""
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
            % (len(state.classes), len(state.literals), len(state.consts), pools,
               len(state.pinned), len(state.held), len(state.forever),
               len(state.bmethods), cached,
               len(state.class_seen) - len(state.classes)))


# What they read is what a GC-starting call reads (pypy-patches/0006).
jit.register_gc_mark_hook(mark_roots)
jit.register_gc_mark_hook(mark_handle)


def install():
    # A plain function, so rffi adds the enter-RPython-from-C prologue.
    boot.set_mark_hook(mark_roots)
    boot.set_handle_mark(mark_handle)
