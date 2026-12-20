import os

from rpyyarv import boot
from rpyyarv import insns
from rpyyarv import optable
from rpyyarv import symbols
from rpyyarv import value
from rpyyarv.iseq import NO_BLOCK_ISEQ
from rpyyarv.rlib import dont_look_inside, oswrite, rpython_heap_bytes

INSN = 1
STACK = 2
CALL = 4
ISEQ = 8
SUMMARY = 16
LOAD = 32
FRAMES = 64
ALL = INSN | STACK | CALL | ISEQ | SUMMARY | LOAD

_NAMES = ['insn', 'stack', 'call', 'iseq', 'summary', 'load', 'frames']
_BITS = [INSN, STACK, CALL, ISEQ, SUMMARY, LOAD, FRAMES]
CHANNELS = 'insn, stack, call, iseq, summary, load, frames, all'


class _State(object):
    _immutable_fields_ = ['enabled?']

    def __init__(self):
        self.enabled = False
        self.channels = 0
        self.depth = 0
        self.counts = [0] * insns.INSTRUCTION_COUNT


state = _State()


class _Coverage(object):
    _immutable_fields_ = ['enabled?']

    def __init__(self):
        self.enabled = False
        self.native = 0
        self.foreign = 0
        self.files_native = 0
        self.files_cruby = 0
        self.iseqs_total = 0
        self.iseqs_native = 0
        self.delegated = []
        self.by_name = {}
        self.report_classes = {}
        self.by_site = {}
        self.by_inval = {}
        self.declines = {}
        self.host_why = {}
        self.yield_key = (0, 0)
        self.by_yield = {}
        self.trampolines = 0
        self.round_trips = {}
        self.by_tramp = {}
        self.resident = 0
        self.host_iseqs = {}


coverage = _Coverage()


def count_native():
    if coverage.enabled:
        coverage.native += 1


@dont_look_inside
def count_foreign(mid):
    if coverage.enabled:
        coverage.foreign += 1
        name = symbols.name_of(mid)
        coverage.by_name[name] = coverage.by_name.get(name, 0) + 1


def count_foreign_site(mid, recv, arg, kind=''):
    if coverage.enabled:
        _count_foreign_site(mid, recv, arg, kind)


def enter_block_send(mid, recv):
    prev = coverage.yield_key
    if coverage.enabled:
        coverage.yield_key = (mid, _report_class(value.class_of(recv)))
    return prev


def leave_block_send(prev):
    coverage.yield_key = prev


def count_yield():
    if coverage.enabled:
        _count_yield()


@dont_look_inside
def _count_yield():
    key = coverage.yield_key
    c = _host_caller()
    key = (key[0], key[1], c[0], c[1], c[2])
    coverage.by_yield[key] = coverage.by_yield.get(key, 0) + 1


def _host_caller():
    v = boot.host_caller()
    if v <= 8:
        return (0, 0, v)
    if v & 1:
        v = v - 1
        return (_report_class(boot.entry_owner(v)), boot.entry_called_id(v), 5)
    owner = _report_class(boot.entry_owner(v))
    mid = boot.entry_called_id(v)
    return (owner, mid, 0 if boot.entry_is_cfunc(v) else 3)


def _caller_label(owner, mid, code):
    if code == 1:
        return 'no host frame (under an rpyyarv method)'
    if code == 2:
        return 'no host frame (under an rpyyarv block)'
    if code == 4:
        return 'no frame'
    if code == 6:
        return 'frame without entry'
    if code == 8:
        return 'no host frame (under top/class/eval)'
    if code == 5:
        return 'bmethod %s#%s' % (_class_name(owner), boot.id_name(mid))
    return '%s %s#%s' % ('C' if code == 0 else 'iseq', _class_name(owner),
                         boot.id_name(mid))


def count_trampoline(recv, rid):
    if coverage.enabled:
        coverage.trampolines += 1
        _count_tramp(recv, rid)


@dont_look_inside
def _count_tramp(recv, rid):
    c = _host_caller()
    key = (rid, _report_class(value.class_of(recv)), c[0], c[1], c[2])
    coverage.by_tramp[key] = coverage.by_tramp.get(key, 0) + 1


@dont_look_inside
def note_host_iseq(klass, mid, kind):
    if kind != 0:
        coverage.host_iseqs[(_report_class(klass), mid)] = kind


def count_resident(mid):
    if coverage.enabled:
        coverage.resident += 1


