"""class.c: class/module definition, ancestry, method lookup."""
from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot._core import (_ext, _v, VALUE, INTP, _enter_status,
                                _leave_status, take_errinfo)
from rpyyarv.boot._shim import shim


rb_patch_method_equality = _ext('rpyyarv_patch_method_equality', [], lltype.Void,
                                reenters=True)


define_class = shim('define_class', 'VALUE cbase, ID rid, VALUE super_v',
                    'VALUE', 'rb_define_class_id_under(cbase, rid, super_v)',
                    protect='Class.new')

# rb_define_module_id_under reopens an existing module, so no lookup.
define_module = shim('define_module', 'VALUE cbase, ID rid', 'VALUE',
                     'rb_define_module_id_under(cbase, rid)',
                     protect='Module.new')

rb_class_superclass = shim('class_superclass', 'VALUE klass', 'VALUE',
                           'rb_class_superclass(klass)',
                           protect='class_superclass', raw=True)

# The receiver may have one and is unfrozen (vm_insnhelper.c:6035).
singleton_class = shim('singleton_class', 'VALUE obj', 'VALUE',
                       'rb_singleton_class(obj)', protect='singleton_class')

# No such method, or klass is not a Module: Qnil, never an error.
method_owner = shim('method_owner', 'VALUE klass, ID rid', 'VALUE',
                    'rb_rpyyarv_method_owner(klass, rid)')

# The method entry (a C method or a CRuby ISeq one) a send of rid to an
# instance of klass enters, as an address, or 0 (vm_eval.c
# rb_rpyyarv_send_entry). May allocate a complemented entry.
send_entry = shim('send_entry', 'VALUE klass, ID rid', 'VALUE',
                  '(VALUE)rb_rpyyarv_send_entry(klass, rid)')

# The method entry a super from owner's rid lands on for an instance of
# klass, or 0 (vm_eval.c rb_rpyyarv_super_entry); expect is the owner
# super_owner gave, so both answers agree.
super_entry = shim('super_entry',
                   'VALUE klass, VALUE owner, ID rid, VALUE expect', 'VALUE',
                   '(VALUE)rb_rpyyarv_super_entry(klass, owner, rid, expect)')

# The class or module a class variable read from klass reaches, or 0
# (variable.c rb_rpyyarv_cvar_holder). Runs no Ruby code.
cvar_holder = shim('cvar_holder', 'VALUE klass, ID rid', 'VALUE',
                   'rb_rpyyarv_cvar_holder(klass, rid)')

# Diagnostics (RPYYARV_COVERAGE): which test of send_entry refuses klass#rid
# (vm_eval.c rb_rpyyarv_send_entry_why), and how many resolved sends the host
# entry handed to the generic send at run time (0 class, 1 invalidated,
# 2 private with an explicit receiver).
send_entry_why = shim('send_entry_why', 'VALUE klass, ID rid', 'int',
                      'rb_rpyyarv_send_entry_why(klass, rid)')
call_entry_declines = shim('call_entry_declines', 'int which', 'long',
                           'rb_rpyyarv_call_entry_declines(which)',
                           reenters=False, gc=False)

# attr_reader's ivar ID (attr_writer's when writer), through aliases;
# negated when private, 0 for any other method. 3/1 are vm_method.c's
# BOUND_RESPONDS|BOUND_PRIVATE and BOUND_PRIVATE.
attr_ivar = shim('attr_ivar', 'VALUE klass, ID mid, int writer', 'long', '''
    const rb_method_definition_t *def;
    VALUE owner;
    if (!RB_TYPE_P(klass, T_CLASS)) return 0;
    owner = rb_rpyyarv_method_owner(klass, mid);
    if (NIL_P(owner)) return 0;
    def = rb_rpyyarv_method_def(owner, mid);
    while (def && def->type == VM_METHOD_TYPE_ALIAS)
        def = def->body.alias.original_me->def;
    if (!def || def->type !=
            (writer ? VM_METHOD_TYPE_ATTRSET : VM_METHOD_TYPE_IVAR))
        return 0;
    if (rb_method_boundp(klass, mid, 3)) return (long)def->body.attr.id;
    if (!rb_method_boundp(klass, mid, 1)) return -(long)def->body.attr.id;
    return 0;''')

rb_super_owner = _ext('rpyyarv_super_owner', [VALUE, VALUE, VALUE], VALUE,
                      reenters=True)


