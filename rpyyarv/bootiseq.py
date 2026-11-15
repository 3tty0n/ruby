"""Front end over an embedded CRuby: iseqw.to_a -> rawiseq objects."""

# Only this module and boot.py import rpython; the loader, the interpreter
# and their tests stay importable on plain CPython.

from rpyyarv import boot
from rpyyarv import rawiseq
from rpyyarv import to_a_layout
from rpyyarv.error import LoadError
from rpyyarv.to_a_layout import (I_BODY, I_CATCH, I_LABEL, I_LOCALS, I_MAGIC, I_MISC,
                         I_PARAMS, I_TYPE)

EVENT_PREFIX = 'RUBY_EVENT_'


def is_iseq(v):
    if not boot.is_array(v):
        return False
    if boot.ary_len(v) < 1:
        return False
    head = boot.ary_entry(v, 0)
    return boot.is_string(head) and boot.str_of(head) == to_a_layout.MAGIC


def kind_of(v):
    if boot.is_fixnum(v):
        return to_a_layout.K_INTEGER
    if boot.is_string(v):
        return to_a_layout.K_STRING
    if boot.is_symbol(v):
        return to_a_layout.K_SYMBOL
    if boot.is_array(v):
        return to_a_layout.K_ARRAY
    if boot.is_hash(v):
        return to_a_layout.K_HASH
    return boot.inspect(v)


def check(ary):
    """Refuse a to_a whose shape is not the one to_a_layout.py describes."""
    moved = 'iseq_data_to_ary in iseq.c moved a field; update to_a_layout.py'
    n = boot.ary_len(ary)
    if n != to_a_layout.LENGTH:
        raise LoadError('iseqw.to_a has %d elements, expected %d: %s'
                        % (n, to_a_layout.LENGTH, moved))
    for index, kind in to_a_layout.EXPECTED:
        found = kind_of(boot.ary_entry(ary, index))
        if found != kind:
            raise LoadError('iseqw.to_a[%d] holds %s, expected %s: %s'
                            % (index, found, kind, moved))
    magic = boot.str_of(boot.ary_entry(ary, I_MAGIC))
    if magic != to_a_layout.MAGIC:
        raise LoadError('iseqw.to_a[%d] is "%s", expected "%s": %s'
                        % (I_MAGIC, magic, to_a_layout.MAGIC, moved))


def load(iseqw):
    """A RawProgram whose iseq 0 is iseqw."""
    # CRuby's GC sees neither this RPython list nor these stack frames
    boot.rb_gc_disable()
    try:
        program = rawiseq.RawProgram('', _path(iseqw))
        pending = [boot.call0(iseqw, 'to_a')]
        i = 0
        while i < len(pending):
            _read_iseq(program, pending, pending[i])
            i += 1
    finally:
        boot.rb_gc_enable()
    return program


def argv():
    """ARGV as an Array operand; ruby_options has taken out its own options."""
    return _operand([], boot.rb_get_argv())


def _path(iseqw):
    v = boot.call0(iseqw, 'absolute_path')
    if boot.is_string(v):
        return boot.str_of(v)
    return ''


def _read_iseq(program, pending, ary):
    check(ary)
    misc = boot.ary_entry(ary, I_MISC)
    params = boot.ary_entry(ary, I_PARAMS)
    raw = rawiseq.RawISeq(
        boot.str_of(boot.ary_entry(ary, I_LABEL)),
        boot.sym_of(boot.ary_entry(ary, I_TYPE)),
        boot.ary_len(boot.ary_entry(ary, I_LOCALS)),
        _int_or(boot.hash_aref(misc, 'stack_max'), 0),
        _int_or(boot.hash_aref(params, 'lead_num'), 0),
        _extra_params(params),
        boot.ary_len(boot.ary_entry(ary, I_CATCH)),
        _catch_types(boot.ary_entry(ary, I_CATCH)),
        _int_or(boot.hash_aref(misc, 'arg_size'), 0),
        _opt_labels(params))
    program.add_iseq(raw)

    body = boot.ary_entry(ary, I_BODY)
    n = boot.ary_len(body)
    i = 0
    while i < n:
        e = boot.ary_entry(body, i)
        i += 1
        if boot.is_array(e):
            raw.add_insn(_insn(pending, e))
        elif boot.is_symbol(e):
            name = boot.sym_of(e)
            if not name.startswith(EVENT_PREFIX):
                raw.add_label(name)


