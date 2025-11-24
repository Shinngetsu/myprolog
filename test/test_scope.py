
from prolog import *
from copy import deepcopy

def test_construct():
    Scope()

def test_unify_samevalues_succ():
    s1 = symbol('a')
    s2 = symbol('a')
    ctx = Scope()
    start_ctx = deepcopy(ctx)

    mem = ctx.unificate(s1, s2)
    assert isinstance(mem, Memento)

    mem.rollback()
    assert start_ctx == ctx

    
def test_unify_notsamevalues_fail():
    s1 = symbol('a')
    s2 = symbol('b')
    ctx = Scope()

    mem = ctx.unificate(s1, s2)
    assert mem is None
    
def test_unify_samevariables_succ():
    s1 = var('A')
    s2 = var('A')
    ctx = Scope()
    start_ctx = deepcopy(ctx)

    mem = ctx.unificate(s1, s2)
    assert isinstance(mem, Memento)

    mem.rollback()
    assert start_ctx == ctx
    
def test_unify_notsamevariables_succ():
    s1 = var('A')
    s2 = var('B')
    ctx = Scope()
    start_ctx = deepcopy(ctx)

    mem = ctx.unificate(s1, s2)
    assert isinstance(mem, Memento)

    mem.rollback()
    assert start_ctx == ctx

def test_unify_samestruct_succ():
    s1 = struct(symbol('a'), (symbol('b'), symbol('c')))
    s2 = struct(symbol('a'), (symbol('b'), symbol('c')))
    ctx = Scope()
    start_ctx = deepcopy(ctx)

    mem = ctx.unificate(s1, s2)
    assert isinstance(mem, Memento)

    mem.rollback()
    assert start_ctx == ctx

def test_unify_notsamestruct_fail():
    s1 = struct(symbol('a'), (symbol('b'), symbol('c')))
    s2 = struct(symbol('a'), (symbol('b'),))
    ctx = Scope()

    mem = ctx.unificate(s1, s2)
    assert mem is None

def test_unify_assign():
    s1 = var('A')
    s2 = symbol('foo')
    ctx = Scope()
    start_ctx = deepcopy(ctx)

    mem = ctx.unificate(s1, s2)
    assert isinstance(mem, Memento)
    assert ctx.vgr['A'].ref == symbol('foo')

    mem.rollback()
    assert start_ctx == ctx

def test_unify_assign_instruct():
    s1 = struct(symbol('foo'), (var('A'),))
    s2 = struct(symbol('foo'), (symbol('foo'),))
    ctx = Scope()
    start_ctx = deepcopy(ctx)

    mem = ctx.unificate(s1, s2)
    assert isinstance(mem, Memento)
    assert ctx.vgr['A'].ref == symbol('foo')

    mem.rollback()
    assert start_ctx == ctx

def test_child_noconn():
    conns: list[tuple[VALUE, VALUE]] = []
    ctx = Scope() 
    start_ctx = deepcopy(ctx)

    res = ctx.make_child(conns)
    assert res is not None
    _, mem = res
    assert isinstance(mem, Memento)

    mem.rollback()
    assert start_ctx == ctx


def prepare_conns(ctx: Scope, *pairs: tuple[VALUE, VALUE]) -> tuple[list[tuple[VALUE, VALUE]], Memento]:
    mems: list[Memento] = []
    res: list[tuple[VALUE, VALUE]] = []
    for ar, al in pairs:
        ar, am = ar.deref(ctx)
        res.append((ar, al))
        mems.append(am)
    return res, Mementos(*mems)

def test_child_samevalconn_succ():
    ctx = Scope() 
    start_ctx = deepcopy(ctx)
    conns, imem = prepare_conns(ctx,
        (symbol('foo'), symbol('foo')),)

    res = ctx.make_child(conns)
    assert res is not None
    _, mem = res
    assert isinstance(mem, Memento)

    mem.rollback()
    imem.rollback()
    assert start_ctx == ctx

def test_child_notsamevalconn_fail():
    ctx = Scope() 
    start_ctx = deepcopy(ctx)
    conns, imem = prepare_conns(ctx,
        (symbol('foo'), symbol('bar')),)

    res = ctx.make_child(conns)
    assert res is None

    imem.rollback()
    assert start_ctx == ctx

def test_child_assign_succ():
    ctx = Scope() 
    start_ctx = deepcopy(ctx)
    conns, imem = prepare_conns(ctx,
        (var('A'), symbol('foo')),)

    res = ctx.make_child(conns)
    assert res is not None
    _, mem = res
    assert isinstance(mem, Memento)
    assert ctx.vgr['A'].ref == symbol('foo')

    mem.rollback()
    imem.rollback()
    assert start_ctx == ctx

def test_child_assign_vg_succ():
    ctx = Scope() 
    start_ctx = deepcopy(ctx)
    conns, imem = prepare_conns(ctx,
        (var('A'), var('X')),
        (var('B'), var('X')),)

    res = ctx.make_child(conns)
    assert res is not None
    _, mem = res
    assert isinstance(mem, Memento)
    assert ctx.vgr['A'] is ctx.vgr['B'].friends[0]

    mem.rollback()
    imem.rollback()
    assert start_ctx == ctx



