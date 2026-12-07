"""Load raw ISeqs into W_ISeqs, transforming operands by their insns.def type."""

from rpyyarv import insns
from rpyyarv import iseqdump
from rpyyarv import optable
from rpyyarv import rawiseq
from rpyyarv import symbols
from rpyyarv.error import LoadError, UnsupportedOperation
from rpyyarv.iseq import (W_CallInfo, W_ConstPath, W_CRubyOnlyISeq, W_ISeq,
                          NO_BLOCK_ISEQ, tail_position)
from rpyyarv.objects.array import W_Array
from rpyyarv.objects.float import W_Float
from rpyyarv.objects import hash as hashlib
from rpyyarv.objects import range as rangelib
from rpyyarv.objects.string import ENC_BINARY, ENC_UTF8, W_String
from rpyyarv.objects.symbol import newsymbol
from rpyyarv.objects.regexp import W_Regexp
from rpyyarv.objects.transparent import newint, w_nil, w_true, w_false

from rpyyarv.rlib import unroll_safe


class ConstPool(object):
    def __init__(self):
        self.consts = []
        self.fixnums = {}       # value -> index

    def add(self, w_x):
        self.consts.append(w_x)
        return len(self.consts) - 1

    def add_fixnum(self, value):
        if value in self.fixnums:
            return self.fixnums[value]
        idx = self.add(newint(value))
        self.fixnums[value] = idx
        return idx


@unroll_safe
def _regexp_pattern(inspect_text):
    assert len(inspect_text) > 0
    end = len(inspect_text) - 1
    chars = []
    i = 1
    while i < end:
        c = inspect_text[i]
        if c == '\\' and i + 1 < end and inspect_text[i + 1] == '/':
            chars.append('/')
            i += 2
        else:
            chars.append(c)
            i += 1
    return ''.join(chars)


