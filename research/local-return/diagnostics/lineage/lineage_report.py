"""Human-readable review of assignment and lineage scope, from opaque equivalence classes."""
from pathlib import Path
import json,sys,hashlib
from lineage_check import compare,resolve,verify,require
load=lambda f:json.loads(f.read_bytes())
def report(d):
    checks=verify(d)
    raw=load(d/'lineage.json');ref=load(d/'source_hashes.json')
    require(ref['aliases']==hashlib.sha256((d/'lineage.json').read_bytes()).hexdigest(),'graph identity')
    require(ref['software']==hashlib.sha256((d/'lineage_check.py').read_bytes()).hexdigest(),'software identity')
    table,paths=resolve(raw['nodes']);sets=raw['partitions'];known=sets['development_pool']['declared']
    cur=sets['current'];existing=sets['old_comparator']['old_eval']
    compare0=lambda a,b:compare(a,b,table,paths)
    allsets=compare0(known,cur['test']);old=compare0(cur['train'],existing)
    require(allsets['profile']['right_affected']==raw['historic_common_blank'],'shared template')
    cases=checks['partitions']['current']['samples']
    counts=checks['partitions']['development_pool']['samples']['declared']
    a=compare0(sets['forecast']['train'],sets['forecast']['test'])
    ancestors=sorted({k for n in cur['train']for k in paths[n]})
    condition=compare0(ancestors,cur['test'])
    lines=['# 同一个种子、钱包和存档各自意味着什么',
       '这份审计把训练用的真实轨迹、仅用于验证的起点、登记后留出的最终条件分开。检查身份、继承关系和证据能支持的范围，不读取哪一局获胜，也不按结果重新选择条件。',
       '## 结论',
       f"本轮 41 条拟合轨迹有 {cases['train']['seed']} 个种子、{cases['train']['profile']} 种起始钱包，全部来自同一个能追溯的继承根。追溯到根共涉及 {len(ancestors)} 个钱包节点。24 个新验证起点和 100 个预先登记的最终起点都从独立受控状态启动，未继承训练钱包或另一组的存档。三个集合之间没有相同种子或相同的直接起始钱包模板。",
       f"旧预测器的训练、验证、测试三组种子不同，却共享钱包继承根。旧测试 {len(sets['forecast']['test'])} 条中有 {a['right_inherits_left']} 条继承过旧训练局结束时的钱包。旧训练也有 {a['left_inherits_right']} 条继承过其他旧测试局的钱包。历史分组是按种子划分的，不能把旧留出成绩称为从完全独立的历史进度迁移。这项证据没有证明模型把测试标签用作输入。",
       f"核对五类网络的历史登记并去重，覆盖 {counts['n']} 条开发轨迹与 {counts['seed']} 个不同的游戏种子，包含各自的历史训练、选模或留出资料。它们与新验证、新测试都没有登记种子交叉。即时风险模型的 {counts['root_unknown']} 条早期记录能验证种子、原始轨迹摘要与隔离启动，缺少同格式的前序钱包链，存档根状态保持未知。",
       '## 本轮切分',
       '| 用途 | 条件或轨迹 | 游戏种子 | 起始钱包模板 | 可证实的独立根 |\\n|---|---:|---:|---:|---:|\\n'.replace('\\n','\n')+
       '\n'.join(f"| {name} | {x['n']} | {x['seed']} | {x['profile']} | {x['root']} |"for k,name in [('train','训练'),('valid','验证'),('test','最终登记')]for x in [cases[k]]),
       f"原始 100 局对照中有 {old['profile']['right_affected']} 个开局的起始钱包与 {old['profile']['left_affected']} 条拟合记录相同。这是相同资源模板。新测试的高余额组已排除训练用的直接模板。低余额组仍有 {raw['historic_common_blank']} 条使用了历史资料中见过的空模板。这也是对训练祖先审计时需考虑的条件，计有 {condition['profile']['right_affected']} 条最终条件命中过祖先模板。不能称为所有资源组合均未见。",
       '最终登记的 100 个起点只有 51 种钱包资源配置，50 个空钱包的种子、天赋或难度不同。用同一条件交叉比较 11 个处理时，统计单位只有一个配对起点。最终登记数量不等于完成的局数。正式结果还要按交互记录逐局检查实际载入状态。',
       '## 旧模型的边界']
    data=['| 网络 | 分组 | 两侧轨迹数 | 共享种子 | 共享模板 | 共享根 | 右侧曾继承左侧 |','|---|---|---:|---:|---:|---:|']
    for name,label in [('instant','即时风险'),('forecast','短期预测'),('defense','追加防御'),('timing','首次受击')]:
        for fold,title in [('valid','训练与验证'),('test','训练与旧测试')]:
            left=sets[name]['train'];right=sets[name][fold];v=compare0(left,right)
            fmt=lambda k:'未知'if v[k]['finding']=='unknown'else str(v[k]['shared'])
            data.append(f"| {label} | {title} | {len(left)} / {len(right)} | {fmt('seed')} | {fmt('profile')} | {fmt('root')} | {'未知'if v['root']['unknown']else v['right_inherits_left']} |")
    lines.append('\n'.join(data))
    sub=checks['partitions']['transit']['samples']['all_registered']
    lines+= [f"平台移动预测另用地图族与规范几何连通分组，原登记的 {sub['n']} 条轨迹、{sub['seed']} 个种子和 {sub['root']} 个起始根不能直接填入按局切分的表。测试未见平台结构与测试全新存档应分别设计。各网络共用部分轨迹，表中行数不能累加当成独立样本。",
       '## 复用与复核',
       '用 Python 3.11 以上运行 python -B lineage_check.py，然后执行 python -B lineage_report.py。只依赖标准库。脚本检查重复节点、断开的父子边、循环继承、同源不同种子、仅钱包相同和根信息缺失。不可读的存档历史必须标记为未知，不能默认为一个新根。',
       'lineage.json 使用等价类编号。seed 表示同一随机种子，profile 表示相同余额和排序后的永久解锁集合，input 和 output 分别表示含前序身份的前后钱包对象，parent 指向明确记录的来源。带父节点的输入必须与父节点输出相同。known_root 表示有证据确认本节点从独立进度启动。trace 只在有原始轨迹时设置，最终登记不读轨迹。新任务可替换这些字段的编码方式，须保持相同对象的编号一致。',
       '独立复算材料能重算等价关系、查找重合、检测错误的划分声明。它无法仅凭别名证明原始日志可信，亦无法排除未记录的隐变量。原始资料的载入、摘要和按键核验在项目本机完成。来源清单记录每个输入文件的摘要。个人档案、原始游戏文件和最终测试种子不在此包内。',
       '[来源文件和权重标识](source_hashes.json)　·　[去标识的继承关系](lineage.json)　·　[逐项核验](checks.json)']
    text='\n\n'.join(lines)+'\n'
    path=d/'来源隔离.md'
    if not path.exists():path.write_text(text,encoding='utf8',newline='\n')
    require(path.read_text(encoding='utf8')==text,'report changed')
    print('PASS',counts['n'],'registered historical episodes;',cases['test']['n'],'test units;',len(ancestors),'wallet chain nodes')
if __name__=='__main__':report(Path(__file__).resolve().parent)
