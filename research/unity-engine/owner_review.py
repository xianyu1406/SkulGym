"""Correct the offline parser name collision for sealed task-owner trials.

The experiment driver also exports a no-argument CLI parser. During independent
review use the stage reader originally imported by owner_probe instead. No
controller settings, acquisition code or criteria are changed.
"""
import sys
import owner_probe as run
import resume_probe as stage
import engine_run
from pathlib import Path

def review(tag):
    assert run.parse is engine_run.parse
    e,f,v,build=run.verify_study(tag)
    run.parse=stage.parse
    try:run.report(tag)
    finally:run.parse=engine_run.parse
    evidence=e/'核验'/(tag+'_owner.json')
    note=dict(observation=run.sha(evidence),launch=run.sha(f),implementation=run.sha(Path(__file__)),
        initial=run.sha(Path(run.__file__)),reader=run.sha(Path(stage.__file__)),name='resume_probe.parse',
        reason='Correct the no-argument CLI collision in postprocessing. All same acquisition records and original conditions.')
    file=e/'核验'/(tag+'_correction.json')
    if file.exists():run.must(run.read(file)==note,'analysis identity')
    else:run.save(file,note)
if __name__=='__main__':review(sys.argv[1])
