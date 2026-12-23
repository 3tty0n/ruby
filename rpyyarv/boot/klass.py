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

define_module = shim('define_module', 'VALUE cbase, ID rid', 'VALUE',
                     'rb_define_module_id_under(cbase, rid)',
                     protect='Module.new')

rb_class_superclass = shim('class_superclass', 'VALUE klass', 'VALUE',
                           'rb_class_superclass(klass)',
                           protect='class_superclass', raw=True)

singleton_class = shim('singleton_class', 'VALUE obj', 'VALUE',
                       'rb_singleton_class(obj)', protect='singleton_class')

method_owner = shim('method_owner', 'VALUE klass, ID rid', 'VALUE',
                    'rb_rpyyarv_method_owner(klass, rid)',
                    reenters=False, gc=False)

method_def = shim('method_def', 'VALUE klass, ID rid', 'VALUE',
                  '(VALUE)rb_rpyyarv_method_def(klass, rid)')

basic_method_p = shim('basic_method_p', 'VALUE klass, ID rid', 'bool',
                      'rb_rpyyarv_basic_method_p(klass, rid)',
                      reenters=False, gc=False)

method_visibility = shim('method_visibility', 'VALUE klass, ID rid', 'int',
                         'rb_rpyyarv_method_visibility(klass, rid)',
                         reenters=False, gc=False)

struct_accessor = shim('struct_accessor', 'VALUE klass, ID rid', 'long', '''
    const rb_method_definition_t *def;
    VALUE owner = rb_rpyyarv_method_owner(klass, rid);
    if (NIL_P(owner) || !rb_method_boundp(klass, rid, 3)) return -1;
    def = rb_rpyyarv_method_def(owner, rid);
    while (def && def->type == VM_METHOD_TYPE_ALIAS)
        def = def->body.alias.original_me->def;
    if (!def || def->type != VM_METHOD_TYPE_OPTIMIZED) return -1;
    if (def->body.optimized.type != OPTIMIZED_METHOD_TYPE_STRUCT_AREF &&
        def->body.optimized.type != OPTIMIZED_METHOD_TYPE_STRUCT_ASET)
        return -1;
    return (long)def->body.optimized.index;''')

send_entry = shim('send_entry', 'VALUE klass, ID rid', 'VALUE',
                  '(VALUE)rb_rpyyarv_send_entry(klass, rid)')

super_entry = shim('super_entry', 'VALUE klass, VALUE owner, ID rid', 'VALUE',
                   '(VALUE)rb_rpyyarv_super_entry(klass, owner, rid)')

super_owner = shim('super_owner', 'VALUE klass, VALUE owner, ID rid', 'VALUE',
                   'rb_rpyyarv_super_owner(klass, owner, rid)')

super_method = shim('super_method', 'VALUE klass, VALUE owner, ID rid',
                    'VALUE', 'rb_rpyyarv_super_method(klass, owner, rid)')

super_missing = shim('super_missing', '', 'void', 'rb_rpyyarv_super_missing();',
                     reenters=False, gc=False)

innermost_visibility = shim('innermost_visibility', 'VALUE klass, ID rid',
                            'int',
                            'rb_rpyyarv_innermost_visibility(klass, rid)',
                            reenters=False, gc=False)

body_owner = shim('body_owner', 'VALUE klass, ID rid', 'VALUE',
                  'rb_rpyyarv_body_owner(klass, rid)',
                  reenters=False, gc=False)

cvar_holder = shim('cvar_holder', 'VALUE klass, ID rid', 'VALUE',
                   'rb_rpyyarv_cvar_holder(klass, rid)')

send_entry_why = shim('send_entry_why', 'VALUE klass, ID rid', 'int',
                      'rb_rpyyarv_send_entry_why(klass, rid)')
entry_guest_def = shim('entry_guest_def', 'VALUE cme', 'VALUE', '''
    const rb_callable_method_entry_t *e = (const rb_callable_method_entry_t *)cme;
    if (!e || e->def->type != VM_METHOD_TYPE_CFUNC) return 0;
    if ((void *)e->def->body.cfunc.func != (void *)rpyyarv_trampoline) return 0;
    return (VALUE)e->def;''', reenters=False, gc=False)
