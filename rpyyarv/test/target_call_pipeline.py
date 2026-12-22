from __future__ import print_function

try:
    from rpython.rlib.objectmodel import we_are_translated
except ImportError:
    def we_are_translated():
        return False

from rpyyarv.borrowed import make_borrowed_entry
from rpyyarv.call_pipeline import (Catch, Window, answer, enter, given,
                                   make_call_pipeline, make_ladder_policy,
                                   now, settle, sure, take)
from rpyyarv.host_crossing import make_crossing
from rpyyarv.leaf_callee import (LEAF_NONE, LeafOps, make_leaf_callee,
                                 make_leaf_classifier)
from rpyyarv.rlib import (JitDriver, always_inline, dont_look_inside,
                          elidable, hint, isconstant, promote, specialize,
                          unroll_safe, unrolling_iterable, we_are_jitted)
from rpyyarv.site_cases import Case, make_case_table
from rpyyarv.site_resolution import make_site_resolver
from rpyyarv.specialization import make_ladder
from rpyyarv.virtual import copy_slots, make_stack_call, short_slots

MISS = -8
SENTINEL = -36
NULL = 0
FIX = 1
NIL = 2
UNBOUND = 0

(CONST, SELF, LOAD, STORE, GETF, SETF, DUP, BRT, BRF, JUMP, ADD, LT, PICK,
 SEND, SPLAT, YIELD, BREAK, RET, POP) = range(19)
WIDTH = [1, 0, 1, 1, 1, 1, 0, 1, 1, 1, 0, 0, 1, 1, 1, 0, 0, 0, 0]

(N_ADD, N_LT, N_GET, N_MEMO, N_BUMP, N_TWICE, N_SAME, N_HALF, N_SETL,
 N_ABSENT, N_MISSING, N_SUM, N_LOG, N_RAISE, N_TRY, N_TICK, N_EACH, N_YIELD,
 N_SECRET, N_BACK, N_PASS, N_NEXT, N_RADD, N_GT) = range(1, 25)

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
FUNCTION, OBJ, OTHER = 10, 11, 12
PICKED_CLASS = 20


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
        self.trips = 0
        self.first = 0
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


def arity_error(argc, code):
    return fix(5000 + argc * 10 + code.nparams)


def open_depth():
    d = world.depth
    world.depth = d + 1
    return d


def close_depth(d):
    world.depth = d


def make_run(G, make_calls, unwinds):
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
            elif op == DUP:
                frame.push(frame.peek(0))
            elif op == POP:
                frame.pop()
            elif op == BRT or op == BRF:
                if truthy(frame.pop()) == (op == BRT):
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
                callee = Frame(block.code, block.self_val, None, block)
                callee.set_local(0, frame.pop())
                frame.push(run(block.code, callee))
            elif op == BREAK:
                raise BlockBreak(frame.own, frame.pop())
            else:
                if op == ADD or op == LT:
                    b = frame.peek(0)
                    a = frame.peek(1)
                    if a & b & 1:
                        frame.pop()
                        frame.pop()
                        if op == ADD:
                            frame.push(a + b - 1)
                        else:
                            frame.push(fix(1) if a < b else NIL)
                        continue
                if unwinds:
                    try:
                        v = send(code, frame, op, i)
                    except GuestError as e:
                        if code.rescue < 0:
                            raise
                        drop(frame, 0)
                        pc = code.rescue
                        v = e.value
                else:
                    v = send(code, frame, op, i)
                    if v == NULL:
                        if code.rescue < 0:
                            return NULL
                        drop(frame, 0)
                        pc = code.rescue
                        v = take_error()
                frame.push(v)

    G.run = staticmethod(run)
    invoke, splat_invoke, op_send, callback = make_calls(G)

    def send(code, frame, op, i):
        if op == ADD:
            return op_send(frame, N_ADD, N_RADD)
        if op == LT:
            return op_send(frame, N_LT, N_GT)
        if op == SEND:
            return invoke(frame, code.sites[i])
        return splat_invoke(frame, code.sites[i])

    return run, callback


def make_fail(failed):
    def fail(cause, value):
        world.cause = cause
        world.value = value
        return failed
    return fail


def take_error():
    world.cause = CAUSE_NONE
    return world.value


def make_host(G):
    def body_of(body, recv, name, args, block):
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
                return G.fail(CAUSE_RAISE, fix(num(a) * 10))
            return a
        if body == H_NEXT:
            if num(a) & 1:
                return G.fail(CAUSE_LOOKUP, fix(405))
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
            return G.enter_from_host(lookup(class_of(recv), N_BUMP), recv,
                                     args, None, 0)
        assert body == H_EACH
        total = 0
        for j in range(3):
            v = G.call_back(block, a, j)
            if v == G.failed:
                return v
            total += num(v)
        return fix(total)

    def generic(recv, name, args, block):
        if G.enter_shadow is not None:
            function = instance_find(recv, name)
            if function != 0:
                return G.enter_shadow(function, args)
        key = class_of(recv)
        body = world.host.get((key, name), -1)
        if body >= 0:
            return body_of(body, recv, name, args, block)
        m = world.methods.get((key, name), None)
        if m is not None:
            if m.private:
                note(8000 + name)
                return G.fail(CAUSE_RAISE, fix(403))
            return G.enter_from_host(m, recv, args, block, 0)
        m = world.methods.get((key, N_MISSING), None)
        if m is not None:
            return G.enter_from_host(m, recv, args, block, name)
        note(8500 + name)
        return G.fail(CAUSE_LOOKUP, fix(404))

    @dont_look_inside
    def generic_words(recv, name, a, b, c, n, block):
        return generic(recv, name, [a, b, c][:n], block)

    @dont_look_inside
    def generic_list(recv, name, args, block):
        return generic(recv, name, args, block)

    @dont_look_inside
    def entry(recv, target, a, b, c, n):
        return body_of(target.handle - 1, recv, target.name, [a, b, c][:n],
                       None)

    @dont_look_inside
    def try_entry(recv, target, a):
        if num(a) & 3 == 0:
            return MISS
        return body_of(target.handle - 1, recv, target.name, [a], None)

    return generic_words, generic_list, entry, try_entry


