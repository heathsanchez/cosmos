"""Offline COSMOS historical statistics qualification on isolated QuestDB 10.2.0.

Executes the pinned upstream Python functions from their AST and the pinned
Ruby aggregation/decoder methods from their original source lines.
Uses SQL INSERT, not full COSMOS/QWP ingestion. Finite-only is a candidate
policy, not an approved COSMOS contract. No live telemetry or commands.
"""
import ast
import base64
import json
import math
import random
import statistics
import struct
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PY = Path("openc3/python/openc3/utilities/questdb_client.py")
RB = Path("openc3/lib/openc3/utilities/questdb_client.rb")

def upstream():
    tree = ast.parse(PY.read_text())
    names = {"encode_float_special_values", "decode_float_special_values"}
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    nodes += [n for n in tree.body if isinstance(n, ast.Assign)
              and any(isinstance(t, ast.Name) and t.id.startswith("FLOAT") and "SENTINEL" in t.id
                      or isinstance(t, ast.Name) and t.id.startswith("FLOAT32") and "STORED" in t.id
                      for t in n.targets)]
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "QuestDBClient")
    methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in
               {"build_aggregation_selects", "numeric_column_type"}]
    cls.body = methods
    ns = {"math": math}
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes+[cls], type_ignores=[])), str(PY), "exec"), ns)
    return ns

def ruby_selects():
    # Exact method boundary at the pinned revision; no replacement algorithm.
    src = """
require 'json'
lines = File.readlines(ARGV.fetch(0))
class QuestDBClient
end
QuestDBClient.class_eval(lines[521...556].join, ARGV[0], 522)
puts JSON.generate(['RAW','CONVERTED'].map { |t| QuestDBClient.build_aggregation_selects('VALUE', t.to_sym).first })
"""
    return json.loads(subprocess.check_output(["ruby", "-e", src, str(RB)], text=True))

NS = upstream()
ENC = NS["encode_float_special_values"]
DEC = NS["decode_float_special_values"]
AUTH = "Basic " + base64.b64encode(b"admin:admin").decode()

def sql(query):
    url = "http://127.0.0.1:9000/exec?" + urlencode({"query": query})
    try:
        with urlopen(Request(url, headers={"Authorization": AUTH}), timeout=30) as resp:
            data = json.load(resp)
    except Exception as exc:
        if hasattr(exc, "read"):
            raise RuntimeError((query, exc.read().decode())) from exc
        raise
    if "error" in data:
        raise RuntimeError((query, data))
    return data.get("dataset", [])

def f32(v):
    return struct.unpack("!f", struct.pack("!f", v))[0]

def stored(v, bits):
    encoded = ENC(v, bits)
    return f32(encoded) if bits == 32 else encoded

def sentinel_set(bits):
    return [stored(v, bits) for v in (float("inf"), -float("inf"), float("nan"))]

def oracle(xs, bits):
    finite = [stored(x, bits) for x in xs if math.isfinite(x)]
    if not finite:
        return [None, None, None, None, len(xs)]
    return [min(finite), max(finite), math.fsum(finite)/len(finite),
            statistics.stdev(finite) if len(finite) > 1 else None, len(xs)-len(finite)]

def matches(a, b):
    if a is None or b is None:
        return a is b
    return math.isfinite(a) and math.isfinite(b) and math.isclose(a, b, rel_tol=1e-8, abs_tol=1e-8)

def stamp(day, second):
    return (datetime(2020, 1, 1, tzinfo=timezone.utc)+timedelta(days=day, seconds=second)).strftime("%Y-%m-%dT%H:%M:%S.000000000Z")

def cases():
    special = [float("nan"), float("inf"), -float("inf")]
    yield [10., 12.]
    for v in special:
        yield [10., v, 12.]
    yield special
    yield [10., 12.] + special
    yield [0., 0., 0.]
    yield [-1., 1.]
    rng = random.Random(20261208)
    for i in range(120):
        xs = [rng.uniform(-10000,10000) for _ in range(rng.randint(2,12))]
        if i % 3 == 1:
            xs += [rng.choice(special)]
        elif i % 3 == 2:
            xs = [rng.choice(special) for _ in range(rng.randint(2,8))]
        yield xs