@dont_look_inside
def note_round_trip(klass, mid, kind, reason):
    if coverage.enabled:
        coverage.round_trips[(_report_class(klass), mid, kind)] = reason


def _report_class(klass):
    from rpyyarv import gcroots
    if klass != 0 and klass not in coverage.report_classes:
        coverage.report_classes[klass] = None
        gcroots.pin_forever(klass)
    return klass


@dont_look_inside
def _count_foreign_site(mid, recv, arg, kind):
    count_foreign(mid)
    key = (mid, _report_class(value.class_of(recv)),
           0 if arg == value.Q_UNDEF else _report_class(value.class_of(arg)), kind)
    coverage.by_site[key] = coverage.by_site.get(key, 0) + 1


def count_decline(reason, mid, recv):
    if coverage.enabled:
        _count_decline(reason, mid, recv)


@dont_look_inside
def _count_decline(reason, mid, recv):
    key = (reason, mid, _report_class(value.class_of(recv)))
    coverage.declines[key] = coverage.declines.get(key, 0) + 1


@dont_look_inside
def note_host_why(klass, mid):
    if coverage.enabled:
        from rpyyarv import rubycall
        coverage.host_why[(klass, mid)] = boot.send_entry_why(
            klass, rubycall.rid(mid))


_HOST_WHY = ['ok', 'box', 'not-a-class', 'undefined', 'invalidated',
             'aliased', 'weak-singleton']
_DEF_TYPES = ['iseq', 'cfunc', 'attrset', 'ivar', 'bmethod', 'zsuper',
              'alias', 'undef', 'notimplemented', 'optimized', 'missing',
              'refined']
_OPT_TYPES = ['send', 'call', 'block_call', 'struct_aref', 'struct_aset']


def _host_why_name(code):
    if 0 <= code < len(_HOST_WHY):
        return _HOST_WHY[code]
    if 32 <= code < 32 + len(_OPT_TYPES):
        return 'optimized:' + _OPT_TYPES[code - 32]
    if 16 <= code < 16 + len(_DEF_TYPES):
        return 'type:' + _DEF_TYPES[code - 16]
    return 'code %d' % code


def _decline_reason(key):
    reason = key[0]
    if reason == 'host':
        code = coverage.host_why.get((key[2], key[1]), -1)
        return 'host:' + (_host_why_name(code) if code >= 0 else '?')
    return reason


def _report_declines():
    totals = {}
    for key, n in coverage.declines.items():
        r = _decline_reason(key)
        totals[r] = totals.get(r, 0) + n
    for r, n in _ranked_items(totals, 40):
        note('decline: %s %d' % (r, n))
    sites = {}
    for key, n in coverage.declines.items():
        label = '%s %s(%s)' % (_decline_reason(key), symbols.name_of(key[1]),
                               _class_name(key[2]))
        sites[label] = sites.get(label, 0) + n
    for label, n in _ranked_items(sites, 60):
        note('  decline site: %s %d' % (label, n))
    note('decline at entry: class %d, invalidated %d, private %d'
         % (boot.call_entry_declines(0), boot.call_entry_declines(1),
            boot.call_entry_declines(2)))


def _ranked_items(table, limit):
    counts = []
    keys = []
    for key, n in table.items():
        at = len(counts)
        while at > 0 and counts[at - 1] < n:
            at -= 1
        assert at >= 0
        counts.insert(at, n)
        keys.insert(at, key)
    out = []
    for i in range(len(keys)):
        if i == limit:
            break
        out.append((keys[i], counts[i]))
    return out


@dont_look_inside
def count_invalidation(klass, rid):
    if coverage.enabled:
        key = (_report_class(klass), rid)
        coverage.by_inval[key] = coverage.by_inval.get(key, 0) + 1


def configure_coverage():
    if os.environ.get('RPYYARV_COVERAGE') == '1':
        coverage.enabled = True
        from rpyyarv import dispatch
        dispatch.send_ladder.keep_sites()
        dispatch.keep_memo_census()


def record_file(path, total, supported, reason):
    if not coverage.enabled:
        return
    coverage.iseqs_total += total
    coverage.iseqs_native += supported
    if reason == '':
        coverage.files_native += 1
    else:
        coverage.files_cruby += 1
        coverage.delegated.append('%s: %s' % (path, reason))


