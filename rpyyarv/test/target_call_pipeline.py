from __future__ import print_function

from rpyyarv.borrowed import make_borrowed_entry
from rpyyarv.call_pipeline import (Catch, Window, answer, enter, given,
                                   make_call_pipeline, make_ladder_policy,
                                   now, settle, take)
from rpyyarv.host_crossing import make_crossing
from rpyyarv.leaf_callee import (LEAF_MEMO, LEAF_NONE, LeafOps,
                                 make_leaf_callee, make_leaf_classifier)
from rpyyarv.rlib import (JitDriver, always_inline, dont_look_inside,
                          elidable, hint, isconstant, promote, specialize,
                          unroll_safe, we_are_jitted)
from rpyyarv.site_cases import Case, make_case_table
from rpyyarv.site_resolution import make_site_resolver
from rpyyarv.specialization import make_ladder
from rpyyarv.virtual import copy_slots, make_stack_call, short_slots

MISS = -8
SENTINEL = -36
NULL = 0
FIX = 1
NIL = 2

(CONST, SELF, LOAD, STORE, GETF, SETF, DUP, BRT, BRF, JUMP, ADD, LT, PICK,
 SEND, SPLAT, YIELD, BREAK, RET, POP, FUNC) = range(20)
WIDTH = [1, 0, 1, 1, 1, 1, 0, 1, 1, 1, 0, 0, 1, 1, 1, 0, 0, 0, 0, 1]

(N_ADD, N_LT, N_GET, N_MEMO, N_BUMP, N_TWICE, N_SAME, N_HALF, N_SETL,
 N_ABSENT, N_MISSING, N_SUM, N_LOG, N_RAISE, N_TRY, N_TICK, N_EACH, N_YIELD,
 N_SECRET, N_BACK, N_PASS, N_NEXT) = range(1, 23)

(H_SUM, H_LOG, H_RAISE, H_TRY, H_TICK, H_EACH, H_BACK, H_HALF,
 H_NEXT) = range(9)

BY_CLASS, BY_METHOD = 0, 1
Ladder = make_ladder([4])


def fix(n):
    return 2 * n + 1


def num(w):
    return w >> 1


class Epoch(object):
    pass


class Code(object):
    _immutable_fields_ = ['code[*]', 'consts[*]', 'sites[*]', 'nparams',
                          'nlocals', 'stack_max', 'rescue', 'leaf_kind',
                          'leaf_operand']

    def __init__(self, code, consts, sites, nparams, nlocals, rescue=-1):
        self.code = code[:]
        self.consts = consts[:]
        self.sites = sites[:]
        self.nparams = nparams
        self.nlocals = nlocals
        self.stack_max = 6
        self.rescue = rescue
        self.leaf_kind, self.leaf_operand = classify(code, nparams)


class Site(object):
    _immutable_fields_ = ['name', 'argc', 'fcall', 'block_code', 'blockarg',
                          'default']

    def __init__(self, name, argc, fcall=False, block_code=None,
                 blockarg=False, default=False):
        self.name = name
        self.argc = argc
        self.fcall = fcall
        self.block_code = block_code
        self.blockarg = blockarg
        self.default = default
        self.rung = None


class Method(object):
    _immutable_fields_ = ['code', 'private']

    def __init__(self, code, private=False):
        self.code = code
        self.private = private


class Block(object):
    _immutable_fields_ = ['code', 'self_val']

    def __init__(self, code, self_val):
        self.code = code
        self.self_val = self_val


class GuestError(Exception):
    def __init__(self, value):
        self.value = value


class BlockBreak(Exception):
    def __init__(self, block, value):
        self.block = block
        self.value = value


CAUSE_NONE, CAUSE_RAISE, CAUSE_UNWIND, CAUSE_LOOKUP = range(4)


class World(object):
    _immutable_fields_ = ['epoch?']

    def __init__(self):
        self.reset()

    def reset(self):
        self.epoch = Epoch()
        self.methods = {}
        self.host = {}
        self.klass_of = [FIX] * 64
        self.fields = [NIL] * 256
        self.dicts = {}
        self.has_dict = [False] * 32
        self.objects = 2
        self.arrays = [[NIL]]
        self.picks = [NIL] * 16
        self.funcs = [None]
        self.log = []
        self.cause = CAUSE_NONE
        self.value = NIL
        self.parked = None
        self.depth = 0
        self.handles = []
        self.tick_at = -1
        self.tick_code = None
        self.tick_kills = True

    def new(self, klass, field):
        i = self.objects
        self.objects = i + 1
        self.klass_of[i] = klass
        self.fields[i * 4] = field
        return i * 2


world = World()


def note(n):
    world.log.append(n)


def class_of(w):
    if w & 1:
        return FIX
    return world.klass_of[w >> 1]


def field_get(recv, i):
    return world.fields[(recv >> 1) * 4 + i]


def field_set(recv, i, v):
    world.fields[(recv >> 1) * 4 + i] = v


def truthy(w):
    return w != NIL


def _ready(recv):
    return True


def _settable(recv):
    return recv & 1 == 0


classify = make_leaf_classifier(LeafOps(-1, CONST, SELF, LOAD, GETF, SETF,
                                        DUP, BRT, RET))
leaf_admits, leaf_answer, leaf_holds = make_leaf_callee(
    NIL, _ready, field_get, _settable, field_set, truthy)


@elidable
def _method(key, name, epoch):
    return world.methods.get((key, name), None)


@dont_look_inside
def _method_opaque(key, name):
    return world.methods.get((key, name), None)


def lookup(key, name):
    if we_are_jitted() and not isconstant(key):
        return _method_opaque(key, name)
    return _method(key, name, world.epoch)


