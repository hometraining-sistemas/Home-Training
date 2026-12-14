"""Base de datos en memoria para probar pantallas completas (Resumen, Planes, Reagendar)."""
from types import SimpleNamespace
import re
class Q:
    def __init__(s,db,t): s.db,s.t,s.f,s.cnt,s.rng,s.lim,s.mut=db,t,[],None,None,None,None
    def select(s,*a,count=None,**k): s.cnt=count; return s
    def _key(s,k):
        if '.' in k: a,b=k.split('.',1); return lambda r: (r.get(a) or {}).get(b)
        return lambda r: r.get(k)
    def eq(s,k,v): g=s._key(k); s.f.append(lambda r: g(r)==v); return s
    def neq(s,k,v): g=s._key(k); s.f.append(lambda r: g(r)!=v); return s
    def gte(s,k,v): g=s._key(k); s.f.append(lambda r: g(r) is not None and str(g(r))>=str(v)); return s
    def gt(s,k,v): g=s._key(k); s.f.append(lambda r: g(r) is not None and str(g(r))>str(v)); return s
    def lte(s,k,v): g=s._key(k); s.f.append(lambda r: g(r) is not None and str(g(r))<=str(v)); return s
    def lt(s,k,v): g=s._key(k); s.f.append(lambda r: g(r) is not None and str(g(r))<str(v)); return s
    def in_(s,k,v): g=s._key(k); s.f.append(lambda r: g(r) in v); return s
    def is_(s,k,v): g=s._key(k); s.f.append(lambda r: g(r) is None); return s
    def order(s,*a,**k): return s
    def limit(s,n): s.lim=n; return s
    def range(s,a,b): s.rng=(a,b); return s
    def maybe_single(s): s.single=True; return s
    def update(s,v): s.mut=('update',v); return s
    def insert(s,v,**k): s.mut=('insert',v); return s
    def upsert(s,v,**k): s.mut=('upsert',v); return s
    def delete(s): s.mut=('delete',None); return s
    def or_(s,*a,**k): return s
    def execute(s):
        rows=[r for r in s.db.rows.get(s.t,[]) if all(f(r) for f in s.f)]
        if s.mut:
            s.db.writes.append((s.t,s.mut,[dict(r) for r in rows]))
            if s.mut[0]=='update':
                for r in rows: r.update(s.mut[1])
            elif s.mut[0]=='delete':
                s.db.rows[s.t]=[r for r in s.db.rows.get(s.t,[]) if r not in rows]
            elif s.mut[0] in('insert','upsert'):
                v=s.mut[1] if isinstance(s.mut[1],list) else [s.mut[1]]
                stored=[]
                for x in v: x=dict(x); x.setdefault('id','new%d'%len(s.db.rows.setdefault(s.t,[]))); s.db.rows[s.t].append(x); stored.append(x)
                rows=stored
            return SimpleNamespace(data=rows,count=len(rows))
        n=len(rows)
        if s.rng: rows=rows[s.rng[0]:s.rng[1]+1]
        if s.lim: rows=rows[:s.lim]
        if getattr(s,'single',False): return SimpleNamespace(data=rows[0] if rows else None)
        return SimpleNamespace(data=rows,count=n)
class DB:
    def __init__(s,rows): s.rows=rows; s.writes=[]; s.calls=[]
    def table(s,t): return Q(s,t)
    def rpc(s,n,v): s.calls.append((n,v)); return SimpleNamespace(execute=lambda: SimpleNamespace(data=s.rpc_result(n,v)))
    def rpc_result(s,n,v): return None