def _insn(pending, e):
    operands = []
    n = boot.ary_len(e)
    i = 1
    while i < n:
        operands.append(_operand(pending, boot.ary_entry(e, i)))
        i += 1
    return rawiseq.RawInsn(boot.sym_of(boot.ary_entry(e, 0)), operands)


def _operand(pending, v):
    if boot.is_fixnum(v):
        return rawiseq.int_operand(boot.num2long(v))
    if boot.is_float(v):
        return rawiseq.float_operand(boot.num2dbl(v))
    if boot.is_nil(v):
        return rawiseq.RawOperand(rawiseq.OP_NIL)
    if boot.is_true(v):
        return rawiseq.RawOperand(rawiseq.OP_TRUE)
    if boot.is_false(v):
        return rawiseq.RawOperand(rawiseq.OP_FALSE)
    if boot.is_symbol(v):
        return rawiseq.RawOperand(rawiseq.OP_SYM, 0, boot.sym_of(v))
    if boot.is_string(v):
        return rawiseq.RawOperand(rawiseq.OP_STR, _binary(v), boot.str_of(v))
    if boot.is_array(v):
        if is_iseq(v):
            pending.append(v)
            return rawiseq.RawOperand(rawiseq.OP_ISEQ, len(pending) - 1)
        items = []
        n = boot.ary_len(v)
        i = 0
        while i < n:
            items.append(_operand(pending, boot.ary_entry(v, i)))
            i += 1
        return rawiseq.RawOperand(rawiseq.OP_ARRAY, 0, '', 0, False, items)
    if boot.is_hash(v):
        mid = boot.hash_aref(v, 'mid')
        argc = boot.hash_aref(v, 'orig_argc')
        if (boot.is_symbol(mid) or boot.is_nil(mid)) and not boot.is_nil(argc):
            name = ''
            if boot.is_symbol(mid):
                name = boot.sym_of(mid)
            return rawiseq.RawOperand(
                rawiseq.OP_CALL, boot.num2long(argc), name,
                _int_or(boot.hash_aref(v, 'flag'), 0),
                not boot.is_nil(boot.hash_aref(v, 'kw_arg')))
        pairs = boot.call0(v, 'to_a')
        items = []
        n = boot.ary_len(pairs)
        i = 0
        while i < n:
            pair = boot.ary_entry(pairs, i)
            items.append(_operand(pending, boot.ary_entry(pair, 0)))
            items.append(_operand(pending, boot.ary_entry(pair, 1)))
            i += 1
        return rawiseq.RawOperand(rawiseq.OP_HASH, 0, '', 0, False, items)
    if boot.inspect(boot.call0(v, 'class')) == 'Range':
        exclusive = boot.is_true(boot.call0(v, 'exclude_end?'))
        return rawiseq.RawOperand(
            rawiseq.OP_RANGE, 1 if exclusive else 0, '', 0, False,
            [_operand(pending, boot.call0(v, 'begin')),
             _operand(pending, boot.call0(v, 'end'))])
    return rawiseq.RawOperand(rawiseq.OP_OTHER, 0, boot.inspect(v))


def _binary(v):
    name = boot.str_of(boot.call0(boot.call0(v, 'encoding'), 'to_s'))
    if name == 'UTF-8' or name == 'US-ASCII':
        return 0
    if name == 'ASCII-8BIT':
        return 1
    raise LoadError('a String in %s is not supported' % name)


def _int_or(v, default):
    if boot.is_nil(v):
        return default
    return boot.num2long(v)


def _catch_types(catch_table):
    names = []
    n = boot.ary_len(catch_table)
    i = 0
    while i < n:
        names.append(boot.sym_of(boot.ary_entry(boot.ary_entry(catch_table, i),
                                                0)))
        i += 1
    return ','.join(names)


def _opt_labels(params):
    labels = []
    opt = boot.hash_aref(params, 'opt')
    if boot.is_nil(opt):
        return labels
    n = boot.ary_len(opt)
    i = 0
    while i < n:
        labels.append(boot.sym_of(boot.ary_entry(opt, i)))
        i += 1
    return labels


def _extra_params(params):
    names = []
    keys = boot.call0(params, 'keys')
    n = boot.ary_len(keys)
    i = 0
    while i < n:
        name = boot.sym_of(boot.ary_entry(keys, i))
        if name != 'lead_num':
            names.append(name)
        i += 1
    return ','.join(names)
