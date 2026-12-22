from __future__ import print_function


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


COLUMNS = 'loops/bridges/ops/guards/calls/allocs/snapshot'


def compare(jit, cases, verbose):
    differ = 0
    print(COLUMNS)
    print('%-18s %-30s %-30s %s' % ('scenario', 'reference', 'candidate',
                                    'verdict'))
    for name, reference, candidate, want in cases:
        v0, hand = jit.run(*reference)
        v1, pipe = jit.run(*candidate)
        assert v0 == want and v1 == want, (name, want, v0, v1)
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
        print('%-18s %-30s %-30s %s' % (
            name, '/'.join(map(str, summary(hand))),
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
