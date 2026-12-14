"""Reproduce the 0.4.9 device comparison and select measured vertex draw groups."""
from pathlib import Path
import collections,hashlib,json,re,statistics
from prepare_shader_uniforms import VERTEX_HOT
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 evidence=ROOT/'out/reports/native-boot-0.4.9/switch-lite-015'
 originals=json.loads((evidence/'originals.json').read_text(encoding='utf-8'))
 for row in originals['files']:assert sha(evidence/row['archived'])==row['sha256']
 pattern=re.compile(r'\[native_perf\] (\d+) frames through guest (\d+); wall ([\d.]+) ms/f; cpu capture ([\d.]+) wait ([\d.]+) draw ([\d.]+) resolve ([\d.]+) upload ([\d.]+) submit ([\d.]+) fence ([\d.]+); gpu ([\d.]+) ms/submit; (\d+) measured submits/(\d+) guest frames')
 keys=('frames','through','wall','capture','wait','draw','resolve','upload','submit','fence','gpu','submits','guests');runs={}
 for name,flag,logname in [('deneme1',True,'eot_native_boot_015.log'),('deneme2',False,'eot_native_boot_016.log')]:
  text=(evidence/name/logname).read_text(encoding='utf-8');profile=(evidence/name/'rex_profile.log').read_text(encoding='utf-8')
  assert 'EOT native boot 0.4.9:' in text and f'[nx_shader_ubo] enabled={str(flag).lower()}' in text
  config=re.search(r'\[nx_config\] ([^\n]+)',text)[1]
  assert 'resolution=720p render_scale=1 msaa=0 zcull=true' in config and f'audio_mute=false shader_ubo={str(flag).lower()}' in config
  clocks=sorted(set(re.findall(r'clocks: CPU ([\d.]+) MHz, GPU ([\d.]+) MHz, memory ([\d.]+) MHz',profile)))
  assert clocks==[('1020.0','307.2','1331.2')]
  rows=[dict(zip(keys,map(float,m.groups()))) for m in pattern.finditer(text)]
  selected=[w for w in rows if w['gpu']>60 and w['through']>=600 and w['upload']<1]
  medians={k:round(statistics.median(w[k] for w in selected),2) for k in ('wall','gpu','capture','wait','draw','resolve','submit','fence')}
  previous=json.loads((evidence/'comparison.json').read_text(encoding='utf-8'))[name]
  assert len(selected)==previous['steady_count'] and medians==previous['steady_medians']
  runs[name]={'shader_ubo':flag,'config':config,'clocks_MHz':clocks[0],'window_count':len(rows),'steady_count':len(selected),'steady_medians_ms':medians,
               'reciprocal_median_wall_fps_estimate':round(1000/medians['wall'],2),'windows':rows}
 captures=ROOT/'out/reports/native-boot-0.4.8/switch-lite-014/gpu-records.json'
 records=json.loads(captures.read_text(encoding='utf-8'));heavy=[r for r in records if r['ms']>60 and not r['saturated']];assert len(heavy)==23
 sums=collections.defaultdict(float);counts=collections.Counter();frames=collections.defaultdict(set)
 for rec in heavy:
  for entry in rec['entries']:
   m=re.search(r'^draw .* vs=([0-9a-f]+)',entry['tag'])
   if m:
    h=m[1].zfill(16);sums[h]+=entry['us'];counts[h]+=entry['count'];frames[h].add(rec['frame'])
 ranking=[{'hash':h,'average_draw_group_ms_per_heavy_record':round(t/1000/len(heavy),3),'draws':counts[h],'records_seen':len(frames[h])} for h,t in sorted(sums.items(),key=lambda x:x[1],reverse=True)]
 assert {r['hash'] for r in ranking[:10]}==set(VERTEX_HOT)
 report={'tested_version':'0.4.9','next_version':'0.4.10','originals':originals,'steady_filter':'GPU > 60 ms, guest frame >= 600, upload < 1 ms','runs':runs,
 'comparison_limit':'Different durations/scenes; observational medians, no controlled speedup percentage. Reciprocal wall is an estimate, not average FPS.',
 'vertex_selection':{'source':str(captures.relative_to(ROOT)),'sha256':sha(captures),'heavy_records':len(heavy),'ranking':ranking,
 'scope':'Whole draw group GPU cost includes both vertex and pixel work. Rankings identify candidates; do not attribute all time to vertex constants or add overlapping pixel rankings.'},
 'hardware_speedup_0_4_10':'unverified'}
 (ROOT/'out/reports/native-ubo-device-comparison.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print('PASS: original logs/flags/clocks verified; comparison reproduced; selected ten highest-cost vertex draw groups')
if __name__=='__main__':main()
