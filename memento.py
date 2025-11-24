import abc
from common import flat

class Memento(abc.ABC):
    '''### 処理を巻き戻すための仕組み
    すべてのメメントは、処理の逆順にrollbackを呼び出す必要があります。'''
    @abc.abstractmethod
    def rollback(self): pass
    def merge(self, other: Memento) -> Memento: return Mementos(self, other)
class Mementos(Memento):
    '''### 集積メメント
    items要素は巻き戻す順番になっています。__init__では処理した順番で設定してください。'''
    def __init__(self, *items: Memento):
        self.items = tuple(flat(
            i.items if isinstance(i, Mementos) else (i,)
            for i in items[::-1] if not isinstance(i, Memento_DoNothing)))
    def rollback(self):
        for i in self.items: i.rollback()
class Memento_DoNothing(Memento):
    '''何もしないメメント'''
    def rollback(self): pass
    def merge(self, other: Memento) -> Memento: return other
