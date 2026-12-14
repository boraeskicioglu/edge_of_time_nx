"""Keep EOT's static GameLogic loading and bounded tracing on Ultimate SDK."""
import argparse
from pathlib import Path
from prepare_deko_backend import ROOT, replace

def write(path,text):
    path.parent.mkdir(parents=True,exist_ok=True)
    if not path.is_file() or path.read_text(encoding='utf-8')!=text:
        path.write_text(text,encoding='utf-8',newline='\n')

def prepare(sdk,build):
    old=ROOT/'sources/sa2-nx/sdk'
    header='rex/system/static_modules.h'
    write(build/'include'/header,(old/'include'/header).read_text(encoding='utf-8'))
    name='src/system/kernel_state.cpp'
    loader=(sdk/name).read_text(encoding='utf-8')
    loader='#include <rex/system/static_modules.h>\n'+loader
    # Reuse the working loader's resolution of static entry points. Keep
    # Ultimate's surrounding load, image checks and rollback.
    previous=(old/name).read_text(encoding='utf-8')
    begin='    rex::platform::DynamicLibrary library_local;\n'
    end='      if (!register_func) {\n'
    start=previous.index(begin)
    stop=previous.index(end,start)
    current_start=loader.index(begin)
    current_stop=loader.index(end,current_start)
    loader=loader[:current_start]+previous[start:stop]+loader[current_stop:]
    registry='\nnamespace rex::system {\nnamespace {\nstd::map<std::string, StaticModuleEntry>& StaticModules()'
    loader+=previous[previous.index(registry):]
    write(build/'kernel_state.cpp',loader)

    profiler=(sdk/'src/ui/switch_perf.cpp').read_text(encoding='utf-8')
    profiler=replace(profiler,'#include <switch.h>',
        '#include <switch.h>\n#include "profile_window.h"\nextern "C" bool EotSwitchPerfSceneReady() __attribute__((weak));')
    profiler=replace(profiler,'    if (value == "true" || value == "1") sample_stacks = true;',
        '    if (value == "true" || value == "1") sample_stacks = true;\n'
        '    if (value == "false" || value == "0") sample_stacks = false;')
    profiler=replace(profiler,'  u64 sample_interval_ns = kSampleIntervalNs;','  u64 sample_interval_ns = 10000000ULL;')
    profiler=replace(profiler,'''  size_t mode_index = 0;
  while (true) {
    __real_svcSleepThread(sample_stacks ? sample_interval_ns : kPassiveIntervalNs);''',
        '''  size_t mode_index = 0;
  const bool sampling_requested = sample_stacks;
  eot::nx::ProfileWindow sample_window;
  while (true) {
    const bool ready = !EotSwitchPerfSceneReady || EotSwitchPerfSceneReady();
    sample_stacks = sample_window.Update(sampling_requested, ready, armGetSystemTick(), tick_freq);
    __real_svcSleepThread(sample_stacks ? sample_interval_ns : kPassiveIntervalNs);''')
    write(build/'switch_perf.cpp',profiler)

    inp=(sdk/'src/input/switch/switch_input_driver.cpp').read_text(encoding='utf-8')
    inp=replace(inp,'void (*rex_switch_capture_combo)() = nullptr;',
        'void (*rex_switch_capture_combo)() = nullptr;\n'
        'extern "C" uint64_t EotPortMenuFilterButtons(uint64_t held, uint16_t* inject_xinput) __attribute__((weak));')
    inp=replace(inp,'  if (index == 0 || (index == 1 && !slots_[0]->connected)) {\n    RouteRecording(held, left, right);\n  }',
        '  uint16_t eot_inject_xinput = 0;\n'
        '  if (index == 0 || (index == 1 && !slots_[0]->connected)) {\n'
        '    RouteRecording(held, left, right);\n'
        '    if (&EotPortMenuFilterButtons) {\n'
        '      held = EotPortMenuFilterButtons(held, &eot_inject_xinput);\n'
        '    }\n'
        '  }')
    inp=replace(inp,'  gamepad.buttons = buttons;',
        '  gamepad.buttons = static_cast<uint16_t>(buttons | eot_inject_xinput);')
    write(build/'switch_input_driver.cpp',inp)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('sdk',type=Path)
    parser.add_argument('build',type=Path)
    args=parser.parse_args()
    prepare(args.sdk,args.build)
