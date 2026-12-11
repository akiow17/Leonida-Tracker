"""Auditoria de basquete, flamingos e dobroes. Somente leitura de larp.exe.

Nao usa saves, nao altera o Tracker e nao escreve na memoria do jogo.
Objetivo: descobrir ONDE estao as tres tabelas, POR QUE o Tracker as rejeita
(duplicatas, ausencias, layout diferente) e guardar amostras suficientes para
reconstruir o layout sem pedir nova coleta.
"""
import json, struct, threading, time, zipfile, sys, collections, traceback
from pathlib import Path
from auto_gps import WindowsAPI, CHUNK

ROOT = Path(__file__).resolve().parent
CFG = json.loads((ROOT / 'alvos.json').read_text())
ORDER = {g: [int(k, 16) for k in keys] for g, keys in CFG['ids'].items()}
IDS = {g: set(v) for g, v in ORDER.items()}
GROUP = {k: g for g, keys in IDS.items() for k in keys}
TARGETS = ('basketball', 'cocaine-flamingos', 'doubloons')
NARROW = (0x100000000, 0x180000000)
TAG = 0x49121ec5
SAMPLES_PER_REASON = 40
MAX_REF_CONTEXTS = 150
MAX_RUN_PROBE = 600


def q(v):
    return struct.pack('<Q', v)


def ptr(v):
    return 0x10000 <= v < 0x800000000000 and v % 8 == 0


def scan(mem, patterns, stop, scope, label):
    hits = {k: set() for k in patterns}
    total = miss = 0
    last = start = time.monotonic()
    for base, size in mem.regions(scope):
        end = base + size
        if scope:
            base = max(base, scope[0])
            end = min(end, scope[1])
        tail = b''
        for a in range(base, end, CHUNK):
            if stop.is_set() or not mem.alive():
                raise RuntimeError('Jogo fechado ou pesquisa interrompida.')
            n = min(CHUNK, end - a)
            b = mem.read(a, n)
            if not b:
                miss += n
                tail = b''
                continue
            total += len(b)
            raw = tail + b
            origin = a - len(tail)
            for name, p in patterns.items():
                i = raw.find(p)
                while i >= 0:
                    h = origin + i
                    if h % 8 == 0:
                        hits[name].add(h)
                    if len(hits[name]) > 250000:
                        raise ValueError('Excesso de candidatos: ' + name)
                    i = raw.find(p, i + 1)
            tail = raw[-7:]
            now = time.monotonic()
            if now - last >= 4:
                print(f'[{label}] {total/1048576:.0f} MiB; {sum(map(len, hits.values()))} candidatos.', flush=True)
                last = now
            if stop.wait(.001):
                raise RuntimeError('Interrompido.')
    return hits, dict(bytes_read=total, bytes_unavailable=miss, seconds=round(time.monotonic() - start, 2),
                      counts={k: len(v) for k, v in hits.items()})


def inspect(mem, a, n):
    """Return (row, reason, extra). A row exists only for IDs of the three tables (+reading)."""
    raw = mem.read(a, n)
    if raw is None or len(raw) != n:
        return None, 'registro ilegivel', {}
    v = struct.unpack_from('<Q', raw)[0]
    p = struct.unpack_from('<Q', raw, 48 if n == 80 else 8)[0]
    extra = dict(address=a, raw=raw.hex())
    if not (0x700000000000 <= v < 0x800000000000 and v % 8 == 0):
        return None, 'tipo (vtable) invalido', extra
    if not ptr(p):
        return None, 'ponteiro invalido', extra
    meta = mem.read(p, 16)
    if meta is None or len(meta) != 16:
        return None, 'metadado ilegivel', extra
    mv, k = struct.unpack('<2Q', meta)
    extra.update(meta_id=f'{k:x}', meta_vtable=mv, meta_ptr=p)
    if k not in GROUP:
        return None, 'id fora das categorias', extra
    row = dict(group=GROUP[k], id=f'{k:08x}', address=a, metadata=p, vtable=v, metadata_vtable=mv,
               raw=raw.hex(), meta_raw=meta.hex(), stride=n)
    if n == 80:
        row.update(vtable2=struct.unpack_from('<Q', raw, 16)[0], tag=struct.unpack_from('<Q', raw, 24)[0],
                   aux=struct.unpack_from('<I', raw, 8)[0], state=struct.unpack_from('<I', raw, 36)[0])
    else:
        row.update(state=raw[32], timestamp=struct.unpack_from('<Q', raw, 24)[0])
    return row, 'id conhecido', extra


