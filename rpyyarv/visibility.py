from __future__ import absolute_import

from rpyyarv.rlib import always_inline

PUBLIC, PRIVATE, PROTECTED = 0, 1, 2
_SHOWN = 3
ON_SELF, EXPLICIT, ANONYMOUS = 0, 1, 2


def answer(owner, visibility):
    return owner | visibility


@always_inline
def owner_in(answer):
    return answer & ~_SHOWN


@always_inline
def shown_in(answer):
    return answer & _SHOWN


def make_refusal(is_kin):
    @always_inline
    def refusal(answer, how, caller):
        if how == ON_SELF:
            return PUBLIC
        shown = shown_in(answer)
        if shown == PUBLIC:
            return PUBLIC
        if shown == PROTECTED and how == EXPLICIT and \
                is_kin(caller, owner_in(answer)):
            return PUBLIC
        return shown

    return refusal
