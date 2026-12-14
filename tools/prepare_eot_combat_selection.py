"""Curate EOT combat clips and assign their game character, preserving shared states."""
from __future__ import annotations
import collections, csv, json, pathlib, re
ROOT=pathlib.Path(__file__).resolve().parents[1]
SOURCE=ROOT/'out/character-export/decoded'
OUTPUT=ROOT/'out/SpiderMan_Combat_FBX'

def combat_reason(clip):
    name=clip['name'];base=name.split('#')[0];lower=base.lower()
    if clip['status']!='decoded_skeletal':return None
    if not base.startswith(('SM_','SMA_','SM99_','KravenHeavy_')):return None
    if re.search(r'#[^#]*(?:ennemy|enemy)|#TemplateHuman',name,re.I):return None
    if any(x in lower for x in ('pulldoor','doortakedown')):return None
    if 'hurt' in lower or 'stun' in lower or 'battle_death' in lower:return 'Damage_Stun_Death'
    if any(x in lower for x in ('grab','pickupobj','throwsm','antivenom','monsterock_','ceo_webpp')):return 'Grab_Throw_Boss'
    if 'webshot' in lower or 'webzipkick' in lower:return 'Web_Attack'
    if 'combat' in lower:return 'Combat_Combo'
    if any(x in lower for x in ('evade','_evd_','_def_')):return 'Defense_Evade'
    return None

def owners(clip):
    name=clip['name'];base=name.split('#')[0];pack=clip['package']
    if pack=='Base2099.pkz':return ['SpiderMan2099']
    if pack=='BaseAmazing.pkz':return ['SpiderMan']
    if pack in ('BaseHero.pkz','BaseGameplay.pkz'):return ['SpiderMan','SpiderMan2099']
    # Specific attack set names in enemy packages still refer to the hero performer.
    if pack=='BaseEnemies.pkz':
        if base.startswith('SM99_'):return ['SpiderMan2099']
        if base.startswith(('SMA_','KravenHeavy_')):return ['SpiderMan']
        return ['SpiderMan','SpiderMan2099']
    if '#SpiderMan2099' in name:return ['SpiderMan2099']
    if '#SpiderManAmazing' in name:return ['SpiderMan']
    if base.startswith('SM99_'):return ['SpiderMan2099']
    if base.startswith('SMA_'):return ['SpiderMan']
    if clip['category']=='SpiderMan2099':return ['SpiderMan2099']
    if clip['category']=='SpiderMan':return ['SpiderMan']
    return ['SpiderMan','SpiderMan2099']

def take_name(clip):
    parts=clip['name'].split('#');base=parts[0]
    variant=parts[1] if len(parts)>1 and parts[1] not in ('Anim','') else ''
    title=('ADD_' if clip['additive'] else '')+base+('__'+variant if variant else '')
    title=re.sub(r'[^A-Za-z0-9_.-]','_',title)
    suffix='__'+clip['key']
    # Leave room for the armature-name prefix added by Blender's FBX importer.
    return title[:46-len(suffix)]+suffix

def main():
    source=json.loads((SOURCE/'manifest.json').read_text())
    chosen=[];rejected=[]
    for c in source['clips']:
        reason=combat_reason(c)
        if not reason:
            rejected.append({'key':c['key'],'name':c['name']});continue
        row=dict(c,combat_group=reason,characters=owners(c),take=take_name(c))
        assert (SOURCE/'clips'/row['file']).is_file()
        chosen.append(row)
    assert not any('TemplateHuman' in c['name'] or 'Ennemy' in c['name'] for c in chosen)
    assert any('WebGrabObjectThrow' in c['name'] for c in chosen)
    assert any('Hurt' in c['name'] and c['additive'] for c in chosen)
    assert any('Combat_Aerial' in c['name'] for c in chosen)
    assert any('SpiderGrab' in c['name'] for c in chosen)
    assert not any('CUT_' in c['name'] or 'PIP_' in c['name'] for c in chosen)
    for char in ('SpiderMan','SpiderMan2099'):
        selected=[c for c in chosen if char in c['characters']]
        assert len({c['take'] for c in selected})==len(selected)
        assert any(c['combat_group']=='Damage_Stun_Death' for c in selected)
        assert any(c['combat_group']=='Grab_Throw_Boss' for c in selected)
    OUTPUT.mkdir(parents=True,exist_ok=True)
    counts={char:len([c for c in chosen if char in c['characters']]) for char in ('SpiderMan','SpiderMan2099')}
    report={'characters':counts,'unique_clips':len(chosen),'shared_clips':sum(len(c['characters'])==2 for c in chosen),'groups':dict(collections.Counter(c['combat_group'] for c in chosen)),'selected':chosen,'excluded':rejected,'source_manifest':'out/character-export/decoded/manifest.json'}
    (OUTPUT/'selection.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    with (OUTPUT/'Combat_Animation_List.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=['character','take','group','original_name','duration_seconds','additive','source_package']);writer.writeheader()
        for c in chosen:
            for char in c['characters']:writer.writerow({'character':char,'take':c['take'],'group':c['combat_group'],'original_name':c['name'],'duration_seconds':c['duration'],'additive':c['additive'],'source_package':c['package']})
    print(json.dumps({k:v for k,v in report.items() if k not in ('selected','excluded')},indent=2))
if __name__=='__main__':main()
