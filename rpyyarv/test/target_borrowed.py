"""Portability test: translate with -Ojit or run directly. No libruby."""
from __future__ import print_function

from rpyyarv.borrowed import make_borrowed_entry


class Lender(object):
    """A host buffer: words at an offset in a pool the host owns."""
    def __init__(self):
        self.pool = [0] * 16
        self.reads = 0
        self.copies = 0


lender = Lender()


def read_word(argv, i):
    lender.reads += 1
    return lender.pool[argv + i]


def read_list(argv, argc):
    lender.copies += 1
    return [lender.pool[argv + i] for i in range(argc)]


class Target(object):
    """A callee: nparams locals; packs (a list of all words) unless plain."""
    def __init__(self, nparams, packs):
        self.nparams = nparams
        self.packs = packs


class Frame(object):
    def __init__(self, n, ctx):
        self.locals = [-1] * n
        self.ctx = ctx


def plain_arity(target, argc, flag):
    if target.packs or flag:
        return -1
    return target.nparams


def open_frame(target, ctx):
    return Frame(target.nparams, ctx)


def bind_word(frame, i, word):
    frame.locals[i] = word


def run(target, frame):
    # A weighted sum, so that order and defaults both show.
    total = frame.ctx
    for i in range(len(frame.locals)):
        total = total * 31 + frame.locals[i]
    return total


def enter_list(target, words, flag, ctx):
    if target.packs or flag:
        frame = Frame(1, ctx)
        frame.locals[0] = len(words) * 1000 + (sum(words) if words else 0)
        return run(target, frame)
    frame = open_frame(target, ctx)
    n = min(len(words), target.nparams)
    for i in range(n):
        frame.locals[i] = words[i]
    return run(target, frame)


enter = make_borrowed_entry(read_word, read_list, plain_arity, open_frame,
                            bind_word, run, enter_list)


def checks(seed):
    for i in range(16):
        lender.pool[i] = (i + seed) * 7
    argv = 3
    # Plain shapes bind from the buffer exactly as the general entry does.
    for nparams in range(4):
        for argc in range(5):
            t = Target(nparams, False)
            before = lender.copies
            got = enter(t, argv, argc, 0, seed)
            want = enter_list(t, read_list(argv, argc), 0, seed)
            if got != want:
                return 1
            if lender.copies != before + 1:     # only the reference copied
                return 2
    # Words past the arity are never read.
    lender.reads = 0
    enter(Target(1, False), argv, 4, 0, seed)
    if lender.reads != 1:
        return 3
    # A reshaping target or a flag takes the general entry with one copy.
    for flag in range(2):
        t = Target(2, flag == 0)
        before = lender.copies
        got = enter(t, argv, 3, flag, seed)
        if lender.copies != before + 1:
            return 4
        lender.copies = before
        if got != enter_list(t, read_list(argv, 3), flag, seed):
            return 5
    # The buffer is not kept: rewriting it after the call changes nothing.
    t = Target(2, False)
    first = enter(t, argv, 2, 0, seed)
    lender.pool[argv] += 1
    if enter(t, argv, 2, 0, seed) == first:
        return 6
    return 0


def entry_point(argv):
    failed = checks(len(argv))
    if failed:
        print('borrowed check failed:', failed)
        return failed
    print('borrowed ok')
    return 0


def target(driver, args):
    return entry_point, None


if __name__ == '__main__':
    import sys
    sys.exit(entry_point(sys.argv))