rb_super_method = _ext('rpyyarv_super_method', [VALUE, VALUE, VALUE], VALUE,
                       reenters=True)


rb_responds = _ext('rpyyarv_responds', [VALUE, VALUE], rffi.INT,
                   reenters=True)


rb_class_le = _ext('rpyyarv_class_le', [VALUE, VALUE], rffi.INT,
                   reenters=True)


# 2 is vm_get_ev_const's cbase form: a hit on Object does not count.
const_defined = shim('const_defined', 'VALUE klass, ID rid, int inherit',
                     'bool', '''
    if (inherit == 2) return rb_const_defined_from(klass, rid) ? 1 : 0;
    return (inherit ? rb_const_defined(klass, rid)
                    : rb_const_defined_at(klass, rid)) ? 1 : 0;''',
                     reenters=False)

method_defined = shim('method_defined',
                      'VALUE obj, ID rid, int include_private', 'bool',
                      'rb_obj_respond_to(obj, rid, include_private)')


def class_le(klass, target):
    """Module#<=: 1 below or equal, 0 not, -1 when target is not a Module."""
    return rffi.cast(lltype.Signed, rb_class_le(_v(klass), _v(target)))


def responds(klass, sym):
    """Every instance of klass responds to sym: 1 yes, 0 no, -1 unanswerable."""
    return rffi.cast(lltype.Signed, rb_responds(_v(klass), _v(sym)))


def super_owner(klass, owner, rid):
    """The module `super` from owner's rid reaches next, or Qnil."""
    return rffi.cast(lltype.Signed,
                     rb_super_owner(_v(klass), _v(owner), _v(rid)))


def super_method(klass, owner, rid):
    """The UnboundMethod `super` from owner's rid calls, or Qnil."""
    return rffi.cast(lltype.Signed,
                     rb_super_method(_v(klass), _v(owner), _v(rid)))


def class_superclass(klass):
    state = _enter_status()
    v = rb_class_superclass(_v(klass), state)
    failed = _leave_status(state)
    ret = rffi.cast(lltype.Signed, v)
    if failed:
        take_errinfo()
        return 0
    return ret


# ---- refinements (eval.c, vm.c rb_rpyyarv_*) ----

# The refinements hash a scope seeing refs sees after `using module`.
using_refinements = shim('using_refinements', 'VALUE refs, VALUE module',
                         'VALUE', 'rb_rpyyarv_using(refs, module)',
                         protect='using')

# Module#refine's setup; rpyyarv runs the block itself.
refine_setup = shim('refine_setup', 'VALUE module, VALUE klass', 'VALUE',
                    'rb_rpyyarv_refine(module, klass)', protect='refine')

# The live hash a refine block of module sees (rb_yield_refine_block).
activated_refinements = shim(
    'activated_refinements', 'VALUE module', 'VALUE',
    'rb_attr_get(module, rb_intern("__activated_refinements__"))')

refinement_names = shim('refinement_names', 'VALUE refs', 'VALUE',
                        'refinement_names_ary(refs)',
                        protect='refinement_names')

is_refinement = shim('is_refinement', 'VALUE klass', 'bool',
                     '!SPECIAL_CONST_P(klass) && RB_TYPE_P(klass, T_MODULE) '
                     '&& FL_TEST(klass, RMODULE_IS_REFINEMENT)',
                     reenters=False, gc=False)

# What a send of rid under refs reaches, when refinements change it: the
# def's address (0 when they do not), its owner, and its visibility.
refined_def = shim('refined_def', 'VALUE klass, ID rid, VALUE refs', 'long', '''
    const rb_method_entry_t *me = rb_rpyyarv_refined_method(klass, rid, refs);
    return me ? (long)me->def : 0;''')

refined_owner = shim('refined_owner', 'VALUE klass, ID rid, VALUE refs',
                     'VALUE', '''
    const rb_method_entry_t *me = rb_rpyyarv_refined_method(klass, rid, refs);
    return me ? me->owner : Qnil;''')

# The visibility of what a send of rid under refs reaches when refinements
# change it (rb_method_visibility_t), else -1.
refined_visi = shim('refined_visi', 'VALUE klass, ID rid, VALUE refs', 'long',
                    '''
    const rb_method_entry_t *me = rb_rpyyarv_refined_method(klass, rid, refs);
    return me ? (long)METHOD_ENTRY_VISI(me) : -1;''')