def type_key(r):
    return (r['stride'], r['vtable'], r['metadata_vtable'], r.get('vtable2'))


def extend_runs(mem, records):
    """Group records by type and address; probe neighbours so partial hits expose the whole run."""
    by = collections.defaultdict(dict)
    for r in records.values():
        by[type_key(r)][r['address']] = r
    runs = []
    for key, rows in by.items():
        stride = key[0]
        addrs = sorted(rows)
        groups = []
        for a in addrs:
            if groups and a - groups[-1][-1] == stride:
                groups[-1].append(a)
            else:
                groups.append([a])
        for g in groups:
            lo, hi = g[0], g[-1]
            for step in range(1, MAX_RUN_PROBE):
                r, _, _ = inspect(mem, lo - stride, stride)
                if r and type_key(r) == key and (lo - stride) not in rows:
                    rows[lo - stride] = r
                    lo -= stride
                else:
                    break
            for step in range(1, MAX_RUN_PROBE):
                r, _, _ = inspect(mem, hi + stride, stride)
                if r and type_key(r) == key and (hi + stride) not in rows:
                    rows[hi + stride] = r
                    hi += stride
                else:
                    break
            seq = [rows[a] for a in range(lo, hi + stride, stride) if a in rows]
            runs.append(dict(stride=stride, vtable=key[1], metadata_vtable=key[2], vtable2=key[3],
                             start=lo, end=hi + stride, length=len(seq),
                             groups=dict(collections.Counter(x['group'] for x in seq)),
                             ids=[x['id'] for x in seq][:400]))
    return runs, by


def summarize(rows):
    result = {}
    for g in IDS:
        for n in (48, 80):
            rr = [r for r in rows if r['group'] == g and r['stride'] == n]
            by = collections.Counter(r['id'] for r in rr)
            if not rr and g == 'reading':
                continue
            types = collections.Counter(type_key(r) for r in rr)
            result[f'{g}/{n}'] = dict(
                expected=len(IDS[g]), unique_ids=len(by), records=len(rr),
                missing=sorted(f'{k:08x}' for k in IDS[g] if f'{k:08x}' not in by),
                duplicates={k: v for k, v in by.items() if v > 1},
                address_min=hex(min(r['address'] for r in rr)) if rr else None,
                address_max=hex(max(r['address'] for r in rr)) if rr else None,
                types=[dict(vtable=t[1], metadata_vtable=t[2], vtable2=t[3], count=c) for t, c in types.items()])
    return result


def emulate_tracker(report, rows, runs):
    """Apply, to the evidence, the rules the Tracker uses to accept a table."""
    out = {}
    for g in TARGETS:
        entry = {}
        for n in (48, 80):
            rr = [r for r in rows if r['group'] == g and r['stride'] == n]
            if not rr:
                continue
            buckets = collections.defaultdict(lambda: collections.defaultdict(set))
            for r in rr:
                buckets[type_key(r)][r['id']].add(r['address'])
            complete = [k for k, ids in buckets.items() if set(int(i, 16) for i in ids) == IDS[g]]
            unique = [k for k in complete if all(len(a) == 1 for a in buckets[k].values())]
            ordered = False
            if n == 48 and g == 'basketball':
                want = [f'{k:08x}' for k in ORDER[g]]
                ordered = any(x['stride'] == 48 and x['ids'][:len(want)] == want and x['length'] >= len(want) for x in runs)
            entry[str(n)] = dict(
                type_groups=len(buckets), complete_type_groups=len(complete), complete_with_one_address_per_id=len(unique),
                ordered_contiguous_run=ordered if (n == 48 and g == 'basketball') else None,
                tracker_would_accept=(len(unique) == 1) if n == 80 or g != 'basketball' else (len(unique) == 1 and ordered))
        out[g] = entry
    report['tracker_emulation'] = out