@dont_look_inside
def _resolve_host(kind, key, name, qual):
    return world.host.get((key, name), -1) + 1


Hosts = make_site_resolver(_resolve_host)


@always_inline
def host_entry(key, name):
    e = world.epoch
    return Hosts.find(0, key, name, 0, e, e, e)


def redefine(key, name, code):
    world.methods[(key, name)] = Method(code)
    if world.tick_kills:
        world.epoch = Epoch()
        Hosts.forget(name)


class Frame(object):
    _virtualizable_ = ['sp', 'slots[*]']
    _immutable_fields_ = ['self_val', 'block', 'own', 'locals_at']

    def __init__(self, code, self_val, block, own):
        self = hint(self, access_directly=True, fresh_virtualizable=True)
        self.slots = [NIL] * (code.stack_max + code.nlocals)
        self.sp = 0
        self.locals_at = code.stack_max
        self.self_val = self_val
        self.block = block
        self.own = own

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

    def peek(self, i):
        at = self.sp - 1 - i
        assert at >= 0
        return self.slots[at]

    def local(self, i):
        at = self.locals_at + i
        assert at >= 0
        return self.slots[at]

    def set_local(self, i, v):
        at = self.locals_at + i
        assert at >= 0
        self.slots[at] = v


@unroll_safe
def drop(frame, at):
    while frame.sp > at:
        frame.pop()


@specialize.argtype(0)
def count(args):
    if isinstance(args, int):
        return args
    return len(args)


@specialize.argtype(1)
def arg(frame, args, at, i):
    if isinstance(args, int):
        j = at + 1 + i
        assert j >= 0
        return frame.slots[j]
    return args[i]


@specialize.argtype(1)
@unroll_safe
def fill(frame, args, at, callee, first):
    argc = count(args)
    i = 0
    while i < argc:
        callee.set_local(first + i, arg(frame, args, at, i))
        i += 1


def slots_at(frame, args):
    at = frame.sp - args - 1
    assert at >= 0
    return at


def listed_at(frame, args):
    at = frame.sp - 2
    assert at >= 0
    return at


def receiver(frame, at):
    return frame.slots[at]


@dont_look_inside
def splat_args(w):
    return world.arrays[w >> 1][:]


def open_depth():
    d = world.depth
    world.depth = d + 1
    return d


def close_depth(d):
    world.depth = d


def fail(cause, value):
    world.cause = cause
    world.value = value
    return SENTINEL


