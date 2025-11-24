from collections.abc import Iterable,  Iterator

# サポート関数
def flat[A](itritr: Iterable[Iterable[A]]) -> Iterator[A]:
    '''### イテレータのフラット化'''
    for itr in itritr: yield from itr
