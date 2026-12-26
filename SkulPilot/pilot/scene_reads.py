"""Supervised, opt-in scene reads. No changes to the policy or save writer."""
from __future__ import annotations
import csv
from pathlib import Path
from .guard_runtime import configuration

# Only the guarded native launcher sets these values on its own child.
READERS = {'scene-check': 'dual', 'scene': 'guarded'}

def setup(env, runtime):
    env.pop('PILOT_SCENE_READ', None)
    mode = READERS.get(runtime)
    if mode is None:
        return
    if env.get('PILOT_NATIVE') not in ('copy', 'blank') or not Path(env.get('PILOT_LOG','')).is_absolute():
        raise RuntimeError('场景读取仅支持带资源保护的隔离原生存档')
    env['PILOT_SCENE_READ'] = mode

def rows(path):
    with path.open('r', encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream, delimiter='\t'))

def receipt(directory, mode):
    if mode not in READERS.values():
        raise ValueError('未登记的场景读取方式')
    try:
        summary, = rows(directory/'query-outcome-000.tsv')
        entries = rows(directory/'query-usage-000.tsv')
        keys = [r['kind'] for r in entries]
        raw = [tuple(int(t[k]) for k in ('attempts', 'checked', 'used')) for t in entries]
        calls = sum(t[0] for t in raw)
        compared = sum(t[1] for t in raw)
        used = sum(t[2] for t in raw)
        error = int(summary['faults'])
        ok = (
            summary['mode']==mode and len(keys)==len(set(keys)) and all(keys)
            and calls>0 and compared>0 and (mode!='dual' or used==0)
            and compared==int(summary['sampled']) and used==int(summary['used'])
            and all(a>0 and c>=1 and k>=0 and a==c+k for a,c,k in raw)
            and int(summary['nativeAfter'])==error==0 and int(summary['firstFault'])==-1
            and summary['source']==''
        )
        return dict(mode=mode, verified=ok, calls=calls, compared=compared, candidate=used,
                    faults=error, native_after=int(summary['nativeAfter']),
                    first_fault=int(summary['firstFault']), failure=summary['source'] or (''if ok else'incomplete'))
    except (OSError, ValueError, IndexError, KeyError, TypeError, csv.Error) as ex:
        # The game save/reopen is still validated independently. Never count
        # a missing counter as evidence that the alternate reader matched.
        return dict(mode=mode, verified=False, failure=type(ex).__name__)

def record(directory, episode):
    selected = configuration()
    mode = READERS.get(selected[0]) if selected else None
    if mode:
        episode['scene_reads'] = receipt(directory, mode)
