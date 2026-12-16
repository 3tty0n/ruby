from __future__ import print_function

from rpyyarv.rlib import JitDriver, dont_look_inside, promote
from rpyyarv.residency import make_residency
from rpyyarv.site_resolution import make_site_resolver


class Epoch(object):
    pass


class Impl(object):
    _immutable_fields_ = ['scale']

    def __init__(self, scale):
        self.scale = scale


class World(object):
    _immutable_fields_ = ['epoch?']

    def __init__(self):
        self.methods = {}
        self.own = {}
        self.private = {}
        self.guest = {}
        self.epoch = Epoch()
        self.host_calls = 0
        self.callbacks = 0
        self.guest_work = 0
        self.resolves = 0


world = World()
SEND = 0


@dont_look_inside
def resolve(kind, key, name, qual):
    world.resolves += 1
    return world.methods.get((key, name), 0)


def own_impl(handle):
    return world.own.get(handle, 0)


def guest_of(kind, key, name, qual, handle, token):
    return world.guest.get(token, None)


def open_to(handle):
    return handle not in world.private


reside, Residency = make_residency(own_impl, guest_of, open_to)
Sites = make_site_resolver(resolve, None, reside)


def guest_run(impl, arg):
    world.guest_work += 1
    return arg * impl.scale


@dont_look_inside
def host_call(handle, arg):
    world.host_calls += 1
    token = world.own.get(handle, 0)
    if token != 0:
        world.callbacks += 1
        return guest_run(world.guest[token], arg)
    return arg + handle


def send(klass, name, arg, explicit):
    klass = promote(klass)
    t = Sites.find(SEND, klass, name, 0, world.epoch, world.epoch,
                   world.epoch)
    impl = Residency.resident(t, explicit)
    if impl is not None:
        return guest_run(impl, arg)
    if t is None:
        return -1
    return host_call(t.handle, arg)


def define(klass, name, handle, token=0, scale=0, private=False):
    world.methods[(klass, name)] = handle
    if token != 0:
        world.own[handle] = token
        world.guest[token] = Impl(scale)
    if private:
        world.private[handle] = None
    world.epoch = Epoch()
    Sites.forget(name)


def checks():
    define(1, 5, 50)
    define(1, 6, 60, 1, 3)
    define(1, 7, 70, 2, 4, True)
    work = world.guest_work
    t = Sites.find(SEND, 1, 6, 0, world.epoch, world.epoch, world.epoch)
    if world.guest_work != work or world.callbacks != 0:
        return 1
    if Residency.resident(t, True) is not world.guest[1]:
        return 2
    if send(1, 5, 2, True) != 52 or world.host_calls != 1:
        return 3
    if send(1, 6, 2, True) != 6 or world.host_calls != 1:
        return 4
    if send(1, 7, 2, True) != 8 or world.callbacks != 1:
        return 5
    calls = world.host_calls
    if send(1, 7, 2, False) != 8 or world.host_calls != calls:
        return 6
    resolves = world.resolves
    send(1, 6, 1, True)
    if world.resolves != resolves:
        return 7
    define(1, 6, 61)
    if send(1, 6, 2, True) != 63 or world.callbacks != 1:
        return 8
    define(1, 6, 62, 3, 9)
    if send(1, 6, 2, True) != 18 or world.callbacks != 1:
        return 9
    if Sites.find(SEND, 1, 8, 0, world.epoch, world.epoch,
                  world.epoch) is not None or send(1, 8, 1, True) != -1:
        return 10
    if Residency.resident(None, False) is not None:
        return 11
    if not Residency.own(62) or Residency.own(50):
        return 12
    return 0


DIRECT = Impl(9)


def make_loop(resident):
    driver = JitDriver(greens=[], reds=['i', 's', 'n'])

    def loop(n):
        i = 0
        s = 0
        while i < n:
            driver.jit_merge_point(i=i, s=s, n=n)
            if resident:
                s += send(1, 6, i, True)
            else:
                s += guest_run(DIRECT, i)
            i += 1
        return s
    return loop


loop_resident = make_loop(True)
loop_direct = make_loop(False)


def check_jit():
    from rpython.jit.metainterp.test.support import LLJitMixin
    from rpython.jit.metainterp.warmspot import get_stats

    class Test(LLJitMixin):
        pass

    def ops(loop):
        r = Test().meta_interp(loop, [200])
        names = []
        for compiled in get_stats().get_all_loops():
            names.append([op.getopname() for op in compiled.operations])
        return r, names

    rr, resident_ops = ops(loop_resident)
    rd, direct_ops = ops(loop_direct)
    assert rr == rd, (rr, rd)
    print('resident loop ops: %d' % sum(len(x) for x in resident_ops))
    print('direct loop ops:   %d' % sum(len(x) for x in direct_ops))
    assert resident_ops == direct_ops, (resident_ops, direct_ops)


def entry_point(argv):
    failed = checks()
    if failed:
        print('residency check failed:', failed)
        return failed
    print('residency ok')
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    rc = entry_point(sys.argv)
    if rc == 0 and '--jit' in sys.argv:
        check_jit()
    sys.exit(rc)