def make_guest_a(make_calls):
    class G(object):
        pass

    driver = JitDriver(greens=['pc', 'code'], reds=['frame'],
                       virtualizables=['frame'], is_recursive=True)

    def run(code, frame):
        pc = 0
        while True:
            driver.jit_merge_point(pc=pc, code=code, frame=frame)
            ops = code.code
            op = ops[pc]
            i = ops[pc + 1] if WIDTH[op] else 0
            pc += 1 + WIDTH[op]
            if op == CONST:
                frame.push(code.consts[i])
            elif op == SELF:
                frame.push(frame.self_val)
            elif op == LOAD:
                frame.push(frame.local(i))
            elif op == STORE:
                frame.set_local(i, frame.pop())
            elif op == GETF:
                frame.push(field_get(frame.self_val, i))
            elif op == SETF:
                field_set(frame.self_val, i, frame.pop())
            elif op == DUP:
                v = frame.pop()
                frame.push(v)
                frame.push(v)
            elif op == POP:
                frame.pop()
            elif op == BRT:
                if truthy(frame.pop()):
                    pc = i
            elif op == BRF:
                if not truthy(frame.pop()):
                    pc = i
            elif op == JUMP:
                back = i < pc
                pc = i
                if back:
                    driver.can_enter_jit(pc=pc, code=code, frame=frame)
            elif op == PICK:
                frame.push(world.picks[num(frame.pop()) & i])
            elif op == RET:
                return frame.pop()
            elif op == YIELD:
                block = frame.block
                v = frame.pop()
                callee = Frame(block.code, block.self_val, None, block)
                callee.set_local(0, v)
                frame.push(run(block.code, callee))
            elif op == BREAK:
                raise BlockBreak(frame.own, frame.pop())
            else:
                b = frame.peek(0)
                a = frame.peek(1) if frame.sp >= 2 else NIL
                if op == ADD and a & 1 and b & 1:
                    frame.pop()
                    frame.pop()
                    frame.push(a + b - 1)
                    continue
                if op == LT and a & 1 and b & 1:
                    frame.pop()
                    frame.pop()
                    frame.push(fix(1) if a < b else NIL)
                    continue
                try:
                    if op == ADD:
                        v = op_send(frame, N_ADD, 1)
                    elif op == LT:
                        v = op_send(frame, N_LT, 1)
                    else:
                        site = code.sites[i]
                        block = None
                        if site.blockarg:
                            block = frame.block
                        elif site.block_code is not None:
                            block = Block(site.block_code, frame.self_val)
                        if op == SEND:
                            v = invoke(frame, site, block)
                        else:
                            v = splat_invoke(frame, site, block)
                except GuestError as e:
                    if code.rescue < 0:
                        raise
                    drop(frame, 0)
                    pc = code.rescue
                    v = e.value
                frame.push(v)

    @specialize.argtype(1)
    def bind_method(frame, args, at, recv, code, block):
        argc = count(args)
        if argc != code.nparams:
            raise GuestError(fix(5000 + argc * 10 + code.nparams))
        callee = Frame(code, recv, block, None)
        fill(frame, args, at, callee, 0)
        return callee

    @specialize.argtype(1)
    def bind_missing(frame, args, at, recv, code, block, name):
        callee = Frame(code, recv, block, None)
        callee.set_local(0, fix(name))
        if count(args) != code.nparams - 1:
            raise GuestError(fix(6000 + count(args)))
        fill(frame, args, at, callee, 1)
        return callee

    def find_missing(key, name):
        if host_entry(key, name) is not None:
            return None
        return lookup(key, N_MISSING)

    def from_host(thunk, recv, args, block, name):
        try:
            if name:
                callee = bind_missing(None, args, 0, recv, thunk.code, block,
                                      name)
            else:
                callee = bind_method(None, args, 0, recv, thunk.code, block)
            return run(thunk.code, callee)
        except BlockBreak as e:
            world.parked = e
            return fail(CAUSE_UNWIND, NIL)
        except GuestError as e:
            return fail(CAUSE_RAISE, e.value)

    def block_callback(handle, argv, argc):
        try:
            return callback(handle, argv, argc)
        except BlockBreak as e:
            world.parked = e
            return fail(CAUSE_UNWIND, NIL)
        except GuestError as e:
            return fail(CAUSE_RAISE, e.value)

    def host_body(body, recv, name, args, block):
        a = args[0] if len(args) > 0 else NIL
        if body == H_SUM:
            total = num(recv) + len(args)
            for w in args:
                total += num(w)
            return fix(total)
        if body == H_LOG:
            note(num(a))
            return a
        if body == H_RAISE:
            if num(a) & 1:
                note(9000 + num(a))
                return fail(CAUSE_RAISE, fix(num(a) * 10))
            return a
        if body == H_TRY:
            note(num(a) + 1000)
            return fix(num(a) + 1000)
        if body == H_TICK:
            if num(a) == world.tick_at:
                redefine(class_of(recv), N_BUMP, world.tick_code)
            return a
        if body == H_HALF:
            note(7000 + num(recv))
            return fix(0)
        if body == H_BACK:
            return from_host(lookup(class_of(recv), N_BUMP), recv, args, None,
                             0)
        if body == H_EACH:
            if block is None:
                return fail(CAUSE_RAISE, fix(77))
            world.handles.append(block)
            handle = len(world.handles) - 1
            total = 0
            for j in range(num(a)):
                v = block_callback(handle, [fix(j), fix(100), fix(200)], 3)
                if v == SENTINEL:
                    world.handles.pop()
                    return SENTINEL
                total += num(v)
            world.handles.pop()
            return fix(total)
        return fail(CAUSE_RAISE, fix(404))

    def host_send(recv, name, args, block):
        key = class_of(recv)
        body = world.host.get((key, name), -1)
        if body >= 0:
            return host_body(body, recv, name, args, block)
        m = world.methods.get((key, name), None)
        if m is not None:
            if m.private:
                note(8000 + name)
                return fail(CAUSE_RAISE, fix(403))
            return from_host(m, recv, args, block, 0)
        m = world.methods.get((key, N_MISSING), None)
        if m is not None:
            return from_host(m, recv, args, block, name)
        note(8500 + name)
        return fail(CAUSE_RAISE, fix(404))

    @dont_look_inside
    def generic_words(recv, name, a, b, c, n, block):
        return host_send(recv, name, [a, b, c][:n], block)

    @dont_look_inside
    def generic_vector(recv, name, args, block):
        return host_send(recv, name, args, block)

    @dont_look_inside
    def entry_words(recv, key, name, handle, a, b, c, n):
        if class_of(recv) != key:
            return host_send(recv, name, [a, b, c][:n], None)
        return host_body(handle - 1, recv, name, [a, b, c][:n], None)

    @dont_look_inside
    def entry_try(recv, name, a):
        if num(a) & 3 == 0:
            return MISS
        return host_body(H_TRY, recv, name, [a], None)

    def fault(name):
        cause = world.cause
        world.cause = CAUSE_NONE
        if cause == CAUSE_UNWIND:
            e = world.parked
            world.parked = None
            raise e
        raise GuestError(world.value)

    cross_words = make_crossing(generic_words, fault, SENTINEL, open_depth,
                                close_depth)
    cross_vector = make_crossing(generic_vector, fault, SENTINEL, open_depth,
                                 close_depth)
    cross_entry = make_crossing(entry_words, fault, SENTINEL, open_depth,
                                close_depth)
    cross_try = make_crossing(entry_try, fault, SENTINEL, open_depth,
                              close_depth)

    def call_generic(recv, name, a, b, c, n, block):
        return cross_words(name, recv, name, a, b, c, n, block)

    def call_generic_vector(recv, name, args, block):
        return cross_vector(name, recv, name, args, block)

    @always_inline
    def call_entry(recv, target, a, b, c, n, mode):
        return cross_entry(target.name, recv, target.key, target.name,
                           target.handle, a, b, c, n)

    @always_inline
    def call_entry_vector(recv, target, args, mode):
        return cross_vector(target.name, recv, target.name, args, None)

    def _holds(code, ctx):
        return ctx == code

    def _operand(frame, at, i, ctx):
        return frame.slots[at + i]

    def _answered(frame, at, v, ctx):
        drop(frame, at)
        return v

    def _same(a, b):
        return fix(1) if a == b else NIL

    def _half(a):
        if num(a) & 1:
            return MISS
        return fix(num(a) >> 1)

    natives = make_case_table(
        [Case(N_SAME, _same, argc=1, needs=[FIX], sure=True),
         Case(N_HALF, _half, argc=0, needs=[FIX])],
        MISS, _holds, None, _operand, _answered)

    def _arity(block, argc, flag):
        return block.code.nparams

    def _open(block, ctx):
        return Frame(block.code, block.self_val, None, block)

    def _bind_word(frame, i, w):
        frame.set_local(i, w)

    def _run_block(block, frame):
        return run(block.code, frame)

    def _word(argv, i):
        return argv[i]

    def _words(argv, argc):
        return argv[:argc]

    def _block_list(block, args, flag, ctx):
        frame = Frame(block.code, block.self_val, None, block)
        frame.set_local(0, fix(len(args)))
        return run(block.code, frame)

    G.run = staticmethod(run)
    G.bind_method = staticmethod(bind_method)
    G.bind_missing = staticmethod(bind_missing)
    G.find_missing = staticmethod(find_missing)
    G.natives = staticmethod(natives)
    G.try_entry = staticmethod(cross_try)
    G.host_call = staticmethod(make_stack_call(drop, call_entry_vector,
                                               call_entry))
    G.generic = staticmethod(call_generic)
    G.generic_list = staticmethod(call_generic_vector)
    G.entry = staticmethod(call_entry)
    G.entry_list = staticmethod(call_entry_vector)
    G.block_entry = staticmethod(make_borrowed_entry(
        _word, _words, _arity, _open, _bind_word, _run_block, _block_list))
    invoke, splat_invoke, op_send, callback = make_calls(G)
    return run