def find_method(site, name, key):
    return lookup(key, name)


def absent(frame, site, name, at, args, recv, key, target, extra):
    return target is None


def host_of(frame, site, name, at, args, recv, key, target, extra):
    return host_entry(key, name)


def host_words(frame, site, name, at, args, recv, key, host, extra):
    a, b, c = short_slots(frame, at + 1, args)
    return recv, host, a, b, c, args


def few(frame, site, name, at, args, recv, key, target, extra):
    return args <= 3


def words(frame, site, name, at, args, recv, key, target, extra):
    a, b, c = short_slots(frame, at + 1, args)
    return recv, name, a, b, c, args, extra


def copied(frame, site, name, at, args, recv, key, target, extra):
    return recv, name, copy_slots(frame, at + 1, args), extra


def listed(frame, site, name, at, args, recv, key, target, extra):
    return recv, name, args, extra


FROM_SLOTS = Window(slots_at, receiver, class_of, drop)
FROM_LIST = Window(listed_at, receiver, class_of, drop)
FROM_HOST = Window(lambda argv, argc: 0, lambda argv, at: 0,
                   lambda recv: 0, lambda argv, at: None)
by_ladder = make_ladder_policy(Ladder)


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


def make_generic_send(call_words, call_list):
    @always_inline
    def generic_send(frame, site, recv, at, name, argc, block):
        if argc <= 3:
            a, b, c = short_slots(frame, at + 1, argc)
            drop(frame, at)
            return call_words(site, block, recv, name, a, b, c, argc, block)
        args = copy_slots(frame, at + 1, argc)
        drop(frame, at)
        return call_list(site, block, recv, name, args, block)
    return generic_send


def make_host_call(G):
    @always_inline
    def call_words(recv, host, a, b, c, argc, mode):
        return G.entry(recv, host, a, b, c, argc)

    def call_list(recv, host, args, mode):
        return G.generic_list(recv, host.name, args, None)

    return make_stack_call(drop, call_list, call_words)


@always_inline
def block_of(frame, site):
    if site.blockarg:
        return frame.block
    if site.block_code is not None:
        return Block(site.block_code, frame.self_val)
    return None


def make_guest_a(make_calls):
    class G(object):
        failed = SENTINEL
        fail = staticmethod(make_fail(SENTINEL))
        enter_shadow = None

    @specialize.argtype(1)
    def bind_method(frame, args, at, recv, code, block, name):
        first = 0 if name == UNBOUND else 1
        argc = count(args) + first
        if argc != code.nparams:
            raise GuestError(arity_error(argc, code))
        callee = Frame(code, recv, block, None)
        if first:
            callee.set_local(0, fix(name))
        fill(frame, args, at, callee, first)
        return callee

    @specialize.arg(0)
    def enveloped(enter, *args):
        try:
            return enter(*args)
        except BlockBreak as e:
            world.parked = e
            return G.fail(CAUSE_UNWIND, NIL)
        except GuestError as e:
            return G.fail(CAUSE_RAISE, e.value)

    def enter_method(method, recv, args, block, name):
        code = method.code
        return run(code, bind_method(None, args, 0, recv, code, block, name))

    def enter_from_host(method, recv, args, block, name):
        return enveloped(enter_method, method, recv, args, block, name)

    def call_back(block, function, j):
        world.handles.append(block)
        v = enveloped(callback, len(world.handles) - 1,
                      [fix(j), fix(100), fix(200)], 3)
        world.handles.pop()
        return v

    def fault(name):
        cause = world.cause
        value = take_error()
        if cause == CAUSE_UNWIND:
            raise world.parked
        raise GuestError(value)

    def crossed(entry):
        return make_crossing(entry, fault, SENTINEL, open_depth, close_depth)

    G.enter_from_host = staticmethod(enter_from_host)
    G.call_back = staticmethod(call_back)
    cross_words, cross_list, cross_entry, cross_try = [
        crossed(entry) for entry in make_host(G)]

    def generic(recv, name, a, b, c, n, block):
        return cross_words(name, recv, name, a, b, c, n, block)

    def generic_list(recv, name, args, block):
        return cross_list(name, recv, name, args, block)

    @always_inline
    def entry(recv, target, a, b, c, n):
        return cross_entry(target.name, recv, target, a, b, c, n)

    @always_inline
    def try_entry(recv, target, a):
        return cross_try(target.name, recv, target, a)

    def _same(a, b):
        return fix(1) if a == b else NIL

    def _half(a):
        return MISS if num(a) & 1 else fix(num(a) >> 1)

    def _answered(frame, at, v, key):
        drop(frame, at)
        return v

    natives = make_case_table(
        [Case(N_SAME, _same, argc=1, needs=[FIX], sure=True),
         Case(N_HALF, _half, argc=0, needs=[FIX])],
        MISS, lambda code, key: key == code, None,
        lambda frame, at, i, key: frame.slots[at + i], _answered)

    def open_block(block, ctx):
        return Frame(block.code, block.self_val, None, block)

    def run_block(block, frame):
        return run(block.code, frame)

    def enter_list(block, args, flag, ctx):
        frame = open_block(block, ctx)
        frame.set_local(0, fix(len(args)))
        return run_block(block, frame)

    G.bind_method = staticmethod(bind_method)
    G.natives = staticmethod(natives)
    G.generic = staticmethod(generic)
    G.generic_list = staticmethod(generic_list)
    G.entry = staticmethod(entry)
    G.try_entry = staticmethod(try_entry)
    G.enter_block = staticmethod(make_borrowed_entry(
        lambda argv, i: argv[i], lambda argv, argc: argv[:argc],
        lambda block, argc, flag: block.code.nparams, open_block,
        lambda frame, i, w: frame.set_local(i, w), run_block, enter_list))
    run, callback = make_run(G, make_calls, True)
    return run