def report():
    if not coverage.enabled:
        return
    note('sends: rpyyarv %d, cruby %d' % (coverage.native, coverage.foreign))
    from rpyyarv import dispatch
    from rpyyarv import gcroots
    named = 0
    chain = 0
    for key, n in coverage.by_inval.items():
        if key[1] != 0:
            named += n
        else:
            chain += n
    note('invalidations: named %d, chain %d' % (named, chain))
    note('method-cache invalidations: %d (skipped %d)'
         % (dispatch.owners.invalidations, dispatch.owners.skipped))
    note('constant invalidations: %d (skipped %d)'
         % (dispatch.const_invalidations.count,
            dispatch.const_invalidations.skipped))
    reports, climbs, rungs = dispatch.send_ladder.stats()
    note('send ladder: %d off-trace report(s), %d climb(s), %d site(s)'
         % (reports, climbs, rungs))
    for label, counts in dispatch.memo_stats():
        probes, fills, flushes = counts
        note('%s memo: %d probe(s), %d fill(s), %d flush(es)'
             % (label, probes, fills, flushes))
    for label, shape in dispatch.memo_shapes():
        slots, grows = shape
        note('%s memo: %d slot(s) after %d growth(s)' % (label, slots, grows))
    for label, c in dispatch.memo_census():
        if len(c) == 7:
            note('%s memo misses: %d cold, %d conflict, %d capacity; '
                 '%d eviction(s); %d live slot(s), peak %d; '
                 'peak %d key(s) in one epoch'
                 % (label, c[0], c[1], c[2], c[3], c[4], c[5], c[6]))
    levels = dispatch.send_ladder.census()
    note('send ladder sites by level: %s'
         % ' '.join([str(n) for n in levels]))
    for site, at, n, nseen in dispatch.send_ladder.busiest(12):
        note('  ladder site %s: level %d, %d report(s), %d key(s) at level'
             % (symbols.name_of(site.mid), at, n, nseen))
    note('gc roots: %s' % gcroots.root_inventory())
    note('root marking: %d walk(s), %d ns' % (gcroots.mark_cost.walks,
                                              gcroots.mark_cost.ns))
    note('heap footprint: rpython %d bytes' % rpython_heap_bytes())
    note('files: rpyyarv %d, delegated to cruby %d'
         % (coverage.files_native, coverage.files_cruby))
    percent = (100 * coverage.iseqs_native // coverage.iseqs_total
               if coverage.iseqs_total > 0 else 0)
    note('iseqs: %d/%d (%d%%) across %d file(s)'
         % (coverage.iseqs_native, coverage.iseqs_total, percent,
            coverage.files_native + coverage.files_cruby))
    for i in range(len(coverage.delegated)):
        note('  delegated to cruby: %s' % coverage.delegated[i])
    for name, n in _top_foreign():
        note('  cruby send: %s %d' % (name, n))
    yields = 0
    for n in coverage.by_yield.values():
        yields += n
    note('host yields: %d, trampolines: %d' % (yields, coverage.trampolines))
    for key, n in _top_yields():
        note('  yield under: %s(%s) <- %s %d'
             % (symbols.name_of(key[0]) if key[1] != 0 else '-',
                _class_name(key[1]), _caller_label(key[2], key[3], key[4]),
                n))
    for key, n in _top_sites():
        note('  cruby site: %s%s(%s, %s) %d'
             % (key[3], symbols.name_of(key[0]), _class_name(key[1]),
                _class_name(key[2]), n))
    _report_declines()
    _report_round_trips()
    for key, n in _top_invalidations():
        note('  invalidated by: %s#%s %d'
             % (_class_name(key[0]), _rid_name(key[1]), n))