def calls_a_by_hand(G):
    @always_inline
    def site_lookup(site, name, key):
        if we_are_jitted():
            if Ladder.level(site) == BY_CLASS:
                key = Ladder.key_int(site, BY_CLASS, key)
                return key, lookup(key, name), True
            target = lookup(key, name)
            return key, Ladder.key_ref(site, BY_METHOD, target), False
        Ladder.observe(site, BY_CLASS, key)
        return key, lookup(key, name), True

    @always_inline
    def run_catching(site, code, callee, block):
        if block is None or site.blockarg:
            return G.run(code, callee)
        try:
            return G.run(code, callee)
        except BlockBreak as e:
            if e.block is not block:
                raise
            return e.value

    @always_inline
    @specialize.argtype(2)
    def enter_method(frame, site, args, at, recv, code, block):
        kind = code.leaf_kind
        if isinstance(args, int) and kind != LEAF_NONE and \
                args == code.nparams and leaf_admits(kind, recv):
            first = frame.slots[at + 1] if args > 0 else NIL
            v = leaf_answer(kind, code.leaf_operand, code.consts, recv, first)
            if leaf_holds(kind, v):
                drop(frame, at)
                return v
        callee = G.bind_method(frame, args, at, recv, code, block)
        drop(frame, at)
        return run_catching(site, code, callee, block)

    @always_inline
    @specialize.argtype(2)
    def enter_missing(frame, site, args, at, recv, code, block, name):
        callee = G.bind_missing(frame, args, at, recv, code, block, name)
        drop(frame, at)
        return run_catching(site, code, callee, block)

    @always_inline
    def generic(site, recv, name, a, b, c, argc, block):
        if block is None or site.blockarg:
            return G.generic(recv, name, a, b, c, argc, block)
        try:
            return G.generic(recv, name, a, b, c, argc, block)
        except BlockBreak as e:
            if e.block is not block:
                raise
            return e.value

    @always_inline
    def generic_list(site, recv, name, args, block):
        if block is None or site.blockarg:
            return G.generic_list(recv, name, args, block)
        try:
            return G.generic_list(recv, name, args, block)
        except BlockBreak as e:
            if e.block is not block:
                raise
            return e.value

    @always_inline
    def generic_send(frame, site, recv, at, name, argc, block):
        if argc <= 3:
            a, b, c = short_slots(frame, at + 1, argc)
            drop(frame, at)
            return generic(site, recv, name, a, b, c, argc, block)
        args = copy_slots(frame, at + 1, argc)
        drop(frame, at)
        return generic_list(site, recv, name, args, block)

    def invoke(frame, site, block):
        name = site.name
        argc = site.argc
        at = slots_at(frame, argc)
        recv = frame.slots[at]
        key, target, fixed = site_lookup(site, name, class_of(recv))
        if target is not None:
            if site.fcall or not target.private:
                return enter_method(frame, site, argc, at, recv,
                                      target.code, block)
        else:
            if fixed:
                v = G.natives(name, argc, site, frame, at, key)
                if v != MISS:
                    return v
            if name == N_SETL and argc == 1:
                v = frame.slots[at + 1]
                frame.set_local(3, v)
                drop(frame, at)
                return v
            if fixed:
                missing = G.find_missing(key, name)
                if missing is not None:
                    return enter_missing(frame, site, argc, at, recv,
                                         missing.code, block, name)
                if block is None:
                    host = host_entry(key, name)
                    if host is not None:
                        if host.handle == H_TRY + 1 and argc == 1:
                            v = G.try_entry(name, recv, name,
                                            frame.slots[at + 1])
                            if v != MISS:
                                drop(frame, at)
                                return v
                        else:
                            return G.host_call(frame, recv, at, host, argc, 0)
        return generic_send(frame, site, recv, at, name, argc, block)

    def splat_invoke(frame, site, block):
        name = site.name
        args = splat_args(frame.peek(0))
        at = listed_at(frame, args)
        recv = frame.slots[at]
        key, target, fixed = site_lookup(site, name, class_of(recv))
        if target is not None and (site.fcall or not target.private):
            return enter_method(frame, site, args, at, recv, target.code,
                                  block)
        key = promote(key)
        if target is None:
            missing = G.find_missing(key, name)
            if missing is not None:
                return enter_missing(frame, site, args, at, recv,
                                     missing.code, block, name)
        drop(frame, at)
        return generic_list(site, recv, name, args, block)

    def op_send(frame, name, argc):
        at = slots_at(frame, argc)
        recv = frame.slots[at]
        key = promote(class_of(recv))
        target = lookup(key, name)
        if target is not None:
            if not target.private:
                return enter_method(frame, None, argc, at, recv, target.code,
                                    None)
        else:
            host = host_entry(key, name)
            if host is not None:
                return G.host_call(frame, recv, at, host, argc, 0)
        return generic_send(frame, None, recv, at, name, argc, None)

    def callback(handle, argv, argc):
        return G.block_entry(world.handles[handle], argv, argc, 0, None)

    return invoke, splat_invoke, op_send, callback