def find_missing(key, name):
    if host_entry(key, name) is not None:
        return None
    method = lookup(key, N_MISSING)
    return None if method is None else method.code


def is_visible(site, target):
    return target is not None and (
        not target.private or (site is not None and site.fcall))


def is_declining(host, argc):
    return host.handle == H_TRY + 1 and argc == 1


def calls_a_by_hand(G):
    def catching(call):
        @always_inline
        def caught(site, block, *args):
            if block is None or site.blockarg:
                return call(*args)
            try:
                return call(*args)
            except BlockBreak as e:
                if e.block is not block:
                    raise
                return e.value
        return caught

    run = catching(G.run)
    generic_list = catching(G.generic_list)
    generic_send = make_generic_send(catching(G.generic), generic_list)
    host_call = make_host_call(G)

    @always_inline
    @specialize.argtype(2)
    def enter_code(frame, site, args, at, recv, code, block, name):
        callee = G.bind_method(frame, args, at, recv, code, block, name)
        drop(frame, at)
        return run(site, block, code, callee)

    @always_inline
    def enter_slots(frame, site, argc, at, recv, code, block):
        kind = code.leaf_kind
        if kind != LEAF_NONE and argc == code.nparams and \
                leaf_admits(kind, recv):
            first = frame.slots[at + 1] if argc > 0 else NIL
            v = leaf_answer(kind, code.leaf_operand, code.consts, recv, first)
            if leaf_holds(kind, v):
                drop(frame, at)
                return v
        return enter_code(frame, site, argc, at, recv, code, block, UNBOUND)

    @always_inline
    def invoke(frame, site):
        block = block_of(frame, site)
        name = site.name
        argc = site.argc
        at = slots_at(frame, argc)
        recv = frame.slots[at]
        key, target, fixed = site_lookup(site, name, class_of(recv))
        if target is not None:
            if is_visible(site, target):
                return enter_slots(frame, site, argc, at, recv, target.code,
                                   block)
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
                code = find_missing(key, name)
                if code is not None:
                    return enter_code(frame, site, argc, at, recv, code,
                                      block, name)
                if block is None:
                    host = host_entry(key, name)
                    if host is not None:
                        if not is_declining(host, argc):
                            return host_call(frame, recv, at, host, argc, 0)
                        v = G.try_entry(recv, host, frame.slots[at + 1])
                        if v != MISS:
                            drop(frame, at)
                            return v
        return generic_send(frame, site, recv, at, name, argc, block)

    @always_inline
    def splat_invoke(frame, site):
        name = site.name
        args = splat_args(frame.peek(0))
        block = block_of(frame, site)
        at = listed_at(frame, args)
        recv = frame.slots[at]
        key, target, fixed = site_lookup(site, name, class_of(recv))
        if is_visible(site, target):
            return enter_code(frame, site, args, at, recv, target.code,
                              block, UNBOUND)
        key = promote(key)
        if target is None:
            code = find_missing(key, name)
            if code is not None:
                return enter_code(frame, site, args, at, recv, code, block,
                                  name)
        drop(frame, at)
        return generic_list(site, block, recv, name, args, block)

    @always_inline
    def op_send(frame, name, reflected):
        at = slots_at(frame, 1)
        recv = frame.slots[at]
        key = promote(class_of(recv))
        target = lookup(key, name)
        if target is not None:
            if is_visible(None, target):
                return enter_slots(frame, None, 1, at, recv, target.code,
                                   None)
        else:
            host = host_entry(key, name)
            if host is not None:
                return host_call(frame, recv, at, host, 1, 0)
        return generic_send(frame, None, recv, at, name, 1, None)

    def callback(handle, argv, argc):
        return G.enter_block(world.handles[handle], argv, argc, 0, None)

    return invoke, splat_invoke, op_send, callback