class Loader(object):
    def __init__(self, program, cruby_classes=False):
        self.program = program
        # --delegate: CRuby runs this file's class bodies, never loaded here
        self.cruby_classes = cruby_classes
        self.missing = {}           # unimplemented name -> occurrences
        self.missing_names = []     # first seen first, for a stable report
        self.w_iseqs = {}           # program index -> W_ISeq
        self.loading = []

    def load(self):
        if not self.cruby_classes:
            self.scan()
        if len(self.missing_names) > 0:
            raise UnsupportedOperation(self.report())
        return self.load_iseq(0)

    def scan(self):
        for raw in self.program.iseqs:
            for insn in raw.insns:
                self.opcode_of(insn, raw)

    def report(self):
        parts = []
        total = 0
        for name in self.missing_names:
            count = self.missing[name]
            total += count
            parts.append('%s x%d' % (name, count))
        return ('%d unimplemented instruction(s) in %d occurrence(s): %s'
                % (len(self.missing_names), total, ', '.join(parts)))

    def opcode_of(self, insn, raw):
        """The base opcode, or -1 once the name is counted as missing."""
        name = insn.name
        if name.startswith(insns.TRACE_PREFIX):
            raise UnsupportedOperation(
                "instruction '%s' in '%s' comes from a TracePoint-enabled "
                "build, which RPyYARV does not support" % (name, raw.name))
        if name in insns.SPEC_BASE:
            op = insns.SPEC_BASE[name]
        elif name in insns.NAME_TO_OP:
            op = insns.NAME_TO_OP[name]
        else:
            raise LoadError(
                "'%s' in '%s' is not an instruction in insns.def; the input "
                "and insns.py come from different rubies"
                % (name, raw.name))
        if not optable.IMPLEMENTED[op]:
            if name in self.missing:
                self.missing[name] = self.missing[name] + 1
            else:
                self.missing[name] = 1
                self.missing_names.append(name)
            return -1
        return op

    def operands_of(self, insn, op, raw):
        """Operands in insns.def order, with the ones a specialized variant
        fixes spliced back in from insns.SPEC_FILL."""
        want = len(insns.OPERAND_TYPES[op])
        given = insn.operands
        if insn.name not in insns.SPEC_FILL:
            if len(given) != want:
                raise LoadError(
                    "'%s' in '%s' has %d operand(s), insns.def says %d"
                    % (insn.name, raw.name, len(given), want))
            return given

        fill = insns.SPEC_FILL[insn.name]
        operands = []
        taken = 0
        for pos in range(want):
            value = 0
            filled = False
            for pair in fill:
                if pair[0] == pos:
                    value = pair[1]
                    filled = True
            if filled:
                operands.append(rawiseq.int_operand(value))
            elif taken < len(given):
                operands.append(given[taken])
                taken += 1
            else:
                raise LoadError("'%s' in '%s' is missing operand %d"
                                % (insn.name, raw.name, pos))
        if taken != len(given):
            raise LoadError("'%s' in '%s' has %d operand(s) too many"
                            % (insn.name, raw.name, len(given) - taken))
        return operands

    def load_iseq(self, index):
        if index in self.w_iseqs:
            return self.w_iseqs[index]
        if index < 0 or index >= len(self.program.iseqs):
            raise LoadError('iseq %d is not in the program' % index)
        raw = self.program.iseqs[index]

        if raw.catch_size > 0:
            for kind in raw.catch_types.split(','):
                if kind not in optable.CATCH_TYPES:
                    raise UnsupportedOperation(
                        "'%s' has a catch table (%s), which RPyYARV does not "
                        "support" % (raw.name, kind))
        params = [p for p in raw.extra_params.split(',')
                  if p != '' and p != 'use_block']
        nparams = raw.lead_num
        if len(params) == 0 and nparams == 0:
            # a for loop's block has its one parameter without has_lead set
            nparams = raw.arg_size
        if raw.type == 'method':
            params = [p for p in params if p != 'block_start']
        has_rest = raw.type == 'method' and params == ['rest_start']
        has_opt = raw.type == 'method' and params == ['opt']
        if nparams + int(has_rest) > raw.nlocals:
            raise LoadError("'%s' takes %d parameter(s) but has %d local(s)"
                            % (raw.name, nparams, raw.nlocals))

        self.loading.append(raw)
        # Widths first: a jump needs the pc of a later instruction.
        opcodes = []
        operands = []
        starts = []
        pc = 0
        for insn in raw.insns:
            op = self.opcode_of(insn, raw)
            if op < 0:
                raise UnsupportedOperation(self.report())
            opcodes.append(op)
            operands.append(self.operands_of(insn, op, raw))
            starts.append(pc)
            pc += 1 + optable.NUM_OPERANDS[op]

        labels = {}
        for name in raw.labels:
            at = raw.labels[name]
            labels[name] = pc if at >= len(starts) else starts[at]

        # W_ISeq declares code and consts immutable, so both have to reach it
        # as lists that were never resized: pc already holds the final length.
        # Call data goes last: its tail flag walks the finished code.
        pool = ConstPool()
        code = [0] * pc
        pending = []                # (slot, start, op, pos, ops) for call data
        at = 0
        for i in range(len(opcodes)):
            op = opcodes[i]
            ops = operands[i]
            self.check_dropped(op, ops, raw)
            start = at
            code[at] = op
            at += 1
            for pos in optable.EMIT_POSITIONS[op]:
                if insns.OPERAND_TYPES[op][pos] == insns.T_CALL_DATA:
                    pending.append((at, start, op, pos, ops))
                    at += 1
                else:
                    code[at] = self.operand(op, pos, ops, raw, pool, labels)
                    at += 1
        for slot, start, op, pos, ops in pending:
            post_pc = start + 1 + len(optable.EMIT_POSITIONS[op])
            w_ci = self.callinfo(ops[pos], op, raw, ops,
                                 tail_position(code, post_pc))
            code[slot] = pool.add(w_ci)

        opt_pcs = [labels[name] for name in raw.opt_labels] if has_opt else []
        simple = len(params) == 0 or has_rest or has_opt
        if raw.type == 'block' and raw.lead_num == 1:
            # CRuby marks |a| ambiguous_param0; unmarked |a,| splats an Array
            simple = params == ['ambiguous_param0']
        w_iseq = W_ISeq(raw.name, code, [w for w in pool.consts], raw.nlocals,
                        raw.stack_max, nparams, simple, has_rest,
                        self.program.path, opt_pcs)
        self.w_iseqs[index] = w_iseq
        self.loading.pop()
        return w_iseq

    def check_dropped(self, op, ops, raw):
        """Operand values RPyYARV refuses, checked before it emits any."""
        if op == insns.PUTSPECIALOBJECT:
            kind = self.int_of(ops[0], op, raw, 'type')
            if (kind != optable.SPECIAL_OBJECT_VMCORE
                    and kind != optable.SPECIAL_OBJECT_CBASE
                    and kind != optable.SPECIAL_OBJECT_CONST_BASE):
                raise UnsupportedOperation(
                    "putspecialobject %d in '%s' is not supported"
                    % (kind, raw.name))
        if op == insns.DEFINECLASS and not self.cruby_classes:
            flags = self.int_of(ops[2], op, raw, 'flags')
            if (flags & optable.DEFINECLASS_TYPE_MASK) != 0:
                raise UnsupportedOperation(
                    "defineclass of a module or a singleton class in '%s' is "
                    "not supported" % raw.name)
        if op == insns.GETGLOBAL or op == insns.SETGLOBAL:
            name = self.sym_of(ops[0], op, raw)
            if name in optable.CRUBY_GLOBALS:
                raise UnsupportedOperation(
                    "global variable %s in '%s' is not supported"
                    % (name, raw.name))
        if op == insns.THROW:
            state = self.int_of(ops[0], op, raw, 'state')
            if state != optable.TAG_RETURN and state != optable.TAG_BREAK:
                raise UnsupportedOperation("throw %d in '%s' is not supported"
                                           % (state, raw.name))
        if op == insns.EXPANDARRAY:
            flag = self.int_of(ops[1], op, raw, 'flag')
            if flag != 0:
                raise UnsupportedOperation(
                    "expandarray with a splat or post arguments in '%s' is "
                    "not supported" % raw.name)

    def load_or_leave(self, index):
        """A method body, or one CRuby alone can run when it uses what
        RPyYARV does not support."""
        depth = len(self.loading)
        try:
            return self.load_iseq(index)
        except UnsupportedOperation as e:
            del self.loading[depth:]
            return W_CRubyOnlyISeq(self.program.iseqs[index].name, e.msg)

    def operand(self, op, pos, ops, raw, pool, labels):
        operand = ops[pos]
        t = insns.OPERAND_TYPES[op][pos]
        if t == insns.T_VALUE:
            return self.literal(operand, op, raw, pool)
        if t == insns.T_LINDEX_T:
            return self.local_slot(operand, op, ops, raw)
        if t == insns.T_RB_NUM_T:
            return self.int_of(operand, op, raw, 'operand')
        if t == insns.T_OFFSET:
            return self.label(operand, op, raw, labels)
        if t == insns.T_ID:
            return symbols.intern(self.sym_of(operand, op, raw))
        if t == insns.T_IC:
            return pool.add(self.const_path(operand, op, raw))
        if t == insns.T_ISEQ:
            if operand.kind == rawiseq.OP_NIL:
                return NO_BLOCK_ISEQ      # no block at this call site
            if operand.kind != rawiseq.OP_ISEQ:
                raise LoadError("%s in '%s' wants an ISeq, got %s"
                                % (insns.NAMES[op], raw.name,
                                   operand.describe()))
            if self.cruby_classes and op == insns.DEFINECLASS:
                return pool.add(W_CRubyOnlyISeq('<class body>', ''))
            if self.cruby_classes and op == insns.DEFINEMETHOD:
                return pool.add(self.load_or_leave(operand.intval))
            return pool.add(self.load_iseq(operand.intval))
        raise LoadError("%s in '%s' has an operand of type %s, which "
                        "yarv_map.py supports but the loader does not"
                        % (insns.NAMES[op], raw.name, insns.TYPE_NAMES[t]))

    def literal(self, operand, op, raw, pool):
        if operand.kind == rawiseq.OP_INT:
            return pool.add_fixnum(operand.intval)
        return pool.add(self.literal_value(operand, op, raw))

    def literal_value(self, operand, op, raw):
        kind = operand.kind
        if kind == rawiseq.OP_INT:
            return newint(operand.intval)
        if kind == rawiseq.OP_FLOAT:
            return W_Float(operand.floatval)
        if kind == rawiseq.OP_NIL:
            return w_nil
        if kind == rawiseq.OP_TRUE:
            return w_true
        if kind == rawiseq.OP_FALSE:
            return w_false
        if kind == rawiseq.OP_STR:
            return _string(operand)
        if kind == rawiseq.OP_SYM:
            return newsymbol(symbols.intern(operand.strval))
        if kind == rawiseq.OP_OTHER:
            s = operand.strval
            if s and s[0] == '/':
                if len(s) >= 2 and s.endswith('/'):
                    return W_Regexp(_regexp_pattern(s))
                raise UnsupportedOperation(
                    "regexp literal %s in '%s' is not supported yet"
                    % (s, raw.name))
        if kind == rawiseq.OP_ARRAY:
            items_w = []
            for item in operand.items:
                items_w.append(self.literal_value(item, op, raw))
            return W_Array(items_w)
        if kind == rawiseq.OP_HASH:
            w_hash = hashlib.W_Hash()
            for i in range(0, len(operand.items), 2):
                hashlib.aset(w_hash,
                             self.literal_value(operand.items[i], op, raw),
                             self.literal_value(operand.items[i + 1], op, raw))
            return w_hash
        if kind == rawiseq.OP_RANGE:
            return rangelib.newrange(
                self.literal_value(operand.items[0], op, raw),
                self.literal_value(operand.items[1], op, raw),
                operand.intval != 0)

        raise UnsupportedOperation(
            "%s of %s in '%s': RPyYARV has no such object yet"
            % (insns.NAMES[op], operand.describe(), raw.name))

    def local_slot(self, operand, op, ops, raw):
        idx = self.int_of(operand, op, raw, 'local index')
        level = self.int_of(ops[1], op, raw, 'level')
        if level < 0 or level >= len(self.loading):
            raise LoadError("%s in '%s' reaches level %d, but it is nested "
                            "only %d deep"
                            % (insns.NAMES[op], raw.name, level,
                               len(self.loading) - 1))
        scope = self.loading[len(self.loading) - 1 - level]
        slot = scope.nlocals - idx + optable.ENV_DATA_SIZE - 1
        if slot < 0 or slot >= scope.nlocals:
            raise LoadError("%s in '%s' names local index %d, outside the %d "
                            "local(s) of '%s'"
                            % (insns.NAMES[op], raw.name, idx, scope.nlocals,
                               scope.name))
        return slot

    def label(self, operand, op, raw, labels):
        if operand.kind != rawiseq.OP_SYM:
            raise LoadError("%s in '%s' wants a label, got %s"
                            % (insns.NAMES[op], raw.name, operand.describe()))
        name = operand.strval
        if name not in labels:
            raise LoadError("%s in '%s' jumps to unknown label %s"
                            % (insns.NAMES[op], raw.name, name))
        return labels[name]

    def callinfo(self, operand, op, raw, ops, tail):
        if operand.kind != rawiseq.OP_CALL:
            raise LoadError("%s in '%s' wants call data, got %s"
                            % (insns.NAMES[op], raw.name, operand.describe()))
        flags = operand.flag
        # CRuby never sets ARGS_SIMPLE on a call site with a block literal,
        # so the literal itself stands in for it.
        has_block = ((op == insns.SEND or op == insns.INVOKESUPER)
                     and ops[1].kind == rawiseq.OP_ISEQ)
        allowed = optable.SIMPLE_CALL_FLAGS
        if op == insns.INVOKESUPER:
            allowed |= optable.SUPER_CALL_FLAGS
        if op == insns.SEND or op == insns.OPT_SEND_WITHOUT_BLOCK:
            allowed |= optable.SPLAT_CALL_FLAGS
        if op == insns.SEND:
            allowed |= optable.CALL_FLAG_ARGS_BLOCKARG
        splat = (flags & optable.CALL_FLAG_ARGS_SPLAT) != 0
        blockarg = (flags & optable.CALL_FLAG_ARGS_BLOCKARG) != 0
        simple = (not operand.has_kwarg
                  and (flags & ~allowed) == 0
                  and ((flags & optable.CALL_FLAG_ARGS_SIMPLE) != 0
                       or has_block or splat or blockarg))
        return W_CallInfo(symbols.intern(operand.strval), operand.intval,
                          simple, (flags & optable.CALL_FLAG_FCALL) != 0,
                          tail, splat, blockarg)

    def const_path(self, operand, op, raw):
        if operand.kind != rawiseq.OP_ARRAY:
            raise LoadError("%s in '%s' wants constant names, got %s"
                            % (insns.NAMES[op], raw.name, operand.describe()))
        mids = []
        absolute = False
        for item in operand.items:
            name = self.sym_of(item, op, raw)
            if name == '':
                absolute = True
            else:
                mids.append(symbols.intern(name))
        return W_ConstPath(mids, absolute)

    def int_of(self, operand, op, raw, what):
        if operand.kind != rawiseq.OP_INT:
            raise LoadError("%s in '%s' wants an integer %s, got %s"
                            % (insns.NAMES[op], raw.name, what,
                               operand.describe()))
        return operand.intval

    def sym_of(self, operand, op, raw):
        if operand.kind != rawiseq.OP_SYM:
            raise LoadError("%s in '%s' wants a name, got %s"
                            % (insns.NAMES[op], raw.name, operand.describe()))
        return operand.strval


def load(program, cruby_classes=False):
    return Loader(program, cruby_classes).load()


def _string(operand):
    return W_String(operand.strval, ENC_BINARY if operand.intval else ENC_UTF8,
                    frozen=True)


def load_argv(operand):
    items_w = []
    for item in operand.items:
        items_w.append(_string(item))
    return W_Array(items_w)


def load_dump(text, cruby_classes=False):
    """The only format-aware entry point; the boot path calls load()."""
    return load(iseqdump.parse(text), cruby_classes)