def calls_a_pipeline(G):
    def find_method(site, name, key):
        return lookup(key, name)

    def visible(frame, site, name, at, args, recv, key, target, block):
        return target is not None and (
            not target.private or (site is not None and site.fcall))

    def method(frame, site, name, at, args, recv, key, target, block):
        return target.code

    def is_leaf(frame, site, name, at, args, recv, key, target, block):
        if not visible(frame, site, name, at, args, recv, key, target, block):
            return False
        code = target.code
        return code.leaf_kind != LEAF_NONE and args == code.nparams and \
            leaf_admits(code.leaf_kind, recv)

    def leaf(frame, site, name, at, args, recv, key, target, block):
        code = target.code
        first = frame.slots[at + 1] if args > 0 else NIL
        return leaf_answer(code.leaf_kind, code.leaf_operand, code.consts,
                           recv, first)

    def leaf_held(v, target):
        return leaf_holds(target.code.leaf_kind, v)

    def bind_method(frame, site, name, at, args, recv, key, code, block):
        return code, G.bind_method(frame, args, at, recv, code, block)

    def bind_missing(frame, site, name, at, args, recv, key, code, block):
        return code, G.bind_missing(frame, args, at, recv, code, block, name)

    def absent(frame, site, name, at, args, recv, key, target, block):
        return target is None

    def unblocked(frame, site, name, at, args, recv, key, target, block):
        return block is None

    def natives(frame, site, name, at, args, recv, key, target, block):
        return G.natives(name, args, site, frame, at, key)

    def sets_local(frame, site, name, at, args, recv, key, target, block):
        return target is None and name == N_SETL and args == 1

    def set_local(frame, site, name, at, args, recv, key, target, block):
        v = frame.slots[at + 1]
        frame.set_local(3, v)
        drop(frame, at)
        return v

    def missing(frame, site, name, at, args, recv, key, target, block):
        method = G.find_missing(key, name)
        return None if method is None else method.code

    def host_try(frame, site, name, at, args, recv, key, target, block):
        host = host_entry(key, name)
        if host is not None and host.handle == H_TRY + 1 and args == 1:
            return host
        return None

    def try_host(frame, site, name, at, args, recv, key, host, block):
        return G.try_entry(name, recv, name, frame.slots[at + 1])

    def host_direct(frame, site, name, at, args, recv, key, target, block):
        host = host_entry(key, name)
        if host is not None and (host.handle != H_TRY + 1 or args != 1):
            return host
        return None

    def host_words(frame, site, name, at, args, recv, key, host, block):
        a, b, c = short_slots(frame, at + 1, args)
        return recv, host, a, b, c, args, 0

    def few(frame, site, name, at, args, recv, key, target, block):
        return args <= 3

    def words(frame, site, name, at, args, recv, key, target, block):
        a, b, c = short_slots(frame, at + 1, args)
        return recv, name, a, b, c, args, block

    def copied(frame, site, name, at, args, recv, key, target, block):
        return recv, name, copy_slots(frame, at + 1, args), block

    def listed_words(frame, site, name, at, args, recv, key, target, block):
        return recv, name, args, block

    written = Catch(BlockBreak,
                    lambda site, block: block is not None and
                    not site.blockarg,
                    lambda e, site, block: e.block is block,
                    lambda e: e.value)
    from_slots = Window(slots_at, receiver, class_of, drop)
    from_list = Window(listed_at, receiver, class_of, drop)
    ladder = make_ladder_policy(Ladder)

    send = make_call_pipeline(from_slots, ladder, find_method, [
        answer(leaf, is_leaf, holds=leaf_held),
        enter(bind_method, G.run, visible, method, written),
        take(natives, absent, keyed=True),
        take(set_local, sets_local, sure=True),
        enter(bind_missing, G.run, absent, missing, written, keyed=True),
        enter(host_words, G.entry, unblocked, host_direct, keyed=True),
        answer(try_host, unblocked, host_try, keyed=True),
        enter(words, G.generic, few, catch=written),
        enter(copied, G.generic_list, catch=written)], MISS)

    splat = make_call_pipeline(from_list, ladder, find_method, [
        enter(bind_method, G.run, visible, method, written),
        settle(),
        enter(bind_missing, G.run, absent, missing, written),
        enter(listed_words, G.generic_list, catch=written)], MISS)

    operator = make_call_pipeline(from_slots, now, find_method, [
        answer(leaf, is_leaf, holds=leaf_held),
        enter(bind_method, G.run, visible, method),
        enter(host_words, G.entry, None, host_direct),
        enter(words, G.generic, few),
        enter(copied, G.generic_list)], MISS)

    def invoke(frame, site, block):
        return send(frame, site, site.name, site.argc, block)

    def splat_invoke(frame, site, block):
        return splat(frame, site, site.name,
                     splat_args(frame.peek(0)), block)

    def op_send(frame, name, argc):
        return operator(frame, None, name, argc, None)

    borrowed = Window(lambda argv, argc: 0, lambda argv, at: 0,
                      lambda recv: 0, None)

    def find_block(site, handle, key):
        return world.handles[handle]

    def run_block(argv, site, handle, at, argc, recv, key, block, extra):
        return G.block_entry(block, argv, argc, 0, None)

    enter_block = make_call_pipeline(borrowed, given, find_block,
                                     [take(run_block, sure=True)], MISS)

    def callback(handle, argv, argc):
        return enter_block(argv, None, handle, argc, None)

    return invoke, splat_invoke, op_send, callback