def calls_a_pipeline(G, broken=()):
    def visible(frame, site, name, at, args, recv, key, target, block):
        return is_visible(site, target)

    def is_leaf(frame, site, name, at, args, recv, key, target, block):
        if not is_visible(site, target):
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

    def bind_method(frame, site, name, at, args, recv, key, target, block):
        code = target.code
        return code, G.bind_method(frame, args, at, recv, code, block,
                                   UNBOUND)

    def missing(frame, site, name, at, args, recv, key, target, block):
        return find_missing(key, name)

    def bind_missing(frame, site, name, at, args, recv, key, code, block):
        return code, G.bind_method(frame, args, at, recv, code, block, name)

    def natives(frame, site, name, at, args, recv, key, target, block):
        return G.natives(name, args, site, frame, at, key)

    def sets_local(frame, site, name, at, args, recv, key, target, block):
        return target is None and name == N_SETL and args == 1

    def set_local(frame, site, name, at, args, recv, key, target, block):
        v = frame.slots[at + 1]
        frame.set_local(3, v)
        drop(frame, at)
        return v

    def unblocked(frame, site, name, at, args, recv, key, target, block):
        return block is None and args <= 3

    def ready_host(frame, site, name, at, args, recv, key, target, block):
        host = host_entry(key, name)
        return None if host is None or is_declining(host, args) else host

    def declining_host(frame, site, name, at, args, recv, key, target, block):
        host = host_entry(key, name)
        return host if host is not None and is_declining(host, args) else None

    def try_host(frame, site, name, at, args, recv, key, host, block):
        return G.try_entry(recv, host, frame.slots[at + 1])

    written = Catch(BlockBreak,
                    lambda site, block: block is not None and
                    not site.blockarg,
                    lambda e, site, block: e.block is block,
                    lambda e: e.value)

    invoke_from = make_call_pipeline(FROM_SLOTS, by_ladder, find_method, [
        answer(leaf, is_leaf, holds=leaf_held),
        enter(bind_method, G.run, visible, catch=written)] + list(broken) + [
        take(natives, absent, keyed=True),
        take(set_local, sets_local, holds=sure),
        enter(bind_missing, G.run, absent, missing, written, keyed=True),
        enter(host_words, G.entry, unblocked, ready_host, keyed=True),
        answer(try_host, unblocked, declining_host, keyed=True),
        enter(words, G.generic, few, catch=written),
        enter(copied, G.generic_list, catch=written)], MISS)

    splat_from = make_call_pipeline(FROM_LIST, by_ladder, find_method, [
        enter(bind_method, G.run, visible, catch=written),
        settle(),
        enter(bind_missing, G.run, absent, missing, written),
        enter(listed, G.generic_list, catch=written)], MISS)

    operate_from = make_call_pipeline(FROM_SLOTS, now, find_method, [
        answer(leaf, is_leaf, holds=leaf_held),
        enter(bind_method, G.run, visible),
        enter(host_words, G.entry, None, host_of),
        enter(words, G.generic, few),
        enter(copied, G.generic_list)], MISS)

    @always_inline
    def invoke(frame, site):
        return invoke_from(frame, site, site.name, site.argc,
                           block_of(frame, site))

    @always_inline
    def splat_invoke(frame, site):
        return splat_from(frame, site, site.name, splat_args(frame.peek(0)),
                          block_of(frame, site))

    @always_inline
    def op_send(frame, name, reflected):
        return operate_from(frame, None, name, 1, None)

    def enter_block(argv, site, handle, at, argc, recv, key, block, extra):
        return G.enter_block(block, argv, argc, 0, None)

    enter_from = make_call_pipeline(
        FROM_HOST, given, lambda site, handle, key: world.handles[handle],
        [take(enter_block, holds=sure)], MISS)

    def callback(handle, argv, argc):
        return enter_from(argv, None, handle, argc, None)

    return invoke, splat_invoke, op_send, callback


def notes_then_misses(frame, site, name, at, args, recv, key, target, block):
    note(1234)
    return MISS


def drops_then_misses(frame, site, name, at, args, recv, key, target, block):
    drop(frame, at)
    return MISS


def broken_by(producer):
    return lambda G: calls_a_pipeline(G, [answer(producer)])


@elidable
def _has_dict(key, epoch):
    return world.has_dict[key]


@dont_look_inside
def instance_find(recv, name):
    return world.dicts.get((recv, name), 0)


@elidable
def code_of(function):
    return world.funcs[num(world.fields[num(function) * 4])]


def find_shadow(recv, key, name):
    if isconstant(key) and not _has_dict(key, world.epoch):
        return None
    function = instance_find(recv, name)
    if function == 0:
        return None
    return code_of(promote(function))


def make_guest_b(make_calls):
    class G(object):
        failed = NULL
        fail = staticmethod(make_fail(NULL))

    def bad_arity(argc, code):
        return G.fail(CAUSE_RAISE, arity_error(argc, code))

    @specialize.argtype(1)
    def bind_function(frame, args, at, code):
        callee = Frame(code, NIL, None, None)
        fill(frame, args, at, callee, 0)
        return callee

    @specialize.argtype(1)
    def bind_method(frame, args, at, recv, code):
        callee = Frame(code, NIL, None, None)
        callee.set_local(0, recv)
        fill(frame, args, at, callee, 1)
        return callee

    def enter_shadow(function, args):
        return callback(function, args, len(args))

    def enter_from_host(method, recv, args, block, name):
        code = method.code
        if len(args) + 1 != code.nparams:
            return bad_arity(len(args) + 1, code)
        return run(code, bind_method(None, args, 0, recv, code))

    def call_back(block, function, j):
        return callback(function, [fix(j), fix(100)], 2)

    G.enter_shadow = staticmethod(enter_shadow)
    G.enter_from_host = staticmethod(enter_from_host)
    G.call_back = staticmethod(call_back)
    generic, generic_list, entry, try_entry = make_host(G)

    @dont_look_inside
    def unsupported(name):
        note(8700 + name)
        return G.fail(CAUSE_RAISE, fix(407))

    G.bad_arity = staticmethod(bad_arity)
    G.bind_function = staticmethod(bind_function)
    G.bind_method = staticmethod(bind_method)
    G.generic = staticmethod(generic)
    G.generic_list = staticmethod(generic_list)
    G.entry = staticmethod(entry)
    G.try_entry = staticmethod(try_entry)
    G.unsupported = staticmethod(unsupported)
    run, callback = make_run(G, make_calls, False)
    return run


@always_inline
def or_default(site, v):
    if site.default and v == NULL and world.cause == CAUSE_LOOKUP:
        take_error()
        return fix(-1)
    return v


