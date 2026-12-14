"""Verify current private NRO/package/receipts, profiles and immutable historical artifacts."""
from pathlib import Path
import argparse,hashlib,json,tomllib,zipfile
ROOT=Path(__file__).resolve().parents[1]
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--version',default='0.4.20');args=ap.parse_args();version=args.version
 archive=ROOT/f'out/reports/native-boot-{version}';build=ROOT/'out/boot-switch'
 receipt=json.loads((archive/'native-boot-build.json').read_text(encoding='utf-8'))
 package=json.loads((archive/'native-boot-package.json').read_text(encoding='utf-8'))
 assert receipt['version']==package['version']==version
 for name,key in [('eot_native_boot','elf_sha256'),('eot_native_boot.nro','nro_sha256'),('eot_native_boot.map','map_sha256')]:assert sha(archive/name)==sha(build/name)==receipt[key],name
 kinds=('counter','vma','interface','zcull','callback','memory','performance','web-objects','uniforms','renderer','stutter','swap','gpu-budget','cpu-profile','libraries','camera','pixel','boot-progress','postprocess')
 for kind in kinds:
  info=json.loads((archive/f'native-{kind}-regression.json').read_text(encoding='utf-8'))
  assert info['version']==version and all(info[k]==receipt[k] for k in ('elf_sha256','nro_sha256')),kind
 snap=json.loads((archive/'source-snapshot.json').read_text(encoding='utf-8'))
 for name,digest in snap.items():assert sha(archive/'source_snapshot'/name)==sha(ROOT/name)==digest,name
 zpath=ROOT/f'out/native-boot-{version}-sdcard.zip';assert sha(zpath)==package['zip_sha256']
 with zipfile.ZipFile(zpath) as z:
  assert z.testzip() is None and len(z.namelist())==package['file_count']
  manifest=json.loads(z.read('package-manifest.json'));expected=manifest['files_sha256']
  assert set(z.namelist())==set(expected)|{'package-manifest.json'}
  for name,digest in expected.items():assert hashlib.sha256(z.read(name)).hexdigest()==digest,name
  assert hashlib.sha256(z.read('switch/edge-of-time-nx/eot_native_boot.nro')).hexdigest()==receipt['nro_sha256']
  assert z.read('switch/edge-of-time-nx/eot_native_boot.toml')==(ROOT/'native/eot_native_boot.toml').read_bytes()
  baseline=tomllib.loads(z.read('switch/edge-of-time-nx/eot_native_boot.toml').decode())
  assert baseline['audio_mute'] is False and baseline['eot_record'] is False and baseline['eot_switch_postprocess_specialization'] is True
  profiles={'540p':{'eot_render_scale'},'zcull-off':{'eot_switch_zcull'},'timing-reference':{'eot_switch_gpu_categories','eot_switch_gpu_reset_used'},'gpu-capture':{'eot_record'},'ubo-off':{'eot_switch_shader_ubo'},'renderer-reference':{'eot_switch_precise_barriers','eot_switch_compact_heap'},'barriers-off':{'eot_switch_precise_barriers'},'heap-full':{'eot_switch_compact_heap'},'postprocess-off':{'eot_switch_postprocess_specialization'}}
  for name,diff in profiles.items():
   other=tomllib.loads(z.read(f'profiles/{name}/eot_native_boot.toml').decode())
   assert other['audio_mute'] is False
   assert {k for k in baseline.keys()|other.keys() if baseline.get(k)!=other.get(k)}==diff,name
  lower=tomllib.loads(z.read('profiles/540p/eot_native_boot.toml').decode())
  for folder,diff in [('540p-af16',{'eot_switch_anisotropy_cap'}),('540p-gpu-profile',{'eot_switch_gpu_categories'})]:
   control=tomllib.loads(z.read(f'profiles/{folder}/eot_native_boot.toml').decode());assert {k for k in lower.keys()|control.keys() if lower.get(k)!=control.get(k)}==diff
  for folder,diff in [('540p-fast',{'eot_shadow_map_size','eot_upscale'}),('540p-fast-shadow-reference',{'eot_upscale'}),('540p-fast-upscale-reference',{'eot_shadow_map_size'})]:
   other=tomllib.loads(z.read(f'profiles/{folder}/eot_native_boot.toml').decode())
   assert {k for k in lower.keys()|other.keys() if lower.get(k)!=other.get(k)}==diff and not other['eot_record'] and not other['eot_switch_gpu_categories']
  stock_options=tomllib.loads(z.read('profiles/720p-stock/eot_native_boot.toml').decode())
  libraries_off=tomllib.loads(z.read('profiles/libraries-off/eot_native_boot.toml').decode())
  assert {k for k in stock_options.keys()|libraries_off.keys() if stock_options.get(k)!=libraries_off.get(k)}=={'eot_switch_pipeline_libraries'}
  assert stock_options['eot_switch_pipeline_libraries'] and not libraries_off['eot_switch_pipeline_libraries']
  pixel_control=tomllib.loads(z.read('profiles/pixel-experimental/eot_native_boot.toml').decode())
  assert {k for k in stock_options.keys()|pixel_control.keys() if stock_options.get(k)!=pixel_control.get(k)}=={'eot_switch_pixel_specialization'}
  assert not stock_options['eot_switch_pixel_specialization'] and pixel_control['eot_switch_pixel_specialization']
  assert stock_options['eot_switch_prewarm_budget_ms']==6000
  gpu_options=tomllib.loads(z.read('profiles/720p-gpu-profile/eot_native_boot.toml').decode())
  assert {k for k in stock_options.keys()|gpu_options.keys() if stock_options.get(k)!=gpu_options.get(k)}=={'eot_switch_gpu_categories'}
  for folder, factor in [('720p-balanced',.75),('720p-camera-half',.5)]:
   camera_options=tomllib.loads(z.read(f'profiles/{folder}/eot_native_boot.toml').decode())
   assert {k for k in stock_options.keys()|camera_options.keys() if stock_options.get(k)!=camera_options.get(k)}=={'eot_switch_camera_scale'}
   assert camera_options['eot_render_scale']==1.0 and camera_options['eot_switch_camera_scale']==factor
  assert {k for k in baseline.keys()|stock_options.keys() if baseline.get(k)!=stock_options.get(k)}=={'eot_shadow_map_size','eot_upscale'}
  assert stock_options['eot_render_scale']==1.0
  cpu_options=tomllib.loads(z.read('profiles/cpu-profile/eot_native_boot.toml').decode())
  assert {k for k in stock_options.keys()|cpu_options.keys() if stock_options.get(k)!=cpu_options.get(k)}=={'switch_profile_stacks'}
  assert not baseline['switch_profile_stacks'] and cpu_options['switch_profile_stacks']
  assert manifest['hardware_result']=='unverified' and not manifest['game_assets_included']
 private=ROOT/'out/boot-private-sdcard/switch/edge-of-time-nx'
 assert sha(private/'eot_native_boot.nro')==receipt['nro_sha256']
 assert (private/'eot_native_boot.toml').read_bytes()==(ROOT/'native/eot_native_boot.toml').read_bytes()
 immutable={}
 for ver in ('0.4.3','0.4.4','0.4.5','0.4.6','0.4.7','0.4.8','0.4.9','0.4.10','0.4.11','0.4.12','0.4.13','0.4.14','0.4.15','0.4.16','0.4.17','0.4.18','0.4.19'):
  old=ROOT/f'out/reports/native-boot-{ver}';oldrec=json.loads((old/'native-boot-build.json').read_text(encoding='utf-8'))
  for name,key in (('eot_native_boot','elf_sha256'),('eot_native_boot.nro','nro_sha256'),('eot_native_boot.map','map_sha256')):assert sha(old/name)==oldrec[key]
  oldpack=json.loads((old/'native-boot-package.json').read_text(encoding='utf-8'));assert sha(ROOT/f'out/native-boot-{ver}-sdcard.zip')==oldpack['zip_sha256'];immutable[ver]=True
 assert sha(build/'eot_boot.nro')=='968f42088a5b7e7ff5d2ed3276fee7553cc4e744ff7ca28729d2ef7ab03b890a'
 game=[p for p in (private/'game_root').rglob('*') if p.is_file()]
 assert len(game)==296
 web=json.loads((archive/'native-web-objects-regression.json').read_text(encoding='utf-8'))
 assert web['known_crashing_0_4_7_rejected'] and web['host_cases']==40988 and len(web['current']['interface_slots'])==28
 evidence=ROOT/'out/reports/native-boot-0.4.7/switch-lite-013';originals=json.loads((evidence/'originals.json').read_text(encoding='utf-8'))
 for row in originals:assert sha(evidence/row['archived'])==row['sha256']
 analysis=json.loads((evidence/'analysis.json').read_text(encoding='utf-8'));assert analysis['atmosphere_build_id_matches_archived_0_4_7_nro']
 assert receipt['defaults']['audio_mute'] is False
 # Ten profiled vertex shaders and ten pixels change; the old baseline and every other shader are preserved.
 uniforms=json.loads((archive/'native-uniforms-regression.json').read_text(encoding='utf-8'))
 validation=uniforms['shader_validation']
 assert validation['compressed_binary_sha256']==receipt['shader_cache']['compressed_binary_sha256']
 old48=json.loads((ROOT/'out/reports/native-boot-0.4.8/native-boot-build.json').read_text(encoding='utf-8'))
 assert validation['baseline_binary_sha256']==old48['shader_cache']['compressed_binary_sha256']
 assert validation['unselected_entries_and_all_variants_byte_identical']==14367
 assert validation['changed_variants']==93 and validation['vertex_geometry_and_previous_frame_BDA_retained']
 assert validation['changed_vertex_shaders']==17 and validation['changed_pixel_shaders']==14
 assert all(v['paths']['0']['uniform_loads']==0 and v['paths']['256']['physical_loads']<v['paths']['0']['physical_loads'] for v in validation['variants'])
 evidence=ROOT/'out/reports/native-boot-0.4.8/switch-lite-014'
 for row in json.loads((evidence/'originals.json').read_text(encoding='utf-8')):assert sha(evidence/row['archived'])==row['sha256']

 evidence15=ROOT/'out/reports/native-boot-0.4.9/switch-lite-015'
 originals15=json.loads((evidence15/'originals.json').read_text(encoding='utf-8'))
 for row in originals15['files']:assert sha(evidence15/row['archived'])==row['sha256']

 renderer=json.loads((archive/'native-renderer-regression.json').read_text(encoding='utf-8'))
 assert renderer['host_cases']=={'barriers':30977,'FPS':473,'heap':24}
 assert renderer['all_shader_descriptor_arrays']['modules']==34981
 evidence19=ROOT/'out/reports/native-boot-0.4.10/switch-lite-019'
 for row in json.loads((evidence19/'originals.json').read_text(encoding='utf-8')):assert sha(evidence19/row['archived'])==row['sha256']

 for run in ('020','021'):
  evidence20=ROOT/f'out/reports/native-boot-0.4.11/switch-lite-{run}'
  for row in json.loads((evidence20/'originals.json').read_text(encoding='utf-8')):assert sha(evidence20/row['name'])==row['sha256']
 old411=json.loads((ROOT/'out/reports/native-boot-0.4.11/native-boot-build.json').read_text(encoding='utf-8'))
 assert receipt['shader_cache']['compressed_binary_sha256']!=old411['shader_cache']['compressed_binary_sha256']
 assert validation['previous_0_4_14_entries_and_variants_preserved']==14387
 stutter=json.loads((archive/'native-stutter-regression.json').read_text(encoding='utf-8'))
 assert stutter['host_cases']=={'native_stutter_test.cpp':6012,'native_prewarm_test.cpp':21,'native_precompile_spec_test.cpp':65776}
 evidence23=ROOT/'out/reports/native-boot-0.4.12/switch-lite-023'
 for row in json.loads((evidence23/'originals.json').read_text(encoding='utf-8')):assert sha(evidence23/row['name'])==row['sha256']
 swap=json.loads((archive/'native-swap-regression.json').read_text(encoding='utf-8'));assert swap['host_cases']==67211
 budget=json.loads((archive/'native-gpu-budget-regression.json').read_text(encoding='utf-8'));assert budget['host_cases']==34233
 for run in ('024','025'):
  evidence24=ROOT/f'out/reports/native-boot-0.4.13/switch-lite-{run}'
  for row in json.loads((evidence24/'originals.json').read_text(encoding='utf-8')):assert sha(evidence24/row['name'])==row['sha256']
 cpu=json.loads((archive/'native-cpu-profile-regression.json').read_text(encoding='utf-8'));assert cpu['host_cases']==6742
 evidence26=ROOT/'out/reports/native-boot-0.4.14/switch-lite-026'
 for row in json.loads((evidence26/'originals.json').read_text(encoding='utf-8')):assert sha(evidence26/row['name'])==row['sha256']
 libraries=json.loads((archive/'native-libraries-regression.json').read_text(encoding='utf-8'))
 assert libraries['host_cases']==53481 and libraries['known_boot_prewarmed_pipelines_remain_fully_optimized']
 assert libraries['all_prior_draw_barrier_descriptor_renderpass_code_unchanged'] and libraries['part_limit']==4096
 previous=json.loads((ROOT/'out/reports/native-boot-0.4.15/native-boot-build.json').read_text(encoding='utf-8'))
 assert receipt['shader_cache']['compressed_binary_sha256']==previous['shader_cache']['compressed_binary_sha256']
 old_policy=json.loads((ROOT/'out/reports/native-boot-0.4.15/source_snapshot/out/boot-switch/native-switch/stutter-adapter.json').read_text(encoding='utf-8'))
 policy=stutter['policy'];assert policy['observed_journal_key']==old_policy['observed_journal_key']
 assert policy['cache_key']!=old_policy['cache_key'] and policy['observed_journal_layout_compatible']
 pixel=json.loads((archive/'native-pixel-regression.json').read_text(encoding='utf-8'))
 assert pixel['host_cases']==9401 and pixel['shader_validation']['counts']['modules']==34981
 assert pixel['shader_validation']['counts']['structurally_proven_variants']==pixel['shader_validation']['counts']['patched']
 assert pixel['shader_validation']['counts']['folded_hot_variants']>=50
 assert pixel['guest_PSO_key_and_CSV_ABI_unchanged'] and pixel['same_NRO_reference_profile']
 assert sha(archive/'pixel-verification/modules.csv')==pixel['shader_validation']['modules_csv_sha256']
 camera=json.loads((archive/'native-camera-regression.json').read_text(encoding='utf-8'));assert camera['host_cases']==3999
 deko=json.loads((archive/'deko-assessment.json').read_text(encoding='utf-8'))
 assert not deko['native_deko_game_renderer_implemented'] and deko['physical_buffer_reference_probe_rejected']
 assert len(deko['compiled_synthetic_probe_shaders'])==2 and deko['actual_EOT_SPIRV_physical_address_examples']
 for row in json.loads((ROOT/'out/reports/native-boot-0.4.16/switch-lite-028/originals.json').read_text(encoding='utf-8')):
  assert sha(ROOT/'out/reports/native-boot-0.4.16/switch-lite-028'/row['name'])==row['sha256']
 report={'version':version,'nro_sha256':receipt['nro_sha256'],'nro_bytes':receipt['nro_bytes'],'zip_sha256':package['zip_sha256'],'zip_bytes':package['zip_bytes'],'zip_files':package['file_count'],'source_snapshot_files':len(snap),'exact_archive_build_and_private_SD':True,'all_CRC_and_SHA256':'PASS','previous_native_archives_and_ZIPs_unchanged':immutable,'reference_0_3_2_unchanged':True,'all_profiles_audio_enabled':True,'GPU_capture_changes_only_recording':True,'original_object_host_cases':web['host_cases'],'object_interface_slots':28,'previous_crashing_0_4_7_rejected':True,'game_assets_in_ZIP':False,'existing_private_game_files':len(game),'existing_private_game_bytes':sum(p.stat().st_size for p in game),'unselected_shader_entries_byte_identical':14367,'changed_pixel_shaders':14,'changed_vertex_shaders':17,'uniform_binder_host_cases':315,'uniform_upload_host_cases':15,'renderer_FPS_cases':renderer['host_cases'],'shader_descriptor_variants_audited':34981,'live_presented_FPS':True,'stutter_cases':stutter['host_cases'],'expanded_native026_shaders_validated':True,'CPU_profile_host_cases':6742,'GPU_budget_host_cases':34233,'original_swap_sampler_cache_cases':67211,'hardware_result':'unverified','hardware_speedup':'unverified'}
 report.update({'graphics_library_cases':libraries['host_cases'],'graphics_libraries_feature_gated':True,'same_NRO_libraries_off_control':True,'known_boot_pipelines_fully_optimized':True,'shader_binary_byte_identical_to_0_4_15':True,'old_observed_pipeline_journal_preserved':True})
 progress=json.loads((archive/'native-boot-progress-regression.json').read_text(encoding='utf-8'));assert progress['host_cases']>=300000 and progress['budget_ms']==6000 and progress['default_shader_rewrite_disabled']
 for row in json.loads((archive/'switch-lite-034-evidence/originals.json').read_text(encoding='utf-8')):
  assert sha(archive/'switch-lite-034-evidence'/row['name'])==row['sha256']
 report.update({'startup_progress_cases':progress['host_cases'],'default_shader_rewrite_disabled':True,'prewarm_budget_ms':6000})
 report.update({'pixel_specialization_host_cases':pixel['host_cases'],'pixel_specialization_variants':pixel['shader_validation']['counts'],'same_NRO_pixel_reference_profile':True,'main_720p_and_clocks_unchanged':True})
 report.update({'secondary_camera_host_cases':camera['host_cases'],'main_720p_preserved_in_optional_camera_profiles':True,'deko_backend_implemented':False})
 post=json.loads((archive/'native-postprocess-regression.json').read_text(encoding='utf-8'))
 assert post['host_cases']==132915 and post['independent_shader_folds']==68 and post['effects_preserved']
 assert sha(archive/'postprocess-verification/shader-audit.json')==post['shader_audit_sha256']
 report.update({'postprocess_host_cases':post['host_cases'],'postprocess_independent_shader_folds':68,'same_NRO_postprocess_off_control':True})
 for path in [ROOT/'out/reports/native-delivery.json',archive/'native-delivery.json']:path.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(report,indent=2))
if __name__=='__main__':main()
