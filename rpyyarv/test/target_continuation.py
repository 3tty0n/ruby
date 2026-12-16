"""continuation.make_key_selector without libruby.

python3 test/target_continuation.py checks the table contract directly.
Under python2 with the patched RPython on the path, --jit also runs a
toy iterator through the meta-interpreter: one shared loop per caller
value without the key, one loop per admitted value with it.
"""
from __future__ import print_function

from rpyyarv.continuation import GENERIC, KeyTable, make_key_selector
from rpyyarv.rlib import JitDriver, promote, set_user_param, we_are_jitted

BOUND = 4
lookup, admit = make_key_selector(BOUND)


class Block(object):
    """A caller value with a stable identity, like a Ruby block ISeq."""
    _immutable_fields_ = ['mul', 'add']

    def __init__(self, mul, add):
        self.mul = mul
        self.add = add
        self.seen = 0


class Owner(object):
    """A loop owner: one shared ISeq such as the prelude's Array#each."""
    def __init__(self):
        self.table = KeyTable()


def check_table():
    owner = Owner()
    blocks = [Block(i, i) for i in range(BOUND + 3)]
    # lookup never admits.
    for b in blocks:
        assert lookup(owner.table, b, None) == GENERIC
    assert len(owner.table.primary) == 0
    # admit hands out tokens in arrival order up to the bound.
    keys = [admit(owner.table, b, None) for b in blocks]
    assert keys == [1, 2, 3, 4] + [GENERIC] * 3, keys
    # A token is stable, and a full table answers GENERIC for good.
    for i in range(len(blocks)):
        assert admit(owner.table, blocks[i], None) == keys[i]
        assert lookup(owner.table, blocks[i], None) == keys[i]
    # The secondary identity is part of the pair.
    other = Owner()
    a = blocks[0]
    assert admit(other.table, a, blocks[1]) == 1
    assert admit(other.table, a, blocks[2]) == 2
    assert lookup(other.table, a, blocks[1]) == 1
    assert lookup(other.table, a, None) == GENERIC


driver = JitDriver(greens=['key', 'owner'], reds=['i', 'n', 'acc', 'blk'])


def key_of(owner, blk):
    """The toy's policy: a value seen twice is admitted (RPyYARV admits
    while tracing instead, see interp/iteration.py)."""
    if we_are_jitted():
        return lookup(owner.table, promote(blk), None)
    blk.seen += 1
    if blk.seen >= 2:
        return admit(owner.table, blk, None)
    return lookup(owner.table, blk, None)


def each(owner, blk, n, use_key):
    key = key_of(owner, blk) if use_key else GENERIC
    acc = 0
    i = 0
    while i < n:
        driver.jit_merge_point(key=key, owner=owner, i=i, n=n, acc=acc,
                               blk=blk)
        b = promote(blk)
        acc = acc + i * b.mul + b.add
        i += 1
    return acc


def run(nblocks, rounds, use_key, n=200):
    # Loop exits fail once per call and stay below this; block guards do not.
    set_user_param(driver, 'trace_eagerness=50')
    owner = Owner()
    blocks = [Block(k + 1, k) for k in range(nblocks)]
    total = 0
    # First sight runs one iteration each, like a block seen once at boot.
    for b in blocks:
        total += each(owner, b, 1, use_key)
    r = 0
    while r < rounds:
        for b in blocks:
            total += each(owner, b, n, use_key)
        r += 1
    return total


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    counts = {}
    for use_key in [False, True]:
        t = Test()
        t.meta_interp(run, [BOUND, 6, use_key, 200])
        stats = get_stats()
        loops = len(stats.get_all_loops())
        counts[use_key] = (loops, stats.compiled_count - loops)
    shared, keyed = counts[False], counts[True]
    print('without key: loops %d bridges %d' % shared)
    print('with key:    loops %d bridges %d' % keyed)
    # The shared loop compiles a bridge per extra caller value; keyed
    # loops compile none: each admitted value has a loop of its own.
    assert shared[1] == BOUND - 1, shared
    assert keyed == (shared[0] + BOUND - 1, 0), keyed


class Value(object):
    _immutable_fields_ = ['kind']

    def __init__(self, kind):
        self.kind = kind


# A function: one type dispatch ('t'), then a long tail ('a') and return.
PROGRAM = 't' + 'a' * 30 + 'r'


def is_join(pc, program):
    return pc == 1


def make_join_driver(join):
    if join:
        return JitDriver(greens=['pc', 'program'], reds=['acc', 'x'],
                         is_join_point=is_join)
    return JitDriver(greens=['pc', 'program'], reds=['acc', 'x'])


def make_function(jd):
    def function(program, x):
        pc = 0
        acc = 0
        while True:
            jd.jit_merge_point(pc=pc, program=program, acc=acc, x=x)
            op = program[pc]
            if op == 't':
                acc += promote(x.kind) * 7
            elif op == 'a':
                acc = (acc * 3 + pc) & 0xffff
            elif op == 'j':
                # A back edge, as RPyYARV has: merge points stop being
                # loop headers by default (warmspot no_loop_header).
                pc = 0
                jd.can_enter_jit(pc=pc, program=program, acc=acc, x=x)
                continue
            else:
                return acc
            pc += 1
    return function