def calls_b_by_hand(G):
    def plain(call):
        return always_inline(lambda site, block, *args: call(*args))

    generic_send = make_generic_send(plain(G.generic), plain(G.generic_list))
    host_call = make_host_call(G)

    @always_inline
    @specialize.argtype(1)
    def enter_function(frame, args, at, code):
        argc = count(args)
        if argc != code.nparams:
            drop(frame, at)
            return G.bad_arity(argc, code)
        callee = G.bind_function(frame, args, at, code)
        drop(frame, at)
        return G.run(code, callee)

    @always_inline
    @specialize.argtype(1)
    def enter_method(frame, args, at, recv, code):
        argc = count(args) + 1
        if argc != code.nparams:
            drop(frame, at)
            return G.bad_arity(argc, code)
        callee = G.bind_method(frame, args, at, recv, code)
        drop(frame, at)
        return G.run(code, callee)

    @always_inline
    def send_slots(frame, site):
        name = site.name
        argc = site.argc
        at = slots_at(frame, argc)
        recv = frame.slots[at]
        key, target, fixed = site_lookup(site, name, class_of(recv))
        shadow = find_shadow(recv, key, name)
        if shadow is not None:
            return enter_function(frame, argc, at, shadow)
        if target is not None:
            return enter_method(frame, argc, at, recv, target.code)
        if name == N_SAME and argc == 1:
            v = fix(1) if recv == frame.slots[at + 1] else NIL
            drop(frame, at)
            return v
        if fixed:
            host = host_entry(key, name)
            if host is not None:
                return host_call(frame, recv, at, host, argc, 0)
        return generic_send(frame, site, recv, at, name, argc, None)

    @always_inline
    def send_list(frame, site):
        name = site.name
        args = splat_args(frame.peek(0))
        at = listed_at(frame, args)
        recv = frame.slots[at]
        key, target, fixed = site_lookup(site, name, class_of(recv))
        shadow = find_shadow(recv, key, name)
        if shadow is not None:
            return enter_function(frame, args, at, shadow)
        if target is not None:
            return enter_method(frame, args, at, recv, target.code)
        drop(frame, at)
        return G.generic_list(recv, name, args, None)

    @always_inline
    def invoke(frame, site):
        return or_default(site, send_slots(frame, site))

    @always_inline
    def splat_invoke(frame, site):
        return or_default(site, send_list(frame, site))

    @always_inline
    def op_send(frame, name, reflected):
        at = slots_at(frame, 1)
        recv = frame.slots[at]
        key = promote(class_of(recv))
        target = lookup(key, name)
        if target is not None:
            code = target.code
            v = G.run(code, G.bind_method(frame, 1, at, recv, code))
            if v != MISS:
                drop(frame, at)
                return v
        else:
            host = host_entry(key, name)
            if host is not None:
                v = G.try_entry(recv, host, frame.slots[at + 1])
                if v != MISS:
                    drop(frame, at)
                    return v
        other = frame.slots[at + 1]
        target = lookup(promote(class_of(other)), reflected)
        drop(frame, at)
        if target is None:
            return G.unsupported(name)
        code = target.code
        return G.run(code, G.bind_method(None, [recv], 0, other, code))

    def callback(function, argv, argc):
        code = code_of(function)
        if argc != code.nparams:
            return G.bad_arity(argc, code)
        return G.run(code, G.bind_function(None, argv, 0, code))

    return invoke, splat_invoke, op_send, callback


def calls_b_pipeline(G):
    @always_inline
    def run_bound(code, callee, argc):
        if callee is None:
            return G.bad_arity(argc, code)
        return G.run(code, callee)

    def shadow(frame, site, name, at, args, recv, key, target, extra):
        return find_shadow(recv, key, name)

    def bind_function(frame, site, name, at, args, recv, key, code, extra):
        argc = count(args)
        if argc != code.nparams:
            return code, None, argc
        return code, G.bind_function(frame, args, at, code), argc

    def found(frame, site, name, at, args, recv, key, target, extra):
        return target is not None

    def bind_method(frame, site, name, at, args, recv, key, target, extra):
        code = target.code
        argc = count(args) + 1
        if argc != code.nparams:
            return code, None, argc
        return code, G.bind_method(frame, args, at, recv, code), argc

    def is_same(frame, site, name, at, args, recv, key, target, extra):
        return name == N_SAME and args == 1

    def same(frame, site, name, at, args, recv, key, target, extra):
        return fix(1) if recv == frame.slots[at + 1] else NIL

    def try_method(frame, site, name, at, args, recv, key, target, extra):
        code = target.code
        return G.run(code, G.bind_method(frame, args, at, recv, code))

    def try_host(frame, site, name, at, args, recv, key, host, extra):
        return G.try_entry(recv, host, frame.slots[at + 1])

    def reflect(frame, site, name, at, args, recv, key, target, reflected):
        return lookup(promote(class_of(frame.slots[at + 1])), reflected)

    def bind_reflected(frame, site, name, at, args, recv, key, target, extra):
        code = target.code
        return code, G.bind_method(None, [recv], 0, frame.slots[at + 1], code)

    def named(frame, site, name, at, args, recv, key, target, extra):
        return (name,)

    send_from = make_call_pipeline(FROM_SLOTS, by_ladder, find_method, [
        enter(bind_function, run_bound, None, shadow),
        enter(bind_method, run_bound, found),
        answer(same, is_same, holds=sure),
        enter(host_words, G.entry, few, host_of, keyed=True),
        enter(words, G.generic, few),
        enter(copied, G.generic_list)], MISS)

    splat_from = make_call_pipeline(FROM_LIST, by_ladder, find_method, [
        enter(bind_function, run_bound, None, shadow),
        enter(bind_method, run_bound, found),
        enter(listed, G.generic_list)], MISS)

    operate_from = make_call_pipeline(FROM_SLOTS, now, find_method, [
        answer(try_method, found),
        answer(try_host, absent, host_of),
        enter(bind_reflected, G.run, None, reflect),
        enter(named, G.unsupported)], MISS)

    enter_from = make_call_pipeline(
        FROM_HOST, given, lambda site, function, key: code_of(function),
        [enter(bind_function, run_bound)], MISS)

    @always_inline
    def invoke(frame, site):
        return or_default(site, send_from(frame, site, site.name, site.argc,
                                          None))

    @always_inline
    def splat_invoke(frame, site):
        return or_default(site, splat_from(frame, site, site.name,
                                           splat_args(frame.peek(0)), None))

    @always_inline
    def op_send(frame, name, reflected):
        return operate_from(frame, None, name, 1, reflected)

    def callback(function, argv, argc):
        return enter_from(None, None, function, argv, None)

    return invoke, splat_invoke, op_send, callback