OBJ, OTHER = 10, 11
(S_MONO, S_LEAF, S_MEMO, S_NATIVE, S_FRAME, S_HOST, S_DECLINE, S_RAISE,
 S_ARITY, S_PRIVATE, S_OPERATOR, S_SPLAT, S_POLY, S_MEGA_SHARED, S_MEGA_OWN,
 S_MEGA_HOST, S_REDEFINE, S_YIELD, S_BREAK, S_EACH, S_EACH_BREAK, S_PASS,
 S_MISSING, S_BACK, S_CALLBACK_ERROR, S_MISSING_SPLAT) = range(26)
A_SCENARIOS = 26
A_NAMES = ['mono', 'leaf', 'memo', 'native', 'frame', 'host', 'decline',
           'raise', 'arity', 'private', 'operator', 'splat', 'poly',
           'mega-shared', 'mega-own', 'mega-host', 'redefine', 'yield',
           'break', 'each', 'each-break', 'pass', 'missing', 'back',
           'callback-error', 'missing-splat']


def program(body, sites, consts):
    code = [LOAD, 0, LOAD, 1, LT, BRF, 0] + body
    rescue = len(code)
    code = code + [LOAD, 2, ADD, STORE, 2, LOAD, 0, CONST, 0, ADD, STORE, 0,
                   JUMP, 0]
    code[6] = len(code)
    code = code + [LOAD, 2, RET]
    return Code(code, [fix(1)] + consts, sites, 0, 5, rescue)


def bump_by(k):
    return Code([LOAD, 0, CONST, 0, ADD, RET], [fix(k)], [], 1, 1)


def define(key, name, code, private=False):
    world.methods[(key, name)] = Method(code, private)


def pick_classes(classes):
    for i in range(16):
        world.picks[i] = world.new(20 + i % classes, fix(i))


PICKED = [LOAD, 0, PICK, 15, LOAD, 0, SEND, 0]