def _report_round_trips():
    sites = {}
    for key, n in coverage.by_site.items():
        k = key[3]
        if k == 'direct ' or k == 'blk direct ':
            rk = (key[1], key[0], 0)
        elif k == 'super direct ' or k == 'super lent ':
            rk = (key[1], key[0], 1)
        else:
            continue
        if rk in coverage.round_trips:
            sites[rk] = sites.get(rk, 0) + n
    total = 0
    labels = {}
    for rk, n in sites.items():
        total += n
        label = '%s%s(%s) %s' % ('super ' if rk[2] == 1 else '',
                                  symbols.name_of(rk[1]), _class_name(rk[0]),
                                  coverage.round_trips[rk])
        labels[label] = labels.get(label, 0) + n
    note('round trips: %d' % total)
    for label, n in _ranked_items(labels, 60):
        note('  round trip: %s %d' % (label, n))
    note('resident sends: %d' % coverage.resident)
    iseqs = {}
    total = 0
    for key, n in coverage.by_site.items():
        if key[3] != 'direct ' and key[3] != 'blk direct ':
            continue
        kind = coverage.host_iseqs.get((key[1], key[0]), 0)
        if kind == 0:
            continue
        total += n
        label = '%s %s(%s)' % ('builtin' if kind == 1 else 'iseq',
                               symbols.name_of(key[0]), _class_name(key[1]))
        iseqs[label] = iseqs.get(label, 0) + n
    note('host iseq sends: %d' % total)
    for label, n in _ranked_items(iseqs, 40):
        note('  host iseq: %s %d' % (label, n))
    tramps = {}
    for key, n in coverage.by_tramp.items():
        label = '%s(%s) <- %s' % (boot.id_name(key[0]), _class_name(key[1]),
                                   _caller_label(key[2], key[3], key[4]))
        tramps[label] = tramps.get(label, 0) + n
    for label, n in _ranked_items(tramps, 80):
        note('  trampoline: %s %d' % (label, n))


def _rid_name(rid):
    if rid == 0:
        return '(chain move)'
    return boot.id_name(rid)


def _top_invalidations():
    counts = []
    keys = []
    for key, n in coverage.by_inval.items():
        at = len(counts)
        while at > 0 and counts[at - 1] < n:
            at -= 1
        assert at >= 0
        counts.insert(at, n)
        keys.insert(at, key)
    out = []
    for i in range(len(keys)):
        if i == 25:
            break
        out.append((keys[i], counts[i]))
    return out


def _class_name(klass):
    if klass == 0:
        return '-'
    return boot.inspect(klass)


def _top_sites():
    counts = []
    keys = []
    for key, n in coverage.by_site.items():
        at = len(counts)
        while at > 0 and counts[at - 1] < n:
            at -= 1
        assert at >= 0
        counts.insert(at, n)
        keys.insert(at, key)
    out = []
    for i in range(len(counts)):
        if i == 600:
            break
        out.append((keys[i], counts[i]))
    return out


def _top_yields():
    counts = []
    keys = []
    for key, n in coverage.by_yield.items():
        at = len(counts)
        while at > 0 and counts[at - 1] < n:
            at -= 1
        assert at >= 0
        counts.insert(at, n)
        keys.insert(at, key)
    out = []
    for i in range(len(counts)):
        if i == 80:
            break
        out.append((keys[i], counts[i]))
    return out


def _top_foreign():
    counts = []
    names = []
    for name, n in coverage.by_name.items():
        at = len(counts)
        while at > 0 and counts[at - 1] < n:
            at -= 1
        assert at >= 0
        counts.insert(at, n)
        names.insert(at, name)
    out = []
    for i in range(len(counts)):
        if i == 20:
            break
        out.append((names[i], counts[i]))
    return out


def write(s):
    oswrite(2, s)


def note(msg):
    write('[rpyyarv] %s\n' % msg)


FRAME_DUMP_MAX = 60


@dont_look_inside
def dump_frames(why):
    if state.channels & FRAMES == 0:
        return
    from rpyyarv import gcroots
    note('frame chain (%s), innermost first:' % why)
    fs = gcroots.frames()
    i = 0
    while i < len(fs) and i < FRAME_DUMP_MAX:
        f = fs[i]
        w = f.w_iseq
        write('  #%d %s at %s:%d\n'
              % (i, w.name, w.path, w.line_for(f.pc)))
        i += 1
    if i < len(fs):
        note('... more frames below')


class _Loads(object):
    def __init__(self):
        self.n = 0


loads = _Loads()


def note_load(path, kind):
    if state.channels & LOAD == 0:
        return
    loads.n += 1
    note('load #%d %s %s' % (loads.n, kind, path))


def note_invalidation(n):
    if coverage.enabled:
        note('invalidation #%d' % n)


def on(channel):
    return state.channels & channel != 0


def configure(spec):
    unknown = []
    for raw in spec.split(','):
        name = raw.strip()
        if name == '':
            continue
        if name == 'all':
            state.channels |= ALL
            continue
        bit = 0
        for i in range(len(_NAMES)):
            if _NAMES[i] == name:
                bit = _BITS[i]
                break
        if bit == 0:
            unknown.append(name)
        else:
            state.channels |= bit
    state.enabled = state.channels != 0
    return unknown


def configure_from_env():
    spec = os.environ.get('RPYYARV_DEBUG')
    if spec is None:
        return []
    return configure(spec)


