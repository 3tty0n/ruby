from rpython.rlib import jit

from rpyyarv import value
from rpyyarv.rlib import hint

# Which throw the rescue/ensure ISeq runs under (vm_insnhelper.c:1733).
PENDING_NONE = 0
PENDING_RAISE = 1
PENDING_BREAK = 2
PENDING_NEXT = 3
PENDING_RETURN = 4
PENDING_RETRY = 5
# A tag CRuby aimed past us: ensures run, then the shim re-issues it.
PENDING_FOREIGN = 6


class SharedLocals(object):
    """Heap locals a nested ISeq reads without forcing this virtualizable."""
    def __init__(self, n):
        self.values = [value.Q_NIL] * n


class Frame(object):
    # One per ISeq invocation, so Ruby call depth is RPython recursion depth.
    # One array, not two: a call allocated a Frame plus a stack plus a locals.
    # The stack occupies [0, stack_max); the locals follow it.
    _virtualizable_ = ['sp', 'pc', 'slots[*]']
    # These stay fixed across calls that may mutate the frame's locals.
    _immutable_fields_ = ['shared', 'locals_at', 'w_iseq', 'self_val', 'entry']

    # VM_FRAME_FLAG_MODIFIED_BLOCK_PARAM (insns.def:111); zero-init, no store.
    block_param_set = False

    # Bare `module_function`: later defs go private + singleton (vm_method.c).
    module_func = False

    # Bare `private` in a class/module body: later defs land private.
    private_pragma = False
    # A bare `protected`: every def that follows is protected, not public.
    protected_pragma = False
    # Bare __rpyyarv_block_only__ (prelude.rb): later defs answer only a send
    # that carries a block; without one CRuby's own method answers.
    block_only_pragma = 0

    # Set leaving execute(); `return` to a dead frame is a LocalJumpError.
    dead = False

    # Generation that last marked this frame; block chains revisit frames.
    marked_gen = 0

    # A handle's block reaches this frame, so the mark hook reads its fields
    # after it returns: gcroots.pop settles them out of the jitframe first.
    captured = False

    # The caller's vref while this frame runs (gcroots.push).
    f_backref = jit.vref_None

    # Almost every frame is a plain method call; zero-init covers all of it.
    block = None
    own_block = None
    defining_frame = None
    pending_kind = PENDING_NONE
    pending_value = 0
    pending_block = None
    pending_frame = None
    # The last *splat's arguments: marked, so compaction cannot move them.
    splat_args = None

    def __init__(self, iseq, self_val, cref=None, entry=None):
        self = hint(self, access_directly=True, fresh_virtualizable=True)
        self.w_iseq = iseq
        top = iseq.stack_max
        self.locals_at = top
        # One alloc-and-set, not a fill loop: a loop here is recorded into
        # every trace that makes a frame. The stack half starting nil rather
        # than zero costs nothing; both are immediates the mark hook skips.
        if iseq.shares_locals:
            self.slots = [value.Q_NIL] * top
            self.shared = SharedLocals(iseq.nlocals)
        else:
            self.slots = [value.Q_NIL] * (top + iseq.nlocals)
            self.shared = None
        self.sp = 0
        # The pc of the running instruction, for finding a catch-table entry.
        self.pc = 0
        self.self_val = self_val
        # The Cref a class body pushed; its klass is where a def lands.
        self.cref = cref
        # The running MethodEntry, which invokesuper resumes above.
        self.entry = entry

    @jit.unroll_safe
    def trim_resume_stack(self, stack_max):
        """Tell a new trace that the unused operand slots are dead.

        The portal starts with a red sp and red boxes for the entire
        virtualizable array. Give the unused suffix the same constant as
        pop() before guards snapshot it. Active operands below sp and
        locals at or above stack_max must survive every side exit.
        """
        if jit.isconstant(self.sp) or jit.current_trace_length() < 0:
            return
        # Do not unroll large argument lists into the trace preamble.
        if stack_max > 32:
            return
        i = jit.promote(self.sp)
        assert i >= 0
        while i < stack_max:
            self.slots[i] = 0
            i += 1

    def local_get(self, idx):
        s = self.shared
        if s is not None:
            return s.values[idx]
        at = self.locals_at + idx
        assert at >= 0
        return self.slots[at]

    def local_set(self, idx, v):
        s = self.shared
        if s is not None:
            s.values[idx] = v
        else:
            at = self.locals_at + idx
            assert at >= 0
            self.slots[at] = v

    def push(self, v):
        sp = self.sp
        assert sp >= 0
        self.slots[sp] = v
        self.sp = sp + 1

    def pop(self):
        sp = self.sp - 1
        assert sp >= 0
        v = self.slots[sp]
        # Cleared so the mark hook never revives a dead VALUE.
        self.slots[sp] = 0
        self.sp = sp
        return v

    def reset_sp(self, sp):
        """Back to the stack depth a catch-table entry names."""
        while self.sp > sp:
            self.pop()
        while self.sp < sp:
            self.push(value.Q_NIL)