def setup_a(s):
    obj = world.new(OBJ, fix(5))
    arg_call = [CONST, 1, LOAD, 0, SEND, 0]
    add_one = Code([LOAD, 0, CONST, 0, ADD, RET], [fix(1)], [], 1, 1)
    if s == S_MONO:
        define(OBJ, N_BUMP, bump_by(3), True)
        define(OBJ, N_TWICE, Code([SELF, SELF, LOAD, 0, SEND, 0, SEND, 0,
                                   RET], [], [Site(N_BUMP, 1, True)], 1, 1))
        return program(arg_call, [Site(N_TWICE, 1)], [obj])
    if s == S_LEAF:
        define(OBJ, N_GET, Code([GETF, 0, RET], [], [], 0, 0))
        return program([CONST, 1, SEND, 0], [Site(N_GET, 0)], [obj])
    if s == S_MEMO:
        define(20, N_MEMO, Code([GETF, 0, DUP, BRT, 8, POP, CONST, 0, RET],
                                [fix(9)], [], 0, 0))
        pick_classes(1)
        for i in range(8):
            field_set(world.picks[2 * i], 0, NIL)
        return program([LOAD, 0, PICK, 15, SEND, 0], [Site(N_MEMO, 0)], [])
    if s == S_NATIVE:
        world.host[(FIX, N_HALF)] = H_HALF
        return program([LOAD, 0, CONST, 1, SEND, 0, POP, LOAD, 0, SEND, 1],
                       [Site(N_SAME, 1), Site(N_HALF, 0)], [fix(7)])
    if s == S_FRAME:
        return program(arg_call + [LOAD, 3, ADD], [Site(N_SETL, 1)], [obj])
    if s == S_HOST:
        world.host[(OBJ, N_SUM)] = H_SUM
        world.host[(OBJ, N_LOG)] = H_LOG
        return program([CONST, 1, CONST, 1, LOAD, 0, SEND, 1, CONST, 0, SEND,
                        0], [Site(N_SUM, 2), Site(N_LOG, 1)], [obj])
    if s == S_DECLINE:
        world.host[(OBJ, N_TRY)] = H_TRY
        return program(arg_call, [Site(N_TRY, 1)], [obj])
    if s == S_RAISE:
        world.host[(OBJ, N_RAISE)] = H_RAISE
        return program(arg_call, [Site(N_RAISE, 1)], [obj])
    if s == S_ARITY:
        define(OBJ, N_BUMP, bump_by(3))
        return program([CONST, 1, LOAD, 0, LOAD, 0, SEND, 0],
                       [Site(N_BUMP, 2)], [obj])
    if s == S_PRIVATE:
        define(OBJ, N_SECRET, bump_by(3), True)
        return program(arg_call, [Site(N_SECRET, 1)], [obj])
    if s == S_OPERATOR:
        define(OBJ, N_ADD, bump_by(4))
        world.host[(OBJ, N_LT)] = H_SUM
        return program([CONST, 1, LOAD, 0, ADD, CONST, 1, LOAD, 0, LT, ADD],
                       [], [obj])
    if s == S_SPLAT:
        define(OBJ, N_BUMP, bump_by(3))
        world.host[(OBJ, N_SUM)] = H_SUM
        world.arrays.append([fix(6)])
        world.arrays.append([fix(6), fix(7)])
        return program([CONST, 1, CONST, 2, SPLAT, 0, CONST, 1, CONST, 3,
                        SPLAT, 1, ADD], [Site(N_BUMP, 0), Site(N_SUM, 0)],
                       [obj, 2, 4])
    if s == S_POLY or s == S_MEGA_SHARED or s == S_MEGA_OWN or \
            s == S_MEGA_HOST:
        classes = 3 if s == S_POLY else 8
        shared = Method(bump_by(3))
        for i in range(classes):
            if s == S_MEGA_HOST:
                world.host[(20 + i, N_BUMP)] = H_LOG if i & 1 else H_SUM
            elif s == S_MEGA_SHARED:
                world.methods[(20 + i, N_BUMP)] = shared
            else:
                define(20 + i, N_BUMP, bump_by(i))
        pick_classes(classes)
        return program(PICKED, [Site(N_BUMP, 1)], [])
    if s == S_REDEFINE or s == S_STALE:
        define(OBJ, N_BUMP, bump_by(3))
        world.host[(OBJ, N_TICK)] = H_TICK
        world.tick_at = 30
        world.tick_code = bump_by(1000)
        world.tick_kills = s == S_REDEFINE
        return program([CONST, 1, CONST, 1, LOAD, 0, SEND, 1, SEND, 0],
                       [Site(N_BUMP, 1), Site(N_TICK, 1)], [obj])
    if s == S_YIELD or s == S_BREAK:
        define(OBJ, N_YIELD, Code([LOAD, 0, YIELD, LOAD, 0, ADD, RET], [], [],
                                  1, 1))
        block = add_one
        if s == S_BREAK:
            block = Code([LOAD, 0, BREAK], [], [], 1, 1)
        return program(arg_call, [Site(N_YIELD, 1, False, block)], [obj])
    if s == S_EACH or s == S_EACH_BREAK or s == S_CALLBACK_ERROR:
        world.host[(OBJ, N_EACH)] = H_EACH
        block = Code([LOAD, 0, LOAD, 1, ADD, RET], [], [], 2, 2)
        if s == S_EACH_BREAK:
            block = Code([LOAD, 0, CONST, 0, LT, BRT, 10, LOAD, 0, BREAK,
                          CONST, 0, RET], [fix(1)], [], 1, 1)
        elif s == S_CALLBACK_ERROR:
            block = Code([CONST, 0, LOAD, 0, SEND, 0, RET], [obj],
                         [Site(N_ABSENT, 1)], 1, 1)
        return program([CONST, 1, CONST, 2, SEND, 0],
                       [Site(N_EACH, 1, False, block)], [obj, fix(3)])
    if s == S_PASS:
        world.host[(OBJ, N_EACH)] = H_EACH
        define(OBJ, N_PASS, Code([SELF, LOAD, 0, SEND, 0, CONST, 0, ADD, RET],
                                 [fix(500)],
                                 [Site(N_EACH, 1, False, None, True)], 1, 1))
        block = Code([LOAD, 0, CONST, 0, LT, BRT, 10, LOAD, 0, BREAK, CONST,
                      0, RET], [fix(1)], [], 1, 1)
        return program([CONST, 1, CONST, 2, SEND, 0],
                       [Site(N_PASS, 1, False, block)], [obj, fix(3)])
    if s == S_MISSING or s == S_MISSING_SPLAT:
        define(OBJ, N_MISSING, Code([LOAD, 0, LOAD, 1, ADD, RET], [], [], 2,
                                    2))
        if s == S_MISSING:
            return program(arg_call, [Site(N_ABSENT, 1)], [obj])
        world.arrays.append([fix(6)])
        return program([CONST, 1, CONST, 2, SPLAT, 0], [Site(N_ABSENT, 0)],
                       [obj, 2])
    assert s == S_BACK
    define(OBJ, N_BUMP, bump_by(3))
    world.host[(OBJ, N_BACK)] = H_BACK
    return program(arg_call, [Site(N_BACK, 1)], [obj])


S_STALE = 100

run_a_by_hand = make_guest_a(calls_a_by_hand)
run_a_pipeline = make_guest_a(calls_a_pipeline)


def checksum(v):
    h = num(v)
    for x in world.log:
        h = (h * 31 + x) & 0xffffffff
    return h


def start(code, n):
    frame = Frame(code, NIL, None, None)
    frame.set_local(0, fix(0))
    frame.set_local(1, fix(n))
    frame.set_local(2, fix(0))
    return frame


def run_one(which, s, n):
    world.reset()
    Hosts.clear()
    code = setup_a(s)
    frame = start(code, n)
    if which:
        v = run_a_pipeline(code, frame)
    else:
        v = run_a_by_hand(code, frame)
    return checksum(v)


def check_all(n):
    bad = 0
    for s in range(A_SCENARIOS):
        want = run_one(0, s, n)
        got = run_one(1, s, n)
        print(A_NAMES[s], want, got)
        if want != got:
            bad += 1
    return bad


def entry_point(argv):
    if check_all(60):
        return 1
    return 0


def target(driver, args):
    return entry_point, None


