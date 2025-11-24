from prolog import *

# 構造型の振る舞い実装
@dc.dataclass(frozen=True)
class symbol(TYPE):
    '''### シンボル
    単なる要素として扱われるほか、ルール名の指定にも使います。'''
    name: str
    def call(self, db: DB, citr: CtxItr, a: tuple[VALUE, ...] = ()) -> CtxItr:
        rules = db.rules.get((self.name, len(a)))
        if rules is None: return citr.mark_fail()
        if a: # 引数を渡された場合 name/引数長のマッチングを行う
            def fm(ctx: Scope) -> Iterator[Scope]:
                iav: list[VALUE] = [] ; iam: list[Memento] = []
                for i in a:
                    iv, im = i.deref(ctx)
                    iav.append(iv) ; iam.append(im)
                iamemento = Mementos(*iam)
                for r in rules:
                    enter_res = ctx.make_child(list(zip(iav, r.alities)))
                    if enter_res is None: continue
                    ictx, memento = enter_res
                    icitr = some(ictx)
                    for c in r.goals:
                        icitr = c.call(db, icitr)
                        if icitr.fail: break
                    else:
                        yield from (ictx for _ in icitr)
                    memento.rollback()
                    if icitr.cut: break
                iamemento.rollback()
        else: # 引数を渡されなかった場合 name/0のマッチングを行う
            def fm(ctx: Scope) -> Iterator[Scope]:
                for r in rules:
                    icitr = some(ctx)
                    for c in r.goals:
                        icitr = c.call(db, icitr)
                        if icitr.fail: break
                    else:
                        yield from icitr
                    if icitr.cut: break
        return citr.fmap(fm)
    def show(self, a: tuple[VALUE, ...] = ()) -> str:
        if a: return self.name + '(' + ', '.join(repr(i) for i in a) + ')'
        return self.name
# 二項演算子
class BINOP(TYPE):
    @property
    def _op(self) -> str: return ''
    def show(self, a: tuple[VALUE, ...] = ()) -> str:
        if a and len(a) == 2: return repr(a[0]) + f' {self._op} ' + repr(a[1])
        if a: return f"'{self._op}'(" + ', '.join(repr(i) for i in a) + ")?"
        return f"'{self._op}'"
@dc.dataclass(frozen=True)
class unify(BINOP):
    def call(self, db: DB, citr: CtxItr, a: tuple[VALUE, ...] = ()) -> CtxItr:
        if a:
            l, r = a
            def fm(ctx: Scope) -> Iterator[Scope]:
                memento = ctx.unificate(l.deref_nowrite(ctx), r.deref_nowrite(ctx))
                if memento is not None:
                    yield ctx ; memento.rollback()
            return citr.fmap(fm)
        raise PrologNonCallableError()
    @property
    def _op(self) -> str: return '='
@dc.dataclass(frozen=True)
class evnify(BINOP):
    def call(self, db: DB, citr: CtxItr, a: tuple[VALUE, ...] = ()) -> CtxItr:
        if a:
            l, r = a
            def fm(ctx: Scope) -> Iterator[Scope]:
                memento = ctx.unificate(l.deref_nowrite(ctx), r.deref_nowrite(ctx).eval(db, ctx))
                if memento is not None:
                    yield ctx ; memento.rollback()
            return citr.fmap(fm)
        raise PrologNonCallableError()
    @property
    def _op(self) -> str: return 'is'
@dc.dataclass(frozen=True)
class eq(BINOP):
    def call(self, db: DB, citr: CtxItr, a: tuple[VALUE, ...] = ()) -> CtxItr:
        if a:
            l, r = a
            return citr.filter(lambda c: l.deref_nowrite(c) == r.deref_nowrite(c))
        raise PrologNonCallableError()
    @property
    def _op(self) -> str: return '=='
@dc.dataclass(frozen=True)
class eveq(BINOP):
    def call(self, db: DB, citr: CtxItr, a: tuple[VALUE, ...] = ()) -> CtxItr:
        if a:
            l, r = a
            return citr.filter(lambda c: l.deref_nowrite(c).eval(db, c) == r.deref_nowrite(c).eval(db, c))
        raise PrologNonCallableError()
    @property
    def _op(self) -> str: return '=:='

@dc.dataclass(frozen=True)
class univ(BINOP):
    def call(self, db: DB, citr: CtxItr, a: tuple[VALUE, ...] = ()) -> CtxItr:
        if a:
            l, r = a
            def fm(ctx: Scope) -> Iterator[Scope]:
                lv, lm = l.deref(ctx) ; rv, rm = r.deref(ctx)
                if isinstance(lv, struct) and isinstance(rv, (var, cons)):
                    lv = cons(lv.t, cons_from_itr(lv.v))
                elif isinstance(lv, cons) and isinstance(rv, (var, cons)):
                    lv = cons(cons_type(), cons(lv.car, cons(lv.cdr, nil())))
                elif isinstance(lv, var) and isinstance(rv, cons):
                    if not isinstance(rv.cdr, cons): raise PrologConsObjRequiredError()
                    if isinstance(rv.car, cons_type):
                        rv = cons(*rv.cdr.get_tuple())
                    else:
                        if not isinstance(rv.car, TYPE): raise PrologTypeObjRequiredError()
                        rv = struct(rv.car, rv.cdr.get_tuple())
                else: raise PrologRuntimeError("=../2の引数が不正な組み合わせです")
                if (memento:=ctx.unificate(lv, rv)) is not None:
                    yield ctx ; memento.rollback()
                rm.rollback() ; lm.rollback()
            return citr.fmap(fm)
        raise PrologNonCallableError()
    @property
    def _op(self) -> str: return '=..'