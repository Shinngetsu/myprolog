'''
# Prolog処理モデル
'''
from collections.abc import Iterator, Callable, Iterable
import dataclasses as dc
from errors import *
from memento import Memento, Mementos, Memento_DoNothing
from morphs import FlatMorph, ffcomp, fcomp

# 値
class VALUE:
    '''### 値の基本クラス'''
    def call(self, db: DB, citr: CtxItr) -> CtxItr:
        '''### 述語として呼び出された際の処理'''
        raise PrologNonCallableError()
    def eval(self, db: DB, ctx: Scope) -> VALUE:
        '''### 評価処理'''
        raise PrologNonEvalableError()
    def deref(self, ctx: Scope) -> tuple[VALUE, Memento]:
        '''### デリファレンス処理
        スコープへの書き込みを含むことがあり、復元情報を一緒に返します。'''
        return self, Memento_DoNothing()
    def deref_nowrite(self, ctx: Scope) -> VALUE:
        '''### デリファレンス処理
        スコープへの書き込みを含みません。'''
        return self
class ATOM(VALUE):
    '### 構造を持たない値'

class TYPE(ATOM):
    '### 構造体の振る舞いを変更できる値'
    def call(self, db: DB, citr: CtxItr, a: tuple[VALUE,...]=()) -> CtxItr:
        return super().call(db, citr)
    def eval(self, db: DB, ctx: Scope, a: tuple[VALUE,...]=()) -> VALUE:
        return super().eval(db, ctx)
    def show(self, a: tuple[VALUE,...]=()) -> str:
        return ''
    def __repr__(self) -> str: return self.show()

# 構造データ
@dc.dataclass(frozen=True)
class struct(VALUE):
    '''### 構造値
    tによって処理の振る舞いが変わります。vは任意の長さの値です。'''
    t: TYPE
    v: tuple[VALUE,...]
    def call(self, db: DB, citr: CtxItr): return self.t.call(db, citr, self.v)
    def eval(self, db: DB, ctx: Scope) -> VALUE: return self.t.eval(db, ctx, self.v)
    def deref(self, ctx: Scope) -> tuple[VALUE, Memento]:
        vs: list[VALUE] = []
        mementos: list[Memento] = []
        for i in self.v:
            iv, im = i.deref(ctx)
            vs.append(iv)
            mementos.append(im)
        return struct(self.t, tuple(vs)), Mementos(*mementos)
    def deref_nowrite(self, ctx: Scope) -> VALUE:
        return struct(self.t, tuple(i.deref_nowrite(ctx) for i in self.v))

# Consの定義
# Consは早くしたいので特別に実装する
@dc.dataclass(frozen=True)
class cons(VALUE):
    '''### cons
    二分木でありリストでもあります。
    リストの場合、carが要素、cdrが次の値を持つconsにします。終端はnilでなければいけません。'''
    car: VALUE
    cdr: VALUE
    def deref(self, ctx: Scope) -> tuple[VALUE, Memento]:
        car, carmem = self.car.deref(ctx)
        cdr, cdrmem = self.cdr.deref(ctx)
        return cons(car, cdr), carmem.merge(cdrmem)
    def deref_nowrite(self, ctx: Scope) -> VALUE:
        return cons(self.car.deref_nowrite(ctx), self.cdr.deref_nowrite(ctx))
    def get_tuple(self) -> tuple[VALUE,...]:
        if isinstance(self.cdr, cons):
            return (self.car,) + self.cdr.get_tuple()
        raise PrologConsCantBeTupleError()
    def __repr__(self) -> str:
        try:
            return '[' + ', '.join(repr(i) for i in self.get_tuple()) + ']'
        except PrologConsCantBeTupleError:
            return '[' + repr(self.car) + '|' + repr(self.cdr) + ']'