def audit(mem, stop, report, scope, label='1/2'):
    anchors = {g: sorted(IDS[g])[:3] for g in IDS}
    pats = {'tag80': struct.pack('<I', TAG)}
    pats.update({f'{g}:{k:08x}': q(k) for g, keys in anchors.items() for k in keys})
    print('Etapa 1/2: marcador de 80 bytes e metadados dos IDs de referencia.', flush=True)
    h, stats = scan(mem, pats, stop, scope, label)
    report['phase1'] = stats
    records = {}
    reasons = collections.Counter()
    samples = collections.defaultdict(list)
    rejected_ids = collections.Counter()
    rejected_types = collections.Counter()
    for a in sorted(h['tag80']):
        r, reason, extra = inspect(mem, a - 24, 80)
        reasons[reason] += 1
        if r:
            records[(r['address'], 80)] = r
        else:
            if 'meta_id' in extra:
                rejected_ids[extra['meta_id']] += 1
            if len(samples[reason]) < SAMPLES_PER_REASON:
                samples[reason].append(extra)
            b = bytes.fromhex(extra['raw']) if 'raw' in extra else None
            if b:
                rejected_types[(hex(struct.unpack_from('<Q', b)[0]), hex(struct.unpack_from('<Q', b, 24)[0]))] += 1
    hist = collections.Counter(hex((a >> 24) << 24) for a in h['tag80'])
    report['tag_hit_histogram_16MiB'] = dict(sorted(hist.items()))
    report['tag_rejection_counts'] = dict(reasons)
    report['tag_other_types'] = [dict(vtable=k[0], tag=k[1], count=v) for k, v in rejected_types.most_common(50)]
    report['tag_rejected_samples'] = {k: v for k, v in samples.items()}
    report['tag_rejected_meta_ids'] = [dict(id=k, count=v) for k, v in rejected_ids.most_common(40)]

    votes = collections.defaultdict(set)
    meta_candidates = []
    meta_refs = {}
    per_group = collections.Counter()
    for g, keys in anchors.items():
        for k in keys:
            for a in sorted(h[f'{g}:{k:08x}']):
                raw = mem.read(a - 8, 16)
                if not raw or len(raw) != 16:
                    continue
                mv, mid = struct.unpack('<2Q', raw)
                if mid != k or not (0x700000000000 <= mv < 0x800000000000) or not ptr(mv):
                    continue
                meta_candidates.append(dict(group=g, id=f'{k:08x}', address=a - 8, vtable=mv))
                old = CFG['old_80_meta'] if g in ('cocaine-flamingos', 'doubloons') else CFG['old_reading_meta']
                votes[mv - old].add(k)
                if g in TARGETS and per_group[g] < 8:
                    meta_refs[a - 8] = (g, k)
                    per_group[g] += 1
    report['metadata_candidates'] = meta_candidates
    deltas = sorted(d for d, ks in votes.items() if len(ks) >= 2)
    report['relocation_hypotheses'] = [dict(delta=d, anchor_ids=[f'{k:08x}' for k in sorted(ks)]) for d, ks in votes.items()]
    report['records'] = list(records.values())

    pats2 = {}
    for d in deltas[:4]:
        for field in ('old_80_type', 'old_basket_type'):
            v = CFG[field] + d
            if 0x700000000000 <= v < 0x800000000000:
                pats2[f'type:{field}:{v:x}'] = q(v)
    for a in sorted(meta_refs)[:24]:
        pats2[f'ref:{a:x}'] = q(a)
    ref_contexts = []
    if pats2:
        print('Etapa 2/2: tipos realocados e referencias aos metadados (sem exigir ordem ou tabela completa).', flush=True)
        h2, stats2 = scan(mem, pats2, stop, scope, '2/2')
        report['phase2'] = stats2
        for name, hits in h2.items():
            for a in sorted(hits):
                if name.startswith('ref:'):
                    tries = ((a - 8, 48), (a - 48, 80))
                    if len(ref_contexts) < MAX_REF_CONTEXTS:
                        ctx = mem.read(a - 96, 192)
                        ref_contexts.append(dict(meta=name[4:], hit=a, context_offset=-96, context_hex=ctx.hex() if ctx else None))
                else:
                    tries = ((a, 80 if 'old_80_type' in name else 48),)
                for addr, stride in tries:
                    r, reason, _ = inspect(mem, addr, stride)
                    reasons['etapa2: ' + reason] += 1
                    if r:
                        records[(addr, stride)] = r
    else:
        report['phase2'] = {'skipped': 'nenhum metadado ou tipo candidato'}
    report['ref_contexts'] = ref_contexts

    runs, _ = extend_runs(mem, records)
    for r in records.values():
        newer, _, _ = inspect(mem, r['address'], r['stride'])
        r['identity_stable'] = bool(newer and all(newer[k] == r[k] for k in ('id', 'metadata', 'vtable', 'metadata_vtable')))
        if newer:
            r['second_state'] = newer['state']
            r['second_raw'] = newer['raw']
    rows = list(records.values())
    report['rejection_counts'] = dict(reasons)
    report['known_record_histogram_16MiB'] = dict(sorted(collections.Counter(
        f"{r['group']}@{hex((r['address'] >> 24) << 24)}" for r in rows).items()))
    report['records'] = rows
    report['runs'] = runs
    report['summary'] = summarize(rows)
    emulate_tracker(report, rows, runs)