def reset():
    state.channels = 0
    state.enabled = False
    state.depth = 0
    for i in range(len(state.counts)):
        state.counts[i] = 0


@dont_look_inside
def trace_insn(w_iseq, pc, frame):
    state.counts[w_iseq.code[pc]] += 1
    if state.channels & INSN:
        write('%s%s  %s\n' % (_indent(), _pad(str(pc), 4),
                              insn_at(w_iseq, pc)))
    if state.channels & STACK:
        write('%s      stack %s\n' % (_indent(), _stack_repr(frame)))


@dont_look_inside
def trace_enter(mid, args):
    if state.channels & CALL:
        write('%s-> %s(%s)\n' % (_indent(), symbols.name_of(mid),
                                 _list_repr(args)))
    state.depth += 1


@dont_look_inside
def trace_leave(mid, ret):
    if state.depth > 0:
        state.depth -= 1
    if state.channels & CALL:
        write('%s<- %s = %s\n' % (_indent(), symbols.name_of(mid),
                                  value.repr_of(ret)))


def dump_iseq(w_iseq):
    if state.channels & ISEQ:
        write(disasm(w_iseq))


def summary():
    if not state.channels & SUMMARY:
        return
    counts, names = _ranked()
    total = 0
    for i in range(len(counts)):
        total += counts[i]
    lines = ['== %d instruction(s) executed\n' % total]
    for i in range(len(counts)):
        lines.append('%s  %s\n' % (_pad(str(counts[i]), 10), names[i]))
    write(''.join(lines))


def disasm(w_iseq):
    lines = []
    _disasm_into(w_iseq, lines)
    return ''.join(lines)


def insn_at(w_iseq, pc):
    code = w_iseq.code
    op = code[pc]
    positions = optable.EMIT_POSITIONS[op]
    if len(positions) == 0:
        return insns.NAMES[op]
    parts = []
    for i in range(len(positions)):
        parts.append(_operand(w_iseq, op, positions[i], code[pc + 1 + i]))
    return '%s %s' % (insns.NAMES[op], ', '.join(parts))


def _disasm_into(w_iseq, lines):
    lines.append('== %s (%d local(s), stack %d, %d param(s))\n'
                 % (w_iseq.name, w_iseq.nlocals, w_iseq.stack_max,
                    w_iseq.nparams))
    code = w_iseq.code
    pc = 0
    while pc < len(code):
        lines.append('%s  %s\n' % (_pad(str(pc), 4), insn_at(w_iseq, pc)))
        pc += 1 + optable.NUM_OPERANDS[code[pc]]
    for w_nested in w_iseq.iseqs:
        _disasm_into(w_nested, lines)


def _operand(w_iseq, op, pos, val):
    t = insns.OPERAND_TYPES[op][pos]
    if t == insns.T_VALUE:
        return value.repr_of(w_iseq.consts[val])
    if t == insns.T_CALL_DATA:
        return w_iseq.callinfos[val].repr()
    if t == insns.T_ISEQ:
        if val == NO_BLOCK_ISEQ:
            return 'no block'
        return w_iseq.iseqs[val].repr()
    if t == insns.T_ID or t == insns.T_IC:
        return symbols.name_of(val)
    if t == insns.T_LINDEX_T:
        slot = val & optable.LOCAL_SLOT_MASK
        level = val >> optable.LOCAL_LEVEL_SHIFT
        if level == 0:
            return 'local[%d]' % slot
        return 'local[%d]^%d' % (slot, level)
    if t == insns.T_OFFSET:
        return '-> %d' % val
    return str(val)


def _stack_repr(frame):
    parts = []
    for i in range(frame.sp):
        parts.append(value.repr_of(frame.slots[i]))
    return '[%s]' % ', '.join(parts)


def _list_repr(args):
    parts = []
    for i in range(len(args)):
        parts.append(value.repr_of(args[i]))
    return ', '.join(parts)


def _ranked():
    counts = []
    names = []
    for op in range(len(state.counts)):
        n = state.counts[op]
        if n == 0:
            continue
        at = len(counts)
        while at > 0 and counts[at - 1] < n:
            at -= 1
        assert at >= 0
        counts.insert(at, n)
        names.insert(at, insns.NAMES[op])
    return counts, names


def _indent():
    parts = []
    for i in range(state.depth):
        parts.append('  ')
    return ''.join(parts)


def _pad(s, width):
    while len(s) < width:
        s = ' ' + s
    return s
