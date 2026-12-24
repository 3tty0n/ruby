from rpython.rlib import jit

from rpyyarv import value
from rpyyarv import visibility
from rpyyarv.rlib import hint


NOT_PARKED = 0


class Frame(object):
    _virtualizable_ = ['sp', 'pc', 'slots[*]']
    _immutable_fields_ = ['shared', 'w_iseq', 'self_val', 'entry', 'const_base']

    block_param_set = False

    module_func = False

    visibility_pragma = visibility.PUBLIC
    block_only_pragma = 0

    marked_gen = 0

    captured = False

    gc_pushed = False

    f_backref = jit.vref_None

    block = None
    own_block = None
    defining_frame = None
    pending = None
    match = NOT_PARKED

    def __init__(self, iseq, self_val, cref=None, entry=None):
        self = hint(self, access_directly=True, fresh_virtualizable=True)
        self.w_iseq = iseq
        top = iseq.stack_max
        if iseq.shared_count > 0:
            self.slots = [value.Q_NIL] * (top + iseq.private_count)
            self.shared = [value.Q_NIL] * iseq.shared_count
        else:
            self.slots = [value.Q_NIL] * (top + iseq.nlocals)
            self.shared = None
        self.sp = 0
        self.pc = 0
        self.self_val = self_val
        self.cref = cref
        self.entry = entry
        if cref is not None and cref.const_base != 0:
            self.const_base = cref.const_base
        elif entry is not None and entry.cref != 0:
            self.const_base = entry.cref
        else:
            self.const_base = value.core_class(value.C_OBJECT)

    @jit.unroll_safe
    def trim_resume_stack(self, stack_max):
        if jit.isconstant(self.sp) or jit.current_trace_length() < 0:
            return
        if stack_max > 32:
            return
        i = jit.promote(self.sp)
        assert i >= 0
        while i < stack_max:
            self.slots[i] = 0
            i += 1

    def _place(self, iseq, idx):
        local_map = iseq.local_map
        if len(local_map) > 0:
            return local_map[idx]
        all_shared = iseq.shared_count > 0 if jit.isconstant(iseq) \
            else self.shared is not None
        return ~idx if all_shared else idx

    def local_get(self, idx):
        return self.local_get_iseq(self.w_iseq, idx)

    def local_set(self, idx, v):
        self.local_set_iseq(self.w_iseq, idx, v)

    def local_get_iseq(self, iseq, idx):
        at = self._place(iseq, idx)
        if at >= 0:
            at += iseq.stack_max
            assert at >= 0
            return self.slots[at]
        at = ~at
        assert at >= 0
        return self.shared[at]

    def local_set_iseq(self, iseq, idx, v):
        at = self._place(iseq, idx)
        if at >= 0:
            at += iseq.stack_max
            assert at >= 0
            self.slots[at] = v
        else:
            at = ~at
            assert at >= 0
            self.shared[at] = v

    def push(self, v):
        sp = self.sp
        assert sp >= 0
        self.slots[sp] = v
        self.sp = sp + 1

    def pop(self):
        sp = self.sp - 1
        assert sp >= 0
        v = self.slots[sp]
        self.slots[sp] = 0
        self.sp = sp
        return v

    def below(self, n):
        at = self.sp - n
        assert at >= 0
        return at

    def peek(self, n):
        at = self.below(n)
        return self.slots[at]

    def reset_sp(self, sp):
        while self.sp > sp:
            self.pop()
        while self.sp < sp:
            self.push(value.Q_NIL)