@dc.dataclass(frozen=True, init=False)
class nil(cons):
    '''### nil
    consリストの終端子です。'''
    def __new__(cls):
        if nil.__instance is None: nil.__instance = super().__new__(cls)
        return nil.__instance
    __instance = None
    def __init__(self): pass
    def deref(self, ctx: Scope) -> tuple[VALUE, Memento]: return self, Memento_DoNothing()
    def deref_nowrite(self, ctx: Scope) -> VALUE: return self
    def get_tuple(self) -> tuple[VALUE, ...]: return ()
    def __repr__(self) -> str: return '[]'
@dc.dataclass(frozen=True)
class cons_type(ATOM):
    '''### cons型を表す値
    cons自体は構造値ではありません。
    この値は=../2でconsを型のように見せるために存在しています。'''
    def __repr__(self) -> str: return '[|]'
def cons_from_itr(itr: Iterable[VALUE]) -> cons:
    '''### イテラブルからconsを作る'''
    res = nil()
    for i in list(itr)[::-1]: res = cons(i, res)
    return res

# 変数
@dc.dataclass(frozen=True)
class var(VALUE): # 表現変数
    '''### 変数
    プログラムを構成するための変数です。'''
    name: str
    def access(self, ctx: Scope) -> VALUE|None: return ctx.vgr[self.name].ref
    def deref(self, ctx: Scope) -> tuple[VALUE, Memento]:
        if self.name in ctx.vgr:
            if (ref:=(vg:=ctx.vgr[self.name]).ref) is None:
                return RefVar(self.name, vg), Memento_DoNothing()
            return ref.deref(ctx)
        vg = ctx.vgr[self.name] = VariableGroup()
        return RefVar(self.name, vg), Memento_SetVar(self.name, ctx)
    def deref_nowrite(self, ctx: Scope) -> VALUE:
        if (v:=self.access(ctx)) is not None: return v.deref_nowrite(ctx)
        return self
    def __repr__(self) -> str: return '$' + self.name
@dc.dataclass(frozen=True)
class RefVar(VALUE): # 参照変数
    '''### 参照変数
    論理変数グループへの参照を持つ変数です。
    このオブジェクトは処理中にのみ現れ、単一化を高速化します。
    構文木に含めてはいけません。'''
    name: str
    vg: VariableGroup
    def __eq__(self, value: object) -> bool:
        return isinstance(value, RefVar) and self.name == value.name and self.vg is value.vg
    def access(self, ctx: Scope) -> VALUE|None: return self.vg.ref
    def call(self, db: DB, citr: CtxItr) -> CtxItr:
        def fm(ctx: Scope) -> Iterator[Scope]:
            if (v:=self.access(ctx)) is not None: return v.call(db, some(ctx))
            raise PrologHasNoValueVariableError()
        return citr.fmap(fm)
    def eval(self, db: DB, ctx: Scope) -> VALUE:
        if (v:=self.access(ctx)) is not None: return v.eval(db, ctx)
        raise PrologHasNoValueVariableError()
    def deref(self, ctx: Scope) -> tuple[VALUE, Memento]:
        return self.deref_nowrite(ctx), Memento_DoNothing()
    def deref_nowrite(self, ctx: Scope) -> VALUE:
        if (v:=self.access(ctx)) is not None: return v.deref_nowrite(ctx)
        return self
    def __repr__(self) -> str: return '$' + self.name + f'<{id(self.vg)}>'

@dc.dataclass(frozen=True)
class true(ATOM):
    def call(self, db: DB, citr: CtxItr) -> CtxItr: return citr
    def __repr__(self) -> str: return 'true'
@dc.dataclass(frozen=True)
class false(ATOM):
    def call(self, db: DB, citr: CtxItr) -> CtxItr: return citr.mark_fail()
    def __repr__(self) -> str: return 'false'

@dc.dataclass(frozen=True)
class cut(ATOM):
    def call(self, db: DB, citr: CtxItr) -> CtxItr:
        return citr.mark_cut()
    def __repr__(self) -> str: return '!'

# メメント
class Memento_SetVar(Memento):
    '''変数設定メメント'''
    def __init__(self, vname: str, ctx: Scope):
        self.vname = vname ; self.ctx = ctx
    def rollback(self):
        del self.ctx.vgr[self.vname]
