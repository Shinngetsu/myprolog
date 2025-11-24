from collections.abc import Callable, Iterator
from common import flat

type Morph[A] = Callable[[A], A]
class FuncComp[A]:
    'ネストフリーな合成関数'
    def __init__(self, *morphs: Morph[A]):
        self.morphs = morphs
    def __call__(self, x: A) -> A:
        for m in self.morphs: x = m(x)
        return x
def fcomp[A](*morphs: Morph[A]):
    '''ネストフリーな関数合成'''
    return FuncComp[A](*tuple(flat(
        m.morphs if isinstance(m, FuncComp) else (m,) # type: ignore
        for m in morphs)))
type FlatMorph[A] = Callable[[A], Iterator[A]]
class FlatFuncComp[A]:
    '別にネストフリーでもなんでもないフラット化関数の合成'
    def __init__(self, *fmorphs: FlatMorph[A]):
        self.fmorphs = fmorphs
    def __call__(self, x: A) -> Iterator[A]:
        ix = iter((x,))
        for m in self.fmorphs:
            ix = flat(m.__call__(x) for x in ix)
        return ix
def ffcomp[A](*fmorphs: FlatMorph[A]):
    '''フラット化関数の合成'''
    return FlatFuncComp(*tuple(flat(
        m.fmorphs if isinstance(m, FlatFuncComp) else (m,) # type: ignore
        for m in fmorphs)))
