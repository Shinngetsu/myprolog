
# 処理モデル内のエラー
class PrologRuntimeError(Exception): pass
class PrologNonCallableError(PrologRuntimeError): pass
class PrologNonEvalableError(PrologRuntimeError): pass

class PrologHasNoValueVariableError(PrologRuntimeError): pass

class PrologConsCantBeTupleError(PrologRuntimeError): pass

class PrologTypeObjRequiredError(PrologRuntimeError): pass
class PrologConsObjRequiredError(PrologRuntimeError): pass