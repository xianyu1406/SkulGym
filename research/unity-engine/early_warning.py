"""Extra early shutdown on a falling resource margin. Original floor checks stay in force."""
from collections import deque
class EarlyWarning:
    def __init__(self):
        self.recent=deque()
        self.high_load=None
    def sample(self,now,row,guard):
        history=self.recent
        if history and now<history[-1][0]:
            history.clear();self.high_load=None
        while history and now-history[0][0]>3.:history.popleft()
        values=(row['available'],row['free'],row['system_disk'])
        history.append((now,values))
        high=[max(r[1][i] for r in history)for i in range(3)]
        losses=[max(0,a-b)for a,b in zip(high,values)]
        reasons=[]
        if losses[0]>=1024 and values[0]<max(guard.commit,.09*row['limit'])+1024:reasons.append('commit_burst')
        if losses[1]>=1536 and values[1]<guard.ram+1536:reasons.append('ram_burst')
        if losses[2]>=512 and values[2]<guard.sys_disk+2048:reasons.append('storage_burst')
        if row['cpu']>=90.:
            if self.high_load is None:self.high_load=now
            if now-self.high_load>=12:reasons.append('sustained_high_system_cpu')
        else:self.high_load=None
        return reasons

def retrospective(label):
    from engine_run import envroot,Guard,sha,save,read,slug,must
    import json
    e=envroot('SKUL_EVIDENCE');summary=[];flagged={}
    for folder in sorted((e/'实验').iterdir()):
        file=folder/'resources.jsonl'
        if not (folder/'safety.json').exists() or not file.exists():continue
        h=read(folder/'safety.json')
        must(h['resources']==sha(file),'changed observation history')
        w=EarlyWarning();n=0;first=None;peak=0;floor=Guard()
        for line in file.open('rb'):
            v=json.loads(line);n+=1
            if first is None:first=v['at']
            reasons=w.sample(v['at'],v,floor)
            peak=max(peak,len(w.recent))
            if reasons and folder.name not in flagged:
                flagged[folder.name]=dict(age=v['at']-first,available=v['available'],physical=v['free'],system_disk=v['system_disk'],reason=reasons,
                    until_exit=h['elapsed']-(v['at']-first),before_end=h['faults'][:1])
        summary.append(dict(tag=folder.name,samples=n,window_samples=peak,hash=h['resources']))
    save(e/'核验'/(slug(label)+'.json'),dict(rows=summary,signals=flagged,code=sha(__import__('pathlib').Path(__file__))))
    print('PASS replay',len(summary),sum(v['samples']for v in summary),'alerts',len(flagged),list(flagged)[:8])
if __name__=='__main__':
    import sys
    retrospective(sys.argv[1])
