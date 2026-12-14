"""Measure actual fragment-input / vertex-output overlap in recorded main-pass pairs."""
from pathlib import Path
import collections,json,re,struct,subprocess
from check_uniform_shader_cache import load_split
ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'out/reports/shader-interface-audit';DEST.mkdir(exist_ok=True)

def inspect(data):
 w=struct.unpack('<'+'I'*(len(data)//4),data);loc={};var={};stores=collections.Counter();stage=None;i=5
 while i<len(w):
  n=w[i]>>16;op=w[i]&65535;assert n and i+n<=len(w);a=w[i+1:i+n]
  if op==15:stage=a[0]
  if op==71 and a[1]==30:loc[a[0]]=a[2]
  if op==59:var[a[1]]=a[2]
  if op==62:stores[a[0]]+=1
  i+=n
 return {'stage':stage,'inputs':sorted(loc[v] for v,s in var.items() if s==1 and v in loc),
 'outputs':sorted(loc[v] for v,s in var.items() if s==3 and v in loc),
 'output_stores':{loc[v]:stores[v] for v,s in var.items() if s==3 and v in loc}}

def main():
 entries,blob,_=load_split(ROOT/'out/native');pairs=collections.Counter();elements=collections.Counter()
 log=(ROOT/'out/reports/native-boot-0.4.16/switch-lite-028/eot_native_boot_028.log').read_text(encoding='utf-8')
 for m in re.finditer(r'\[nx_main_shader\] vs=([0-9a-f]+) ps=([0-9a-f]+).*?draws=(\d+) elements=(\d+)',log):
  key=(int(m[1],16),int(m[2],16));pairs[key]+=int(m[3]);elements[key]+=int(m[4])
 decoded={}
 def get(h,off):
  if (h,off) not in decoded:
   e=entries[h];off=off if e[off+1] else 3
   packed=DEST/f'{h:016x}-{off}.smolv';spv=packed.with_suffix('.spv');packed.write_bytes(blob[e[off]:e[off]+e[off+1]])
   subprocess.run([str(ROOT/'out/ubo-tools/eot_shader_blob_check.exe'),'--decode',str(packed),str(spv)],check=True,capture_output=True)
   decoded[h,off]=inspect(spv.read_bytes())
  return decoded[h,off]
 result=[]
 for (v,p),count in pairs.most_common():
  off=17 if not p else 13 if entries[p][10]&~entries[v][10] else 3
  vs=get(v,off);ps=get(p,3) if p else {'inputs':[]}
  dead=sorted(set(vs['outputs'])-set(ps['inputs']))
  result.append({'vs':f'{v:016x}','ps':f'{p:016x}','variant':off,'draws_in_reported_top8':count,
  'elements_in_reported_top8':elements[v,p],'vs_outputs':vs['outputs'],'ps_inputs':ps['inputs'],
  'unused_outputs':dead,'removable_stores':sum(vs['output_stores'][x] for x in dead)})
 report={'scope':'native028 reported top8 main-pass pairs only, not full coverage or GPU timing','pairs':result,
 'draws':sum(pairs.values()),'draws_with_unused_outputs':sum(r['draws_in_reported_top8'] for r in result if r['unused_outputs'])}
 (DEST/'analysis.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(report,indent=2))
if __name__=='__main__':main()
