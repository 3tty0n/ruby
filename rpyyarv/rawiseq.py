OP_INT = 0
OP_NIL = 1
OP_TRUE = 2
OP_FALSE = 3
OP_SYM = 4
OP_STR = 5
OP_ISEQ = 6
OP_CALL = 7
OP_OTHER = 8
OP_ARRAY = 9
OP_VALUE = 10

KIND_NAMES = ['Integer', 'nil', 'true', 'false', 'Symbol', 'String',
              'ISeq', 'call data', 'object', 'Array', 'object']


class RawOperand(object):
    def __init__(self, kind, intval=0, strval='', flag=0, has_kwarg=False,
                 items=None, kw_names=None):
        self.kind = kind
        self.intval = intval
        self.strval = strval
        self.flag = flag
        self.has_kwarg = has_kwarg
        self.kw_names = kw_names if kw_names is not None else []
        self.items = items if items is not None else []

    def describe(self):
        if self.kind == OP_ARRAY:
            return 'Array of %d' % len(self.items)
        if self.kind == OP_INT or self.kind == OP_ISEQ:
            return '%s %d' % (KIND_NAMES[self.kind], self.intval)
        if self.kind == OP_SYM or self.kind == OP_STR or \
                self.kind == OP_OTHER or self.kind == OP_VALUE:
            return '%s %s' % (KIND_NAMES[self.kind], self.strval)
        return KIND_NAMES[self.kind]


def int_operand(value):
    return RawOperand(OP_INT, value)


class RawInsn(object):
    def __init__(self, name, operands):
        self.name = name
        self.operands = operands


class RawCatch(object):
    def __init__(self, kind, iseq_index=-1, start='', end='', cont='', sp=0):
        self.kind = kind
        self.iseq_index = iseq_index
        self.start = start
        self.end = end
        self.cont = cont
        self.sp = sp


class RawISeq(object):
    def __init__(self, name, type_, nlocals, stack_max, lead_num,
                 extra_params, catches, opt_labels=None, rest_start=-1,
                 post_start=-1, post_num=0, ambiguous_param0=False,
                 kw_names=None, kw_required=0, kw_defaults=None,
                 kw_bits=-1, kwrest=-1):
        self.name = name
        self.type = type_
        self.nlocals = nlocals
        self.stack_max = stack_max
        self.lead_num = lead_num
        self.extra_params = extra_params
        self.catches = catches
        self.opt_labels = opt_labels if opt_labels is not None else []
        self.rest_start = rest_start
        self.forwardable = False
        self.forward_captured = False
        self.post_start = post_start
        self.block_start = -1
        self.post_num = post_num
        self.ambiguous_param0 = ambiguous_param0
        self.kw_names = kw_names if kw_names is not None else []
        self.kw_required = kw_required
        self.kw_defaults = kw_defaults if kw_defaults is not None else []
        self.kw_bits = kw_bits
        self.kwrest = kwrest
        self.local_names = []
        self.shares_locals = False
        self.insns = []
        self.lines = []
        self.cur_line = 0
        self.first_line = 0
        self.labels = {}
        self.parent = -1
        self.native = 0

    def add_insn(self, insn):
        self.insns.append(insn)
        self.lines.append(self.cur_line)

    def set_line(self, n):
        self.cur_line = n

    def add_label(self, name):
        self.labels[name] = len(self.insns)


class RawProgram(object):
    def __init__(self, ruby_version='', path=''):
        self.ruby_version = ruby_version
        self.path = path
        self.iseqs = []

    def add_iseq(self, raw):
        self.iseqs.append(raw)
        return len(self.iseqs) - 1