class Scenario(object):
    _immutable_fields_ = ['name', 'guests', 'setup', 'want_a', 'want_b']

    def __init__(self, name, guests, setup, want_a, want_b):
        self.name = name
        self.guests = guests
        self.setup = setup
        self.want_a = want_a
        self.want_b = want_b


SCENARIOS = []
GUEST_A, GUEST_B, BOTH = 1, 2, 3


def scenario(name, guests, want=-1, want_b=-1):
    def register(setup):
        SCENARIOS.append(Scenario(name, guests, setup, want,
                                  want if want_b < 0 else want_b))
        return setup
    return register


def program(body, sites, consts):
    code = [LOAD, 0, LOAD, 1, LT, BRF, 0] + body
    rescue = len(code)
    code = code + [LOAD, 2, ADD, STORE, 2, LOAD, 0, CONST, 0, ADD, STORE, 0,
                   JUMP, 0]
    code[6] = len(code)
    code = code + [LOAD, 2, RET]
    return Code(code, [fix(1)] + consts, sites, 0, 5, rescue)


def one_call(site, consts):
    return program([CONST, 1, LOAD, 0, SEND, 0], [site], consts)


def function(ops, nparams, consts, sites):
    return Code(ops + [RET], consts, sites, nparams, max(nparams, 2))


def method(ops, consts, sites):
    return function(ops, world.first + 1, consts, sites)


def bump_by(k):
    return method([LOAD, world.first, CONST, 0, ADD], [fix(k)], [])


def define(key, name, code, private=False):
    world.methods[(key, name)] = Method(code, private)


def new_function(code):
    world.funcs.append(code)
    return world.new(FUNCTION, fix(len(world.funcs) - 1))


def shadow_by(recv, k):
    world.has_dict[class_of(recv)] = True
    world.dicts[(recv, N_BUMP)] = new_function(
        function([LOAD, 0, CONST, 0, ADD], 1, [fix(k)], []))


def picked(classes):
    for i in range(16):
        world.picks[i] = world.new(PICKED_CLASS + i % classes, fix(i))
    return program([LOAD, 0, PICK, 15, LOAD, 0, SEND, 0], [Site(N_BUMP, 1)],
                   [])


@scenario('mono', BOTH, 2130)
def mono(obj):
    define(OBJ, N_BUMP, bump_by(3), True)
    this = [LOAD, 0] if world.first else [SELF]
    define(OBJ, N_TWICE, method(this + this + [LOAD, world.first, SEND, 0,
                                               SEND, 0],
                                [], [Site(N_BUMP, 1, True)]))
    return one_call(Site(N_TWICE, 1), [obj])


@scenario('leaf', GUEST_A, 300)
def leaf_getter(obj):
    define(OBJ, N_GET, function([GETF, 0], 0, [], []))
    return program([CONST, 1, SEND, 0], [Site(N_GET, 0)], [obj])


@scenario('memo', GUEST_A)
def leaf_memo(obj):
    define(PICKED_CLASS, N_MEMO,
           function([GETF, 0, DUP, BRT, 8, POP, CONST, 0], 0, [fix(9)], []))
    picked(1)
    for i in range(8):
        field_set(world.picks[2 * i], 0, NIL)
    return program([LOAD, 0, PICK, 15, SEND, 0], [Site(N_MEMO, 0)], [])


@scenario('native', GUEST_A)
def native(obj):
    world.host[(FIX, N_HALF)] = H_HALF
    return program([LOAD, 0, CONST, 1, SEND, 0, POP, LOAD, 0, SEND, 1],
                   [Site(N_SAME, 1), Site(N_HALF, 0)], [fix(7)])


@scenario('same', GUEST_B, 1)
def same(obj):
    return program([LOAD, 0, CONST, 1, SEND, 0, BRF, 19, CONST, 0, JUMP, 21,
                    CONST, 2], [Site(N_SAME, 1)], [fix(7), fix(0)])


@scenario('frame', GUEST_A, 3540)
def writes_frame(obj):
    return program([CONST, 1, LOAD, 0, SEND, 0, LOAD, 3, ADD],
                   [Site(N_SETL, 1)], [obj])


@scenario('host', BOTH)
def host_direct(obj):
    world.host[(OBJ, N_SUM)] = H_SUM
    world.host[(OBJ, N_LOG)] = H_LOG
    return program([CONST, 1, CONST, 1, LOAD, 0, SEND, 1, CONST, 0, SEND, 0],
                   [Site(N_SUM, 2), Site(N_LOG, 1)], [obj])


@scenario('decline', GUEST_A)
def host_declines(obj):
    world.host[(OBJ, N_TRY)] = H_TRY
    return one_call(Site(N_TRY, 1), [obj])


@scenario('raise', BOTH)
def host_raises(obj):
    world.host[(OBJ, N_RAISE)] = H_RAISE
    return one_call(Site(N_RAISE, 1), [obj])


@scenario('propagate', BOTH)
def raises_through_guest(obj):
    world.host[(OBJ, N_RAISE)] = H_RAISE
    this = [LOAD, 0] if world.first else [SELF]
    define(OBJ, N_PASS, method(this + [LOAD, world.first, SEND, 0, CONST, 0,
                                       ADD], [fix(1)], [Site(N_RAISE, 1)]))
    return one_call(Site(N_PASS, 1), [obj])


@scenario('arity', BOTH, 60 * 5021, 60 * 5032)
def wrong_arity(obj):
    define(OBJ, N_BUMP, bump_by(3))
    return program([CONST, 1, LOAD, 0, LOAD, 0, SEND, 0], [Site(N_BUMP, 2)],
                   [obj])


@scenario('private', GUEST_A)
def private_method(obj):
    define(OBJ, N_SECRET, bump_by(3), True)
    return one_call(Site(N_SECRET, 1), [obj])


