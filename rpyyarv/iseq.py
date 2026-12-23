from rpyyarv import symbols
from rpyyarv.entry_portal import EntryTarget
from rpyyarv.lexical_split import NO_LOCAL_MAP
from rpyyarv.rlib import NULL_GCREF, elidable

NO_BLOCK_ISEQ = -1

CATCH_RESCUE = 1
CATCH_ENSURE = 2
CATCH_RETRY = 3


class W_Catch(object):
    _immutable_fields_ = ['kind', 'start', 'end', 'cont', 'sp', 'w_iseq']

    def __init__(self, kind, start, end, cont, sp, w_iseq):
        self.kind = kind
        self.start = start
        self.end = end
        self.cont = cont
        self.sp = sp
        self.w_iseq = w_iseq


NO_READS = []
NO_SELF_OPS = []


class W_ISeq(EntryTarget):
    _immutable_fields_ = ['name', 'code[*]', 'consts[*]', 'iseqs[*]',
                          'callinfos[*]', 'nlocals', 'stack_max', 'nparams',
                          'simple_params', 'catches[*]', 'paths[*]',
                          'path_sites[*]', 'case_tables[*]',
                          'opt_table[*]', 'rest_start', 'post_start',
                          'post_num', 'unsupported', 'autosplat',
                          'has_return_throw', 'catches_return',
                          'kw_table[*]', 'kw_defaults[*]', 'kw_required',
                          'kw_start', 'kw_bits', 'kwrest', 'path',
                          'line_pcs[*]', 'line_nums[*]', 'shares_locals',
                          'shared_count', 'private_count', 'local_map[*]',
                          'has_backedge?', 'has_block_send?',
                          'local_names[*]', 'read_plans[*]', 'block_start', 'native', 'r2k?',
                          'iterates', 'forwards', 'key_table',
                          'packs_values', 'forward_base', 'forward_width',
                          'leaf_kind', 'leaf_operand', 'no_gc_frame',
                          'self_ops[*]']

    iterates = False
    forwards = False
    packs_values = False
    key_table = None
    iter_hits = 0
    join_marks = None

    r2k = False
    forward_base = -1
    forward_width = 0
    leaf_kind = 0
    leaf_operand = 0
    has_backedge = False
    has_block_send = False
    entry_jitcell = NULL_GCREF
    no_gc_frame = 0

    def __init__(self, name, code, consts, iseqs, callinfos, nlocals,
                 stack_max, nparams=0, simple_params=True, catches=None,
                 paths=None, opt_table=None, rest_start=-1, post_start=-1,
                 post_num=0, unsupported='', autosplat=False,
                 has_return_throw=False, catches_return=False,
                 path_sites=None, kw_table=None, kw_defaults=None,
                 kw_required=0, kw_start=-1, kw_bits=-1, kwrest=-1, path='',
                 case_tables=None, line_pcs=None, line_nums=None,
                 shares_locals=False, local_names=None,
                 block_start=-1, native=0, read_plans=None,
                 shared_count=-1, private_count=-1, local_map=None,
                 has_backedge=False, has_block_send=False):
        self.read_plans = read_plans if read_plans is not None else NO_READS
        self.native = native
        self.block_start = block_start
        self.local_names = local_names if local_names is not None else []
        self.shares_locals = shares_locals
        if shared_count < 0:
            shared_count = nlocals if shares_locals else 0
        if private_count < 0:
            private_count = nlocals - shared_count
        self.shared_count = shared_count
        self.private_count = private_count
        self.local_map = local_map if local_map is not None else NO_LOCAL_MAP
        self.has_backedge = has_backedge
        self.has_block_send = has_block_send
        self.entry_jitcell = NULL_GCREF
        self.line_pcs = line_pcs if line_pcs is not None else []
        self.line_nums = line_nums if line_nums is not None else []
        self.path = path
        self.name = name
        self.code = code
        self.consts = consts
        self.iseqs = iseqs
        self.callinfos = callinfos
        self.nlocals = nlocals
        self.stack_max = stack_max
        self.nparams = nparams
        self.simple_params = simple_params
        self.opt_table = opt_table if opt_table is not None else []
        self.rest_start = rest_start
        self.post_start = post_start
        self.post_num = post_num
        self.unsupported = unsupported
        self.autosplat = autosplat
        self.has_return_throw = has_return_throw
        self.catches_return = catches_return
        self.kw_table = kw_table if kw_table is not None else []
        self.kw_defaults = kw_defaults if kw_defaults is not None else []
        self.kw_required = kw_required
        self.kw_start = kw_start
        self.kw_bits = kw_bits
        self.kwrest = kwrest
        self.catches = catches if catches is not None else []
        self.paths = paths if paths is not None else []
        self.path_sites = path_sites if path_sites is not None else []
        self.self_ops = NO_SELF_OPS
        self.once_cache = [0x24] * len(self.iseqs)
        self.once_slots = [-1] * len(self.iseqs)
        self.case_tables = case_tables if case_tables is not None else []

    @elidable
    def operates_on_self(self, pc):
        return pc in self.self_ops

    def line_for(self, pc):
        found = 0
        i = 0
        while i < len(self.line_pcs):
            if self.line_pcs[i] > pc:
                break
            found = self.line_nums[i]
            i += 1
        return found

    def repr(self):
        return '<W_ISeq %s>' % self.name


class W_CallInfo(object):
    _immutable_fields_ = ['mid', 'argc', 'simple', 'fcall', 'is_super',
                          'blockarg', 'kw_names[*]', 'kw_splat', 'splat']

    def __init__(self, mid, argc, simple=True, fcall=True, is_super=False,
                 blockarg=False, kw_names=None, kw_splat=False, splat=False):
        self.splat = splat
        self.kw_names = kw_names if kw_names is not None else []
        self.kw_splat = kw_splat
        self.blockarg = blockarg
        self.is_super = is_super
        self.mid = mid
        self.argc = argc
        self.simple = simple
        self.fcall = fcall
        self.shared_target = None
        self.rung = None
        self.ic_klass = 0
        self.ic_version = None
        self.ic_name = None
        self.ic_cls = None
        self.ic_cell = None
        self.ic_entry = None
        self.ic_more = None

    def repr(self):
        return '<W_CallInfo %s argc=%d>' % (symbols.name_of(self.mid),
                                            self.argc)
