from rpyyarv.rlib import dont_look_inside


class _Promotion(object):
    _immutable_fields_ = ['active?']

    def __init__(self):
        self.active = False


promotion = _Promotion()


class _Interrupts(object):
    def __init__(self):
        self.flag = 0


interrupts = _Interrupts()


@dont_look_inside
def activate():
    promotion.active = True