class Memento_SetVarRef(Memento):
    def __init__(self, deps: list[VariableGroup]):
        self.deps = deps
    def rollback(self):
        for vg in self.deps: vg.ref = None
class Memento_SetVgFriend(Memento):
    def __init__(self, vg: VariableGroup): self.vg = vg
    def rollback(self):
        self.vg.friends.pop().friends.pop()

# 論理変数グループ
@dc.dataclass
class VariableGroup:
    '''### 環境変数'''
    ref: VALUE|None = None
    '決定値(Noneの場合は未決定)'
    friends: list[VariableGroup] = dc.field(default_factory=list) # type: ignore
    'フレンドリスト 相互参照です。'
    def set_ref(self, ref: VALUE) -> Memento:
        '### 参照の設定'
        deps:list[VariableGroup] = []
        self.__set_ref(ref, deps)
        return Memento_SetVarRef(deps)
    def __set_ref(self, ref: VALUE, deps: list[VariableGroup]):
        if self in deps: return
        self.ref = ref
        deps.append(self)
        for f in self.friends: f.__set_ref(ref, deps)
    def register_friend(self, frield: VariableGroup) -> Memento:
        '### フレンドの設定'
        self.friends.append(frield)
        frield.friends.append(self)
        return Memento_SetVgFriend(self)