@scenario('default', GUEST_B, 840)
def error_to_default(obj):
    world.host[(OBJ, N_NEXT)] = H_NEXT
    return one_call(Site(N_NEXT, 1, default=True), [obj])


@scenario('absent', BOTH)
def nothing_found(obj):
    return one_call(Site(N_ABSENT, 1, default=True), [obj])


@scenario('operator', BOTH, 60 * 4 + 1770)
def operator_method(obj):
    define(OBJ, N_ADD, bump_by(4))
    return program([CONST, 1, LOAD, 0, ADD], [], [obj])


@scenario('operator-host', BOTH)
def operator_host(obj):
    world.host[(OBJ, N_LT)] = H_TRY
    return program([CONST, 1, LOAD, 0, LT], [], [obj])


@scenario('reflect', GUEST_B)
def operator_reflects(obj):
    other = world.new(OTHER, fix(6))
    world.host[(OBJ, N_LOG)] = H_LOG
    world.host[(OTHER, N_SUM)] = H_SUM
    define(OBJ, N_ADD, method([LOAD, 0, CONST, 0, SEND, 0, POP, CONST, 1],
                              [fix(3), MISS], [Site(N_LOG, 1)]))
    define(OTHER, N_RADD, method([LOAD, 0, LOAD, 1, SEND, 0], [],
                                 [Site(N_SUM, 1)]))
    return program([CONST, 1, CONST, 2, ADD], [], [obj, other])


@scenario('splat', BOTH)
def splat(obj):
    define(OBJ, N_BUMP, bump_by(3))
    world.host[(OBJ, N_SUM)] = H_SUM
    world.arrays.append([fix(6)])
    world.arrays.append([fix(6), fix(7)])
    return program([CONST, 1, CONST, 2, SPLAT, 0, CONST, 1, CONST, 3, SPLAT,
                    1, ADD], [Site(N_BUMP, 0), Site(N_SUM, 0)], [obj, 2, 4])


@scenario('splat-shadow', GUEST_B)
def splat_shadow(obj):
    shadow_by(obj, 700)
    return splat(obj)


@scenario('shadow', GUEST_B, 1770 + 60 * 700)
def shadowed(obj):
    define(PICKED_CLASS, N_BUMP, bump_by(3))
    code = picked(1)
    for i in range(16):
        shadow_by(world.picks[i], 700)
    return code


@scenario('shadow-mixed', GUEST_B, 1770 + 30 * 703)
def sometimes_shadowed(obj):
    define(PICKED_CLASS, N_BUMP, bump_by(3))
    code = picked(1)
    for i in range(8):
        shadow_by(world.picks[2 * i + 1], 700)
    return code


def own_methods(classes):
    for i in range(classes):
        define(PICKED_CLASS + i, N_BUMP, bump_by(i))
    return picked(classes)


@scenario('poly', BOTH)
def poly(obj):
    return own_methods(3)


@scenario('mega-own', BOTH)
def mega_own(obj):
    return own_methods(8)


@scenario('mega-shared', BOTH, 1950)
def mega_shared(obj):
    shared = Method(bump_by(3))
    for i in range(8):
        world.methods[(PICKED_CLASS + i, N_BUMP)] = shared
    return picked(8)


@scenario('mega-shadow', GUEST_B)
def mega_shadow(obj):
    code = mega_shared(obj)
    for i in range(6):
        shadow_by(world.picks[3 * i], 700)
    return code


@scenario('mega-host', BOTH)
def mega_host(obj):
    for i in range(8):
        world.host[(PICKED_CLASS + i, N_BUMP)] = H_LOG if i & 1 else H_SUM
    return picked(8)


@scenario('redefine', BOTH, 31860)
def redefinition(obj):
    define(OBJ, N_BUMP, bump_by(3))
    world.host[(OBJ, N_TICK)] = H_TICK
    world.tick_at = world.trips // 2
    world.tick_code = bump_by(1000)
    return program([CONST, 1, CONST, 1, LOAD, 0, SEND, 1, SEND, 0],
                   [Site(N_BUMP, 1), Site(N_TICK, 1)], [obj])


@scenario('back', BOTH, 1950)
def host_calls_method(obj):
    define(OBJ, N_BUMP, bump_by(3))
    world.host[(OBJ, N_BACK)] = H_BACK
    return one_call(Site(N_BACK, 1), [obj])


@scenario('callback', GUEST_B, 360)
def host_calls_function(obj):
    world.host[(OBJ, N_EACH)] = H_EACH
    called = new_function(function([LOAD, 0, LOAD, 0, ADD], 2, [], []))
    return program([CONST, 1, CONST, 2, SEND, 0], [Site(N_EACH, 1)],
                   [obj, called])


@scenario('callback-arity', GUEST_B, 60 * 5021)
def host_calls_badly(obj):
    world.host[(OBJ, N_EACH)] = H_EACH
    called = new_function(function([LOAD, 0], 1, [], []))
    return program([CONST, 1, CONST, 2, SEND, 0], [Site(N_EACH, 1)],
                   [obj, called])


def with_block(name, block, consts):
    return program([CONST, 1, LOAD, 0, SEND, 0],
                   [Site(name, 1, False, block)], consts)


def yields(obj, block):
    define(OBJ, N_YIELD, method([LOAD, 0, YIELD, LOAD, 0, ADD], [], []))
    return with_block(N_YIELD, block, [obj])


def iterates(obj, block):
    world.host[(OBJ, N_EACH)] = H_EACH
    return with_block(N_EACH, block, [obj])


def breaks_after_one():
    return function([LOAD, 0, CONST, 0, LT, BRT, 10, LOAD, 0, BREAK, CONST,
                     0], 1, [fix(1)], [])


@scenario('yield', GUEST_A, 3600)
def yield_to_block(obj):
    return yields(obj, bump_by(1))


@scenario('break', GUEST_A, 1770)
def break_from_block(obj):
    return yields(obj, function([LOAD, 0, BREAK], 1, [], []))


