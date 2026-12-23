from rpython.rlib import jit

from rpyyarv import value
from rpyyarv import visibility
from rpyyarv.rlib import hint

PENDING_NONE = 0
PENDING_RAISE = 1
PENDING_BREAK = 2
PENDING_NEXT = 3
PENDING_RETURN = 4
PENDING_RETRY = 5
PENDING_FOREIGN = 6


class SharedLocals(object):
    _immutable_fields_ = ['values']

    def __init__(self, n):
        self.values = [value.Q_NIL] * n


class Frame(object):
    _virtualizable_ = ['sp', 'pc', 'slots[*]']
    _immutable_fields_ = ['shared', 'locals_at', 'w_iseq', 'self_val', 'entry',
                          'const_base']

    block_param_set = False

    module_func = False

    visibility_pragma = visibility.PUBLIC
    block_only_pragma = 0

    dead = False

    marked_gen = 0

    captured = False

    gc_pushed = False

    f_backref = jit.vref_None

    block = None
    own_block = None
    defining_frame = None
    pending_kind = PENDING_NONE
    pending_value = 0
    pending_block = None
    pending_frame = None
    splat_args = None

    def __init__(self, iseq, self_val, cref=None, entry=None):
        self = hint(self, access_directly=True, fresh_virtualizable=True)
        self.w_iseq = iseq
        top = iseq.stack_max
        self.locals_at = top
        if iseq.shared_count > 0:
            self.slots = [value.Q_NIL] * (top + iseq.private_count)
            self.shared = SharedLocals(iseq.shared_count)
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

    def local_get(self, idx):
        m = self.w_iseq.local_map
        if len(m) > 0:
            at = m[idx]
            if at >= 0:
                pos = self.locals_at + at
                assert pos >= 0
                return self.slots[pos]
            s = self.shared
            assert s is not None
            si = ~at
            assert si >= 0
            return s.values[si]
        s = self.shared
        if s is not None:
            return s.values[idx]
        at = self.locals_at + idx
        assert at >= 0
        return self.slots[at]

    def local_set(self, idx, v):
        m = self.w_iseq.local_map
        if len(m) > 0:
            at = m[idx]
            if at >= 0:
                pos = self.locals_at + at
                assert pos >= 0
                self.slots[pos] = v
                return
            s = self.shared
            assert s is not None
            si = ~at
            assert si >= 0
            s.values[si] = v
            return
        s = self.shared
        if s is not None:
            s.values[idx] = v
        else:
            at = self.locals_at + idx
            assert at >= 0
            self.slots[at] = v

    def local_get_iseq(self, iseq, idx):
        m = iseq.local_map
        if len(m) > 0:
            at = m[idx]
            if at >= 0:
                pos = iseq.stack_max + at
                assert pos >= 0
                return self.slots[pos]
            s = self.shared
            assert s is not None
            si = ~at
            assert si >= 0
            return s.values[si]
        if iseq.shared_count > 0:
            s = self.shared
            assert s is not None
            return s.values[idx]
        at = iseq.stack_max + idx
        assert at >= 0
        return self.slots[at]

    def local_set_iseq(self, iseq, idx, v):
        m = iseq.local_map
        if len(m) > 0:
            at = m[idx]
            if at >= 0:
                pos = iseq.stack_max + at
                assert pos >= 0
                self.slots[pos] = v
                return
            s = self.shared
            assert s is not None
            si = ~at
            assert si >= 0
            s.values[si] = v
            return
        if iseq.shared_count > 0:
            s = self.shared
            assert s is not None
            s.values[idx] = v
        else:
            at = iseq.stack_max + idx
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
        self.slots[sp] = 0
        self.sp = sp
        return v

    def reset_sp(self, sp):
        while self.sp > sp:
            self.pop()
        while self.sp < sp:
            self.push(value.Q_NIL)