# スコープ
@dc.dataclass
class Scope:
    '''# スコープ
    変数名と親子関係を管理します。'''
    vgr: dict[str, VariableGroup] = dc.field(default_factory=dict) # type: ignore
    parent: Scope|None = None
    def unificate(self, l: VALUE, r: VALUE) -> Memento|None:
        '''### 単一化処理
        lとrを単一化します。どちらもderef_nowrite済みである必要があります。
        
        単一化が成功するとMementoを返し、失敗時はNoneを返します。'''
        # lとrはderef_nowriteしてください。
        if l == r: return Memento_DoNothing()
        if isinstance(l, ATOM) and isinstance(r, ATOM): return
        if isinstance(l, RefVar): return self.__unificate_rvar(l.vg, r)
        if isinstance(r, RefVar): return self.__unificate_rvar(r.vg, l)
        if isinstance(l, var): return self.__unificate_var(l.name, r)
        if isinstance(r, var): return self.__unificate_var(r.name, l)
        if isinstance(l, struct) and isinstance(r, struct):
            if len(l.v) != len(r.v): return
            if l.t != r.t: return
            mems: list[Memento] = []
            for li, ri in zip(l.v, r.v):
                if (imem:=self.unificate(li, ri)) is None: break
                mems.append(imem)
            else: return Mementos(*mems)
            for m in mems[::-1]: m.rollback()
            return
        if isinstance(l, cons) and isinstance(r, cons):
            if (carmem:=self.unificate(l.car, r.car)) is None: return
            if (cdrmem:=self.unificate(l.cdr, r.cdr)) is None: carmem.rollback() ; return
            return carmem.merge(cdrmem)
    def __unificate_rvar(self, v1g: VariableGroup, val: VALUE) -> Memento:
        '''### RefVar用の単一化処理
        v1gは必ず未決定変数である必要があります。'''
        # v1gは未決定変数
        if isinstance(val, RefVar):
            return v1g.register_friend(val.vg)
        elif isinstance(val, var):
            self.vgr[val.name] = v1g
            return Memento_SetVar(val.name, self)
        else:
            return v1g.set_ref(val)
    class __Memento_Set2Var(Memento):
        def __init__(self, v1: str, v2: str, ctx: Scope):
            self.v1 = v1 ; self.v2 = v2 ; self.ctx = ctx
        def rollback(self):
            del self.ctx.vgr[self.v1]
            del self.ctx.vgr[self.v2]
    def __unificate_var(self, v1name: str, val: VALUE) -> Memento:
        '''### var用の単一化処理
        v1nameはvgrにない変数名、valはderef_nowrite済みである必要があります。'''
        # valはderef_nowrite済みのRefVarではない何か
        v1g = self.vgr.get(v1name)
        if isinstance(val, var):
            v2name = val.name ; v2g = self.vgr.get(v2name)
            if v1g is None:
                if v2g is None:
                    self.vgr[v1name] = self.vgr[v2name] = VariableGroup()
                    return Scope.__Memento_Set2Var(v1name, v2name, self)
                else:
                    self.vgr[v1name] = v2g
                    return Memento_SetVar(v1name, self)
            else:
                if v2g is None:
                    self.vgr[v2name] = v1g
                    return Memento_SetVar(v2name, self)
                else:
                    return v1g.register_friend(v2g)
        else:
            iv, im = val.deref(self)
            if v1g is None:
                vg = self.vgr[v1name] = VariableGroup(iv)
                return Mementos(
                    im,
                    Memento_SetVar(v1name, self),
                    Memento_SetVarRef([vg]))
            else:
                return Mementos(
                    im,
                    self.vgr[v1name].set_ref(iv))
    def make_child(self, conns: list[tuple[VALUE, VALUE]]) -> tuple[Scope, Memento]|None:
        '''### 子スコープの生成
        各接続ペアの間でスコープ間の単一化を行い、新しい子スコープを生成して返します。
        connsは、第一要素が親側、第二要素が子側です。
        親側はderef済みである必要があり、子側はRefVarを含んではいけません。'''
        # connsのarg要素はderef済み, アリティはRefVarを含んではいけません
        child = Scope({}, self)
        mems: list[Memento] = []
        for arg, ali in conns:
            if (mem:=child.__unificate_between_parent(arg, ali)) is None: break
            mems.append(mem)
        else: return child, Mementos(*mems)
        for m in mems[::-1]: m.rollback()
    def __unificate_between_parent(self, arg: VALUE, ali: VALUE) -> Memento|None:
        '''### make_child用のメソッドです
        親との間で単一化します。argが親側、aliが子側です。
        argはderef済みである必要があり、aliはRefVarを含んではいけません。'''
        # argはderef済み(RefVar, ATOM, struct, consのどれか)
        # aliはRefVar以外
        if arg == ali: return Memento_DoNothing()
        if isinstance(arg, ATOM) and isinstance(ali, ATOM): return
        if isinstance(arg, RefVar):
            arvg = arg.vg
            if isinstance(ali, var):
                if ali.name in self.vgr:
                    return arvg.register_friend(self.vgr[ali.name])
                else:
                    self.vgr[ali.name] = arvg
                    return Memento_SetVar(ali.name, self)
            else:
                alv, alm = ali.deref(self)
                return Mementos(
                    alm,
                    arvg.set_ref(alv))
        if isinstance(ali, var):
            # argはATOM, struct, consのどれか
            if ali.name in self.vgr:
                return self.vgr[ali.name].set_ref(arg)
            else:
                alvg = self.vgr[ali.name] = VariableGroup(arg)
                return Memento_SetVar(ali.name, self).merge(Memento_SetVarRef([alvg]))
        if isinstance(arg, struct) and isinstance(ali, struct):
            if arg.t != ali.t: return
            if len(arg.v) != len(ali.v): return
            mems: list[Memento] = []
            for arv, alv in zip(arg.v, ali.v):
                mem = self.__unificate_between_parent(arv, alv)
                if mem is None: break
                mems.append(mem)
            else: return Mementos(*mems)
            for m in mems[::-1]: m.rollback()
            return
        if isinstance(arg, cons) and isinstance(ali, cons):
            if (carmem:=self.__unificate_between_parent(arg.car, ali.car)) is None: return
            if (cdrmem:=self.__unificate_between_parent(arg.cdr, ali.cdr)) is None: carmem.rollback() ; return
            return carmem.merge(cdrmem)
    def __repr__(self) -> str:
        res = ''
        if self.parent is not None: res += repr(self.parent) + ' >> '
        return res + ', '.join(f'{n} = {repr(v.ref.deref_nowrite(self))}' for n, v in self.vgr.items() if v.ref is not None)