def finite_query(col, bits):
    value = 'cast("' + col + '" as double)'
    predicate = " OR ".join(value + " = " + repr(x) for x in sentinel_set(bits))
    expr = "CASE WHEN " + predicate + " THEN NULL ELSE " + value + " END"
    return [f'{agg}({expr}) as a{i}' for i,agg in enumerate(("min","max","avg","stddev"))] + [
        f"sum(CASE WHEN {predicate} THEN 1 ELSE 0 END) as invalid_count"]

def query(table, fragments, interval):
    # Mirrors the upstream PACKET-time reduced query (timestamp cast + SAMPLE BY).
    return sql('SELECT CAST(PACKET_TIMESECONDS AS LONG) as PACKET_TIMESECONDS, ' +
               ", ".join(fragments) + f' FROM "{table}" SAMPLE BY {interval} ALIGN TO CALENDAR ORDER BY PACKET_TIMESECONDS')

def main():
    for _ in range(90):
        try:
            sql("select 1")
            break
        except Exception:
            time.sleep(1)
    else:
        raise RuntimeError("QuestDB did not become ready")
    py = [NS["QuestDBClient"].build_aggregation_selects("VALUE", t)[0] for t in ("RAW","CONVERTED")]
    rb = ruby_selects()
    assert py == rb, (py, rb)
    print("Exact upstream Ruby/Python SQL parity:", py, flush=True)
    fixtures = list(cases())
    result = {"upstream_ruby_python_selects_equal": True, "database_image": "questdb/questdb:10.2.0",
              "cases": [], "collision": [], "example": [], "policy": "finite-only, invalid count explicit"}
    for bits in (32,64):
        table = "MG_REDUCED_" + str(bits)
        sql('DROP TABLE IF EXISTS "'+table+'"')
        typ = "FLOAT" if bits == 32 else "DOUBLE"
        sql(f'CREATE TABLE "{table}" (PACKET_TIMESECONDS TIMESTAMP_NS, VALUE {typ}, VALUE__C {typ}) TIMESTAMP(PACKET_TIMESECONDS) PARTITION BY DAY BYPASS WAL')
        for day,xs in enumerate(fixtures):
            # Distinct converted data to exercise the real __C query path.
            converted = [2*x if math.isfinite(x) else x for x in xs]
            values = [f"('{stamp(day,i)}',{repr(ENC(a,bits))},{repr(ENC(b,bits))})"
                      for i,(a,b) in enumerate(zip(xs,converted))]
            sql(f'INSERT INTO "{table}" VALUES '+",".join(values))
        for i,sp in enumerate((float("inf"),-float("inf"),float("nan"))):
            v = sentinel_set(bits)[i]
            assert math.isfinite(v) and stored(v,bits) == stored(sp,bits)
            result["collision"].append({"bits":bits,"finite":repr(v),"special":str(sp),"encoded_equal":True,
                                        "decoded_finite":str(DEC(v))})
        for colidx,col in enumerate(("VALUE","VALUE__C")):
            for interval in ("1m","1h","1d"):
                old = query(table, py[colidx], interval)
                new = query(table, finite_query(col,bits), interval)
                assert len(old)==len(new)==len(fixtures), (bits,col,interval,len(old),len(new))
                nold=nnew=0
                for j,(a,b,xs) in enumerate(zip(old,new,fixtures)):
                    assert a[0]==b[0], (a,b)
                    xs = xs if colidx==0 else [2*x if math.isfinite(x) else x for x in xs]
                    expected=oracle(xs,bits)
                    original = [DEC(x) if isinstance(x,float) else x for x in a[1:]]
                    nold += not all(matches(x,y) for x,y in zip(original,expected[:4]))
                    nnew += not all(matches(x,y) for x,y in zip(b[1:],expected))
                    if j==1:
                        result["example"].append({"bits":bits,"col":col,"interval":interval,"stored_original":a[1:],"candidate":b[1:],"oracle":expected})
                result["cases"].append({"bits":bits,"col":col,"interval":interval,"buckets":len(fixtures),"original_mismatches":nold,"candidate_mismatches":nnew})
                print(result["cases"][-1], flush=True)
    Path("qualification.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result, indent=2))
    assert all(x["original_mismatches"] > 0 for x in result["cases"]), "original discrepancy not reproduced on every route"
    assert all(x["candidate_mismatches"] == 0 for x in result["cases"]), "candidate finite-only query failed"

if __name__ == "__main__":
    main()