def complete(report):
    emu = report.get('tracker_emulation', {})
    ok = {}
    for g in TARGETS:
        e = emu.get(g, {})
        ok[g] = any(v.get('tracker_would_accept') for v in e.values())
    return ok


def coverage_ok(report):
    """True when every table has all of its IDs somewhere (regardless of duplicates/order)."""
    summ = report.get('summary', {})
    return {g: any(summ.get(f'{g}/{n}', {}).get('unique_ids', 0) == len(IDS[g]) for n in (48, 80)) for g in TARGETS}


def run_audit(mem, stop, report, mode):
    scopes = [None] if mode == 'T' else [NARROW] if mode == 'R' else [NARROW, None]
    for scope in scopes:
        report['scope'] = scope
        audit(mem, stop, report, scope, label='faixa' if scope else 'completa')
        ok, cov = complete(report), coverage_ok(report)
        report['passes'].append(dict(scope=scope, accepted_by_tracker_rules=ok, all_ids_present=cov, summary=report['summary']))
        print('Aceitas pelas regras do Tracker:', ok, '| todos os IDs presentes:', cov, flush=True)
        if scope is None or all(cov.values()):
            break
        print('Faltam IDs na faixa rapida; continuando com toda a memoria gravavel (pode levar varios minutos).', flush=True)


def plain(report):
    lines = []
    for g in TARGETS:
        parts = []
        for n in (48, 80):
            s = report.get('summary', {}).get(f'{g}/{n}')
            if not s or not s['records']:
                continue
            e = report.get('tracker_emulation', {}).get(g, {}).get(str(n), {})
            parts.append(f"{n} bytes: {s['unique_ids']}/{s['expected']} IDs, {s['records']} registros, "
                         f"{len(s['duplicates'])} duplicados, enderecos {s['address_min']}..{s['address_max']}, "
                         f"copias completas e unicas: {e.get('complete_with_one_address_per_id', 0)}")
        lines.append(f'{g}: ' + (' | '.join(parts) if parts else 'NENHUM registro encontrado'))
    return lines


def main():
    print('LEONIDA - AUDITORIA DAS 3 TABELAS (v2)\nSomente leitura de larp.exe. Nao coleta, nao usa saves e nao altera o Tracker.')
    api = WindowsAPI()
    pids = api.pids()
    if len(pids) != 1:
        raise RuntimeError('Deixe exatamente um larp.exe aberto, com personagem carregado.')
    mode = input('Enter = automatico (faixa rapida; se faltar algo, toda a memoria gravavel - recomendado). '
                 'R = somente faixa rapida. T = somente toda a memoria: ').strip().upper()
    mem = api.open(pids[0])
    stop = threading.Event()
    report = dict(version='auditoria-3-tabelas-2', pid=mem.pid, complete=False, passes=[], mode=mode or 'auto')
    path = ROOT / ('Diagnostico_3_tabelas_' + time.strftime('%Y%m%d_%H%M%S') + '.zip')
    try:
        run_audit(mem, stop, report, mode)
        report['complete'] = True
    except (Exception, KeyboardInterrupt) as e:
        report['error'] = repr(e)
        report['traceback'] = traceback.format_exc()
        print('Interrompido:', e)
    finally:
        mem.close()
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('relatorio.json', json.dumps(report, indent=1, ensure_ascii=False))
        print()
        for line in plain(report):
            print(line)
        print('ENVIE ESTE ZIP:', path, flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print('Erro:', e)
        sys.exit(1)