class CtxItr:
    '''### スコープイテレータ
    - cut: カットフラグです。イテレータで管理することでオーバーヘッドを抑えています。
    - fail: 失敗フラグです。処理側はイテレータを呼び出すまでもなく処理を中断できます。'''
    def __init__(self, itr: Iterator[Scope]|None, cut: bool=False):
        if itr is None: self.fail = True
        else: self.__itr = itr ; self.fail = False
        self.cut = cut
    def __iter__(self) -> CtxItr: return self
    def __next__(self) -> Scope:
        if self.fail: raise StopIteration
        try: return next(self.__itr)
        except StopIteration: self.fail = True ; raise
    def mark_fail(self) -> CtxItr: self.fail = True ; return self
    def mark_cut(self) -> CtxItr: self.cut = True ; return self
    def fmap(self, fmapper: FlatMorph[Scope]) -> CtxItr:
        '''### フラット写像
        イテレータ化関手を使い、フラット化したシーケンスを生成します。'''
        if self.fail: return self
        return FmapCtxItr(fmapper, self)
    def map(self, mapper: Callable[[Scope], Scope]) -> CtxItr:
        '''### 写像
        要素の写像を生成します。'''
        if self.fail: return self
        return MapCtxItr(mapper, self)
    def filter(self, filter: Callable[[Scope], bool]) -> CtxItr:
        '''### フィルタ
        述語を満たさない要素を排除します。'''
        if self.fail: return self
        return FilterCtxItr(filter, self)
def some(ctx: Scope) -> CtxItr: return CtxItr(iter((ctx,)))
def fail(cut: bool=False) -> CtxItr: return CtxItr(None, cut)
class FmapCtxItr(CtxItr):
    def __init__(self, fn: FlatMorph[Scope], parent: CtxItr):
        self.fn = fn ; self.parent = parent
        self.cut = self.parent.cut
        try: self.__pitr = fn(next(parent))
        except StopIteration: self.fail = True
        else: self.fail = False
    def __next__(self) -> Scope:
        if self.fail: raise StopIteration
        while True:
            try: return next(self.__pitr)
            except StopIteration:
                try: self.__pitr = self.fn(next(self.parent))
                except StopIteration:
                    self.fail = True ; raise StopIteration
    def fmap(self, fmapper: FlatMorph[Scope]) -> CtxItr:
        if self.fail: return self
        return FmapCtxItr(ffcomp(fmapper, self.fn), self.parent)
class MapCtxItr(CtxItr):
    '''### 写像用のコンテキストイテレータ
    写像の重ね掛けがある場合、コールスタックを抑える関数合成を行います。'''
    def __init__(self, fn: Callable[[Scope], Scope], parent: CtxItr):
        self.fn = fn ; self.parent = parent
        self.cut = self.parent.cut
        self.fail = self.parent.fail
    def __next__(self) -> Scope:
        if self.fail: raise StopIteration
        try: return self.fn(next(self.parent))
        except StopIteration: self.fail = True ; raise
    def map(self, mapper: Callable[[Scope], Scope]) -> CtxItr:
        return MapCtxItr(fcomp(mapper, self.fn), self.parent)
class FilterCtxItr(CtxItr):
    def __init__(self, fn: Callable[[Scope], bool], parent: CtxItr):
        self.fn = fn ; self.parent = parent
        self.cut = self.parent.cut
        self.fail = self.parent.fail
    def __next__(self) -> Scope:
        if self.fail: raise StopIteration
        try:
            while not self.fn(res:=next(self.parent)): pass
            return res
        except StopIteration: self.fail = True ; raise

@dc.dataclass(frozen=True)
class Rule:
    '''### ルール'''
    name: str
    alities: tuple[VALUE,...]
    goals: tuple[VALUE]
    def __repr__(self) -> str:
        return f'{self.name}({', '.join(repr(i) for i in self.alities)}) :- {', '.join(repr(g) for g in self.goals)}'

@dc.dataclass
class DB:
    '''### データベース'''
    rules: dict[tuple[str, int], list[Rule]]
    def ask(self, *goals: VALUE) -> CtxItr:
        citr = some(Scope())
        for goal in goals:
            citr = goal.call(self, citr)
            if citr.fail: return citr
        return citr

