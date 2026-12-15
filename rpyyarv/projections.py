"""Lower a bounded straight-line region to reads of one borrowed literal.

All the control-flow checks run while loading the ISeq. No guest operation
is executed here. The reader still guards types and method definitions.
"""
from __future__ import absolute_import

from rpyyarv import insns, symbols, translation
from rpyyarv.virtual import ReadPlan, ReadStep, STACK, TEMP

MAX_STEPS = 8


def _read_end(code, pc, aliases, written):
    op = code[pc]
    if op in (insns.OPT_LENGTH, insns.OPT_SIZE, insns.OPT_EMPTY_P):
        return pc + 1
    if op == insns.OPT_SEND_WITHOUT_BLOCK:
        return pc + 2
    if op == insns.PUTOBJECT or op == insns.GETLOCAL:
        if op == insns.GETLOCAL:
            slot = code[pc + 1]
            if slot in aliases or slot in written:
                return -1
        if pc + 2 < len(code) and code[pc + 2] == insns.OPT_AREF:
            return pc + 3
    return -1


def _plan(code, start, counts, lead, targets):
    slot = code[start + 1]
    aliases = [slot]
    # Stack and locals refer to staged result numbers. The plan cannot
    # consume a stack operand that predates the original literal.
    stack = []
    written = {}
    remaining = counts[slot]
    steps = []
    pc = start + 2
    while remaining > 0 and len(steps) + len(aliases) <= MAX_STEPS:
        if pc >= len(code):
            return None
        op = code[pc]
        if op == insns.GETLOCAL:
            src = code[pc + 1]
            pc += 2
            if src >= len(counts) or pc >= len(code):
                return None
            if src not in aliases:
                step = ReadStep(-1, src, STACK, left=written.get(src, -1))
            else:
                remaining -= 1
                if code[pc] == insns.SETLOCAL:
                    dest = code[pc + 1]
                    if (dest < lead or dest >= len(counts) or dest in aliases or
                            dest in written or counts[dest] == 0):
                        return None
                    aliases.append(dest)
                    remaining += counts[dest]
                    pc += 2
                    continue
                end = _read_end(code, pc, aliases, written)
                if end < 0:
                    return None
                step = ReadStep(pc, -1, STACK)
                pc = end
        elif op == insns.PUTOBJECT:
            step = ReadStep(pc, -1, STACK, True)
            pc += 2
        elif op in (insns.OPT_PLUS, insns.OPT_MINUS, insns.OPT_MULT):
            if len(stack) < 2:
                return None
            right = stack.pop()
            left = stack.pop()
            steps[left] = steps[left].to(TEMP)
            steps[right] = steps[right].to(TEMP)
            step = ReadStep(pc, -1, STACK, True, left, right)
            pc += 1
        else:
            return None
        if remaining and pc < len(code) and code[pc] == insns.SETLOCAL:
            dest = code[pc + 1]
            if dest >= len(counts) or dest in aliases:
                return None
            written[dest] = len(steps)
            step = step.to(dest)
            pc += 2
        else:
            stack.append(len(steps))
        steps.append(step)
    if remaining or not steps:
        return None
    # A backedge to any instruction inside could read the previous value.
    for at in range(start + 1, pc):
        if at in targets:
            return None
    return ReadPlan(start, pc, [a for a in aliases], [s for s in steps])


def analyze(raw, simple, shares, pool, code, starts):
    if (not translation.VIRTUAL_LITERALS or raw.type != 'method' or
            not simple or shares or raw.catches or raw.block_start >= 0 or
            raw.nlocals <= raw.lead_num or pool.iseqs):
        return None
    # Explicit calls such as binding, eval and dynamic send can observe locals.
    for ci in pool.callinfos:
        name = symbols.name_of(ci.mid)
        if name != 'first' and name != 'last':
            return None
    candidates = []
    for i in range(1, len(starts)):
        at = starts[i]
        if code[at] != insns.SETLOCAL:
            continue
        prev = code[starts[i - 1]]
        if prev in (insns.NEWARRAY, insns.DUPARRAY, insns.PUTSTRING,
                    insns.PUTCHILLEDSTRING, insns.NEWHASH, insns.DUPHASH):
            candidates.append(at)
    if not candidates:
        return None
    counts = [0] * raw.nlocals
    for pc in starts:
        if code[pc] == insns.GETLOCAL and code[pc + 1] < raw.nlocals:
            counts[code[pc + 1]] += 1
    targets = {}
    for target in raw.labels.values():
        if target < len(starts):
            targets[starts[target]] = None
    plans = None
    for start in candidates:
        slot = code[start + 1]
        if raw.lead_num <= slot < raw.nlocals and 0 < counts[slot] <= MAX_STEPS:
            plan = _plan(code, start, counts, raw.lead_num, targets)
            if plan is not None:
                if plans is None:
                    plans = [None] * raw.nlocals
                plans[slot] = plan
    return plans
