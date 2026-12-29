"""Python 3.9+, offline: check package integrity, all test statuses, patch identities and token arithmetic. No inference calls."""
import csv,hashlib,json,sys
from pathlib import Path
home=Path(__file__).resolve().parent
def load(name):return json.loads((home/name).read_bytes())
def rows(name):
 with (home/name).open(encoding='utf-8-sig')as f:return list(csv.DictReader(f))
def need(condition,msg):
 if not condition:raise SystemExit('FAIL: '+msg)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
checks=home/'SHA256SUMS.txt'
for line in checks.read_text().splitlines():
 expected,filename=line.split('  ',1);path=home/filename
 need(path.resolve().is_relative_to(home)and path.is_file() and digest(path)==expected,filename)
v=load('verification.json');grade=load('evidence/score.json');us=load('evidence/usage.json')
need(v['seals']['locked_at']<v['seals']['graded_at'] and grade['locked']==v['seals']['before_scoring'],'seal')
steps=rows('per-response.csv');t=rows('tests.csv')
need(len(set(x['response_sha256']for x in steps))==len(steps)==25,'unique response hashes')
need(len(set((x['suite'],x['test'])for x in t))==len(t)==298,'test identities')
for row in rows('comparison.csv'):
 k=row['route'];m=v['runs'][k]['metrics'];q=[p for p in steps if p['route']==k]
 need(len(q)==m['response_count'] and m['effort']=='medium' and m['model']=='gpt-6-luna',k+': incomplete records')
 for f in ['input','output','cache_read','fresh_input','raw_tokens','reasoning_subset']:
  need(sum(int(p[f])for p in q)==int(row[f])==m[f]==us[k]['usage'][f],k+': '+f)
 need(all(int(r['input'])==int(r['fresh_input'])+int(r['cache_read'])and int(r['raw_tokens'])==int(r['input'])+int(r['output'])for r in q),k+': partition')
 need(m['fresh_input']+m['output']==m['excluding_cache_reads'],k+': cache')
 label=us[k]['label'];p=grade['results'][label]
 need(digest(home/'evidence'/(k+'.patch'))==p['tested_patch']==us[k]['patch_sha']==v['runs'][k]['patch_sha256'],k+': patch')
 need(p['resolved']and p['evaluation']['exit']==0 and p['original']['exit']==0,k+': test outcome')
 need(sum(x['role']=='FAIL_TO_PASS' and x['pristine']=='ERROR' and x[k]=='ok'for x in t)==7,k+': repairs')
 need(sum(x['role']=='PASS_TO_PASS' and x['pristine']==x[k]=='ok'for x in t)==134,k+': preservation')
 need(sum(x['suite']=='original'and x['pristine']==x[k]for x in t)==149,k+': original')
 need(sum(x['suite']=='evaluation' and x[k]=='ok'for x in t)==147,k+': evaluated')
 print(k,'repaired 7/7, preserved 134/134, external =',m['raw_tokens'],'local =',m['local'])
need(all(x['os1']==x['native']for x in t),'status parity')
for k in ['raw_tokens','excluding_cache_reads','elapsed_ms']:
 base=v['runs']['native']['metrics'][k];candidate=v['runs']['os1']['metrics'][k]
 change=100*(base-candidate)/base
 need(abs(change-v['delta'][k]['decrease_pct'])<1e-8 and (change>0 if k!='elapsed_ms' else change<0),k)
 print(k,'change %+.4f%%'%(-change))
print('PASS: local evidence consistency, not a hosted replay or subscription charge measurement.')
reader=load('evidence/verified-readers.json')
need(sum(r['meter']['totalTokens']for r in reader['checks'])==v['runs']['os1']['metrics']['local']==1213,'local meter')
need(v['trace']['native']['thread_tiers']==['default']and v['trace']['os1']['thread_tiers']==['priority'] and v['effective_speed_matched']is None,'thread speed scope')
need(v['trace']['native']['base_instructions_bytes']==859674 and v['trace']['os1']['base_instructions_bytes']==17761,'recorded text sizes')
need(v['subscription_quota_decrease_pct'] is None,'debit unavailable')
print('PASS matched model/effort, supplemental local meter, conclusions bounded')