@scenario('each', GUEST_A, 60 * 303)
def host_yields(obj):
    return iterates(obj, function([LOAD, 0, LOAD, 1, ADD], 2, [], []))


@scenario('each-break', GUEST_A, 60)
def break_through_host(obj):
    return iterates(obj, breaks_after_one())


@scenario('pass', GUEST_A, 60)
def break_through_passer(obj):
    iterates(obj, breaks_after_one())
    define(OBJ, N_PASS, method([SELF, LOAD, 0, SEND, 0, CONST, 0, ADD],
                               [fix(500)],
                               [Site(N_EACH, 1, False, None, True)]))
    return with_block(N_PASS, breaks_after_one(), [obj])


@scenario('callback-error', GUEST_A)
def error_through_host(obj):
    return iterates(obj, function([CONST, 0, LOAD, 0, SEND, 0], 1, [obj],
                                  [Site(N_ABSENT, 1)]))


def answers_missing():
    define(OBJ, N_MISSING, function([LOAD, 0, LOAD, 1, ADD], 2, [], []))


@scenario('missing', GUEST_A, 1770 + 60 * N_ABSENT)
def missing(obj):
    answers_missing()
    return one_call(Site(N_ABSENT, 1), [obj])


@scenario('missing-splat', GUEST_A, 60 * (6 + N_ABSENT))
def missing_splat(obj):
    answers_missing()
    world.arrays.append([fix(6)])
    return program([CONST, 1, CONST, 2, SPLAT, 0], [Site(N_ABSENT, 0)],
                   [obj, 2])


STALE = len(SCENARIOS)


@scenario('stale', 0)
def redefinition_without_signal(obj):
    world.tick_kills = False
    return redefinition(obj)


A_BY_HAND, A_PIPELINE, B_BY_HAND, B_PIPELINE, A_NOTING, A_DROPPING = range(6)
RUNS = unrolling_iterable([
    (A_BY_HAND, make_guest_a(calls_a_by_hand)),
    (A_PIPELINE, make_guest_a(calls_a_pipeline)),
    (B_BY_HAND, make_guest_b(calls_b_by_hand)),
    (B_PIPELINE, make_guest_b(calls_b_pipeline)),
    (A_NOTING, make_guest_a(broken_by(notes_then_misses))),
    (A_DROPPING, make_guest_a(broken_by(drops_then_misses)))])


def run_one(which, s, n):
    world.reset()
    Hosts.clear()
    world.trips = n
    world.first = int(which == B_BY_HAND or which == B_PIPELINE)
    code = SCENARIOS[s].setup(world.new(OBJ, fix(5)))
    frame = Frame(code, NIL, None, None)
    frame.set_local(0, fix(0))
    frame.set_local(1, fix(n))
    frame.set_local(2, fix(0))
    h = 0
    for i, run in RUNS:
        if i == which:
            h = num(run(code, frame))
    for x in world.log:
        h = (h * 31 + x) & 0xffffffff
    return h


def scenarios_of(guest):
    return [s for s in range(len(SCENARIOS)) if SCENARIOS[s].guests & guest]


def check_agreement(guest, first, n):
    bad = 0
    for s in scenarios_of(guest):
        case = SCENARIOS[s]
        by_hand = run_one(first, s, n)
        pipeline = run_one(first + 1, s, n)
        want = case.want_a if guest == GUEST_A else case.want_b
        if by_hand != pipeline or n == 60 and want >= 0 and want != by_hand:
            print('wrong', case.name, n, by_hand, pipeline, want)
            bad += 1
    print('call pipeline: %d wrong of %d scenarios at n=%d'
          % (bad, len(scenarios_of(guest)), n))
    return bad


def named_scenario(name):
    for s in range(len(SCENARIOS)):
        if SCENARIOS[s].name == name:
            return s
    return -1


def uncaught_producers(n):
    uncaught = 0
    for which in [A_NOTING, A_DROPPING]:
        for name in ['host', 'native', 'missing']:
            s = named_scenario(name)
            if run_one(which, s, n) == run_one(A_BY_HAND, s, n):
                uncaught += 1
    print('negative control: %d of 6 broken producers uncaught' % uncaught)
    return uncaught


def uncaught_stale_loops(run, n):
    uncaught = 0
    for which in [A_BY_HAND, A_PIPELINE, B_BY_HAND, B_PIPELINE]:
        fresh = run(which, named_scenario('redefine'), n)
        stale = run(which, STALE, n)
        print('negative control: missing epoch kill gives', stale, 'not',
              fresh)
        if stale == fresh:
            uncaught += 1
    return uncaught


def entry_point(argv):
    if len(argv) == 5 and argv[1] == 'trace':
        print(run_one(int(argv[2]), int(argv[3]), int(argv[4])))
        return 0
    many = 20000 if we_are_translated() else 300
    bad = uncaught_producers(many)
    for n in [60, many]:
        bad += check_agreement(GUEST_A, A_BY_HAND, n)
        bad += check_agreement(GUEST_B, B_BY_HAND, n)
    if we_are_translated():
        bad += uncaught_stale_loops(run_one, many)
    return 1 if bad else 0


def target(driver, args):
    return entry_point, None


def check_jit(verbose):
    from trace_compare import Traces, compare
    jit = Traces(run_one, [0, 0, 1])
    assert not uncaught_stale_loops(lambda *args: jit.run(*args)[0], 60)
    differ = 0
    for guest, first in [(GUEST_A, A_BY_HAND), (GUEST_B, B_BY_HAND)]:
        differ += compare(jit, [
            ('ab'[first // 2] + ' ' + SCENARIOS[s].name, (first, s, 60),
             (first + 1, s, 60), run_one(first, s, 60))
            for s in scenarios_of(guest)], verbose)
    return differ


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit('--verbose' in sys.argv)
    sys.exit(rc)