entry_iseq_kind = shim('entry_iseq_kind', 'VALUE cme', 'int', '''
    const rb_callable_method_entry_t *e = (const rb_callable_method_entry_t *)cme;
    VALUE path;
    if (e->def->type != VM_METHOD_TYPE_ISEQ) return 0;
    path = pathobj_path(ISEQ_BODY(e->def->body.iseq.iseqptr)->location.pathobj);
    if (RB_TYPE_P(path, T_STRING) && RSTRING_LEN(path) > 10 &&
        memcmp(RSTRING_PTR(path), "<internal:", 10) == 0) return 1;
    return 2;''', reenters=False, gc=False)
entry_code = shim('entry_code', 'VALUE cme, int which', 'VALUE', '''
    const rb_method_definition_t *def = ((const rb_callable_method_entry_t *)cme)->def;
    if (def->type != VM_METHOD_TYPE_CFUNC) return 0;
    return (VALUE)(which == 0 ? (void *)def->body.cfunc.func
                              : (void *)def->body.cfunc.invoker);''',
                  reenters=False, gc=False)
entry_arity = shim(
    'entry_arity', 'VALUE cme', 'int',
    '((const rb_callable_method_entry_t *)cme)->def->body.cfunc.argc',
    reenters=False, gc=False)
entry_private = shim(
    'entry_private', 'VALUE cme', 'bool',
    'METHOD_ENTRY_VISI((const rb_callable_method_entry_t *)cme) == '
    'METHOD_VISI_PRIVATE', reenters=False, gc=False)
entry_owner = shim('entry_owner', 'VALUE cme', 'VALUE',
                   '((const rb_callable_method_entry_t *)cme)->owner',
                   reenters=False, gc=False)
entry_original_id = shim(
    'entry_original_id', 'VALUE cme', 'VALUE',
    '(VALUE)((const rb_callable_method_entry_t *)cme)->def->original_id',
    reenters=False, gc=False)
entry_public = shim(
    'entry_public', 'VALUE cme', 'bool',
    'METHOD_ENTRY_VISI((const rb_callable_method_entry_t *)cme) == '
    'METHOD_VISI_PUBLIC', reenters=False, gc=False)
call_entry_declines = shim('call_entry_declines', 'int which', 'long',
                           'rb_rpyyarv_call_entry_declines(which)',
                           reenters=False, gc=False)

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

rb_responds = _ext('rpyyarv_responds', [VALUE, VALUE], rffi.INT,
                   reenters=True)


rb_class_le = _ext('rpyyarv_class_le', [VALUE, VALUE], rffi.INT,
                   reenters=True)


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
    return rffi.cast(lltype.Signed, rb_class_le(_v(klass), _v(target)))


def responds(klass, sym):
    return rffi.cast(lltype.Signed, rb_responds(_v(klass), _v(sym)))


def class_superclass(klass):
    state = _enter_status()
    v = rb_class_superclass(_v(klass), state)
    failed = _leave_status(state)
    ret = rffi.cast(lltype.Signed, v)
    if failed:
        take_errinfo()
        return 0
    return ret


using_refinements = shim('using_refinements', 'VALUE refs, VALUE module',
                         'VALUE', 'rb_rpyyarv_using(refs, module)',
                         protect='using')

refine_setup = shim('refine_setup', 'VALUE module, VALUE klass', 'VALUE',
                    'rb_rpyyarv_refine(module, klass)', protect='refine')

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

refined_def = shim('refined_def', 'VALUE klass, ID rid, VALUE refs', 'long', '''
    const rb_method_entry_t *me = rb_rpyyarv_refined_method(klass, rid, refs);
    return me ? (long)me->def : 0;''')

refined_owner = shim('refined_owner', 'VALUE klass, ID rid, VALUE refs',
                     'VALUE', '''
    const rb_method_entry_t *me = rb_rpyyarv_refined_method(klass, rid, refs);
    return me ? me->owner : Qnil;''')

refined_visi = shim('refined_visi', 'VALUE klass, ID rid, VALUE refs', 'long',
                    '''
    const rb_method_entry_t *me = rb_rpyyarv_refined_method(klass, rid, refs);
    return me ? (long)METHOD_ENTRY_VISI(me) : -1;''')