class Traces(object):
    def __init__(self, entry, args):
        from rpython.jit.backend.llgraph import runner
        from rpython.jit.metainterp import compile, warmspot
        from rpython.rtyper.test.test_llinterp import (clear_tcache,
                                                       get_interpreter)
        self.interp, self.graph = get_interpreter(entry, args,
                                                  backendopt=False)
        clear_tcache()
        warmspot.jittify_and_run(self.interp, self.graph, args,
                                 graph_and_interp_only=True, backendopt=True,
                                 inline=True, listops=True,
                                 CPUClass=runner.LLGraphCPU)
        self.warmspot = warmspot
        self.sd = warmspot.pyjitpl._warmrunnerdesc.metainterp_sd
        self.compiled = []
        self.guards = {}
        send_loop = compile.send_loop_to_backend
        send_bridge = compile.send_bridge_to_backend

        def loop_sent(greenkey, driver, sd, loop, kind, *rest):
            self.compiled.append(self._trace(kind, loop.inputargs,
                                             loop.operations))
            return send_loop(greenkey, driver, sd, loop, kind, *rest)

        def bridge_sent(driver, sd, descr, inputargs, operations, *rest):
            self.compiled.append(self._trace(
                'bridge of %s' % (self.guards.get(descr),), inputargs,
                operations))
            return send_bridge(driver, sd, descr, inputargs, operations,
                               *rest)

        compile.send_loop_to_backend = loop_sent
        compile.send_bridge_to_backend = bridge_sent

    def run(self, *args):
        self.warmspot.reset_jit()
        self.compiled = []
        self.guards = {}
        v = self.interp.eval_graph(self.graph, list(args))
        return v, self.compiled

    def _resume(self, op):
        from rpython.jit.metainterp import resumecode
        storage = op.getdescr().get_resumestorage()
        reader = resumecode.Reader(storage.rd_numb)
        total = reader.next_item()
        fails = reader.next_item()
        reader.jump(reader.next_item())
        reader.jump(2 * reader.next_item())
        frames = []
        while reader.items_read < total:
            jitcode = self.sd.jitcodes[reader.next_item()]
            at = jitcode.get_live_vars_info(reader.next_item(),
                                            self.sd.op_live)
            info = self.sd.liveness_info
            live = ord(info[at]) + ord(info[at + 1]) + ord(info[at + 2])
            reader.jump(live)
            frames.append((jitcode.name, live))
        virtuals = len([v for v in storage.rd_virtuals or [] if v])
        return total, fails, virtuals, frames

    def _trace(self, kind, inputargs, operations):
        from rpython.jit.metainterp.history import ConstInt
        names = {}

        def show(box):
            if box is None:
                return '-'
            if box.is_constant():
                if isinstance(box, ConstInt):
                    v = box.getint()
                    return str(v) if isinstance(v, (int, long)) else 'A'
                return 'P'
            return names.setdefault(box, 'v%d' % len(names))

        for box in inputargs:
            show(box)
        ops = []
        guards = []
        for op in operations:
            name = op.getopname()
            if name == 'debug_merge_point':
                continue
            args = [show(op.getarg(i)) for i in range(op.numargs())]
            if name.startswith('call') or name.startswith('cond_call'):
                args[0] = self._callee(op.getarg(0))
            if name.endswith('_portal_frame'):
                args[0] = 'driver'
            resume = None
            if op.is_guard():
                resume = self._resume(op)
                self.guards[op.getdescr()] = (len(self.compiled), len(guards))
                guards.append((name, resume))
            ops.append((name, args, show(op) if op.type != 'v' else '',
                        resume))
        return ops, guards, kind

    def _callee(self, box):
        if not box.is_constant():
            return 'red'
        return str(box).split(' ')[-1]


def total_of(traces, prefix):
    return sum([len([op for op in ops if op[0].startswith(prefix)])
                for ops, guards, kind in traces])


def is_bridge(trace):
    return trace[2].startswith('bridge')


def without_frames(trace):
    return trace[2], [op[:3] for op in trace[0]]


def snapshot_size(traces):
    return sum([r[0] for ops, guards, kind in traces for name, r in guards])


def summary(traces):
    return (len([t for t in traces if not is_bridge(t)]),
            len([t for t in traces if is_bridge(t)]),
            sum([len(t[0]) for t in traces]),
            total_of(traces, 'guard'), total_of(traces, 'call'),
            total_of(traces, 'new'), snapshot_size(traces))


def compare(jit, names, first, n, verbose):
    differ = 0
    print('%-15s %-34s %-34s %s' % (
        'scenario', 'by hand: loop/br/ops/gd/call/new/snap', 'pipeline',
        'verdict'))
    for s in range(len(names)):
        want = run_one(first, s, n)
        v0, hand = jit.run(first, s, n)
        v1, pipe = jit.run(first + 1, s, n)
        assert v0 == want and v1 == want, (names[s], want, v0, v1)
        if hand == pipe:
            verdict = 'identical'
        elif [without_frames(t) for t in hand] == \
                [without_frames(t) for t in pipe]:
            verdict = 'same operations, resume data differs'
        else:
            verdict = 'DIFFERENT'
        if verdict != 'identical':
            differ += 1
            if verbose:
                show_difference(hand, pipe)
        print('%-15s %-34s %-34s %s' % (
            names[s], '/'.join(map(str, summary(hand))),
            '/'.join(map(str, summary(pipe))), verdict))
    return differ


def show_difference(hand, pipe):
    import difflib
    for i in range(max(len(hand), len(pipe))):
        a = [str(op) for op in [hand[i][2]] + hand[i][0]] \
            if i < len(hand) else []
        b = [str(op) for op in [pipe[i][2]] + pipe[i][0]] \
            if i < len(pipe) else []
        if a != b:
            print('trace', i)
            for line in difflib.unified_diff(a, b, lineterm='', n=2):
                print('   ', line)
            return


def check_jit(verbose):
    jit = Traces(run_one, [0, 0, 1])
    return compare(jit, A_NAMES, 0, 60, verbose)


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit('--verbose' in sys.argv)
    sys.exit(rc)