def check_join():
    """Patch 0012: bridges from one guard that fails four ways share the
    tail through one procedure compiled at the declared join point."""
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    from rpython.jit.metainterp import compile as jitcompile
    sizes = []
    send_bridge = jitcompile.send_bridge_to_backend

    def recording(jitdriver_sd, metainterp_sd, faildescr, inputargs,
                  operations, original_loop_token, memo):
        sizes.append((len(operations), operations[-1].getopname()))
        return send_bridge(jitdriver_sd, metainterp_sd, faildescr, inputargs,
                           operations, original_loop_token, memo)
    jitcompile.send_bridge_to_backend = recording

    counts = {}
    bridges = {}
    for join, segmented in [(False, False), (True, False),
                            (False, True), (True, True)]:
        del sizes[:]
        function = make_function(make_join_driver(join))
        values = [Value(k) for k in range(4)]
        if segmented:
            # Longer than the trace limit below: patch 0007 ends traces
            # early, and a bridge's join must split that segment too.
            programs = ['t' + 'a' * 150 + 'r', 'r']
        else:
            programs = [PROGRAM, PROGRAM + 'r']

        def main(rounds, which):
            total = 0
            r = 0
            while r < rounds:
                for v in values:
                    total += function(programs[which], v)
                r += 1
            return total
        t = Test()
        if segmented:
            res = t.meta_interp(main, [20, 0], trace_limit=400)
        else:
            res = t.meta_interp(main, [20, 0])
        assert res == main(20, 0)
        stats = get_stats()
        loops = len(stats.get_all_loops())
        counts[join, segmented] = (loops, stats.compiled_count - loops)
        bridges[join, segmented] = sizes[:]
    jitcompile.send_bridge_to_backend = send_bridge
    for key in sorted(counts):
        print('joins %s segmented %s: procedures %d bridges %d' % (
            key + counts[key]), bridges[key])
    seg_off = bridges[False, True]
    seg_on = bridges[True, True]
    assert 'jump' in [end for _, end in seg_on], seg_on
    assert sum([n for n, _ in seg_on]) < sum([n for n, _ in seg_off])
    counts[False] = counts[False, False]
    counts[True] = counts[True, False]
    bridges[False] = bridges[False, False]
    bridges[True] = bridges[True, False]
    # Three bridges either way; with joins the second one is split and
    # adds one procedure for the tail, the third jumps to it.
    assert counts[False] == (1, 3), counts
    assert counts[True] == (2, 3), counts
    # Off: each bridge copies the tail to its finish. On: the first keeps
    # its copy (one arrival), the second and third end in a short jump.
    assert [end for _, end in bridges[False]] == ['finish'] * 3
    assert [end for _, end in bridges[True]] == ['finish', 'jump', 'jump']
    assert bridges[True][2][0] * 4 < bridges[False][2][0], bridges


def check_green_assignments():
    """The key green of interp/execute._execute must stay a trace constant.
    A local of the same name written by an instruction (a case-dispatch
    VALUE, a getspecial operand) would turn it into a promoted runtime
    value with one jitcell per object. Only key_of and at_backedge may
    assign the variable passed as key=."""
    import ast
    import os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        '..', 'interp', 'execute.py')
    tree = ast.parse(open(path).read())
    fn = [n for n in ast.walk(tree)
          if isinstance(n, ast.FunctionDef) and n.name == '_execute'][0]
    names = set()
    for n in ast.walk(fn):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and n.func.attr in ('jit_merge_point', 'can_enter_jit')):
            for kw in n.keywords:
                if kw.arg == 'key':
                    assert isinstance(kw.value, ast.Name), 'key= must be a variable'
                    names.add(kw.value.id)
    assert len(names) == 1, names
    green = names.pop()
    writers = 0
    for n in ast.walk(fn):
        targets = []
        if isinstance(n, ast.Assign):
            targets = n.targets
        elif isinstance(n, (ast.AugAssign, ast.For)):
            targets = [n.target]
        for t in targets:
            for m in ast.walk(t):
                if isinstance(m, ast.Name) and m.id == green:
                    v = getattr(n, 'value', None)
                    ok = (isinstance(n, ast.Assign) and isinstance(v, ast.Call)
                          and isinstance(v.func, ast.Attribute)
                          and v.func.attr in ('key_of', 'at_backedge'))
                    assert ok, 'line %d assigns the key green' % n.lineno
                    writers += 1
    assert writers >= 2, writers
    print('key green assigned only by key_of/at_backedge (%d sites)' % writers)


def entry_point(argv):
    check_table()
    expect = run(3, 2, False)
    if run(3, 2, True) != expect:
        return 1
    print('continuation table ok', expect)
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    if sys.version_info[0] == 2:
        # execute.py is RPython: Python 2 syntax.
        check_green_assignments()
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
        check_join()
    sys.exit(rc)
