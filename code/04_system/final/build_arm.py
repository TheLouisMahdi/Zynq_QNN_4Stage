"""Build the production Cortex-A9 ELF from the frozen XSA with Vitis 2023.2."""
from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import argparse
import hashlib
import json
import os
import subprocess
from patch_board_bsp import patch_phy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WORK = ROOT / 'artifacts/vitis/arm_ps_p8_idx32'
ARM = ROOT / 'code/02_arm_ps'
LOG = ROOT / 'artifacts/reports/system/logs/arm_real_build.log'


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vitis', type=Path, default=Path(os.environ.get('XILINX_VITIS', 'C:/Xilinx/Vitis/2023.2')))
    parser.add_argument('--reuse-bsp', action='store_true', help='Use already generated BSP; clean generation is default')
    args = parser.parse_args()
    gcc_dir = args.vitis / 'gnu/aarch32/nt/gcc-arm-none-eabi/bin'
    gcc = gcc_dir / 'arm-none-eabi-gcc.exe'
    make_dir = args.vitis / 'gnuwin/bin'
    for path in (gcc, make_dir / 'make.exe', args.vitis / 'bin/xsct.bat'):
        if not path.is_file(): raise SystemExit(f'Missing Vitis tool: {path}')
    env = dict(os.environ, PATH=f'{gcc_dir}{os.pathsep}{make_dir}{os.pathsep}' + os.environ['PATH'])
    bsp = WORK / 'headless_bsp'
    output = WORK / 'zqnn_arm_ps/Debug'
    output.mkdir(parents=True, exist_ok=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open('w', encoding='utf-8') as log:
        def run(command, cwd=ROOT):
            log.write('\n' + subprocess.list2cmdline(list(map(str, command))) + '\n'); log.flush()
            subprocess.run(list(map(str, command)), cwd=cwd, env=env, stdout=log,
                           stderr=subprocess.STDOUT, check=True, timeout=240)
        if not args.reuse_bsp:
            run([args.vitis / 'bin/xsct.bat', Path(__file__).with_name('generate_arm_bsp.tcl')])
        phy_source = patch_phy(bsp)
        log.write(f'BOARD PHY OVERLAY: {phy_source}\n'); log.flush()
        run([make_dir / 'make.exe', '-B', '-C', bsp])
        includes = bsp / 'ps7_cortexa9_0/include'
        libraries = bsp / 'ps7_cortexa9_0/lib'
        flags = ['-std=c11', '-O2', '-g', '-Wall', '-Wextra', '-Werror', '-mcpu=cortex-a9',
                 '-mfpu=vfpv3', '-mfloat-abi=hard', '-DZQNN_PLATFORM_VITIS=1', '-DZQNN_ACCEL_STUB=0',
                 f'-I{ARM / "include"}', f'-I{includes}']
        objects = []
        for source in sorted((ARM / 'src').glob('*.c')):
            obj = output / (source.stem + '.o')
            run([gcc, *flags, '-c', source, '-o', obj]); objects.append(obj)
        elf = output / 'zqnn_arm_ps.elf'
        crt = [subprocess.check_output([str(gcc), '-mcpu=cortex-a9', '-mfpu=vfpv3', '-mfloat-abi=hard',
                '-print-file-name=' + name], env=env, text=True).strip() for name in ('crti.o', 'crtbegin.o', 'crtend.o', 'crtn.o')]
        run([gcc, '-nostartfiles', '-mcpu=cortex-a9', '-mfpu=vfpv3', '-mfloat-abi=hard',
             '-Wl,-build-id=none', '-Wl,-Map=' + str(output / 'zqnn_arm_ps.map'),
             '-Wl,--defsym,_HEAP_SIZE=0x100000', '-Wl,--defsym,_STACK_SIZE=0x10000',
             '-T', ARM / 'lscript.ld', '-L', libraries, '-o', elf, *crt[:2], *objects,
             '-Wl,--start-group', '-llwip4', '-lxil', '-lm', '-lc', '-lgcc', '-Wl,--end-group', *crt[2:]])
        run([gcc_dir / 'arm-none-eabi-size.exe', elf])
        run([gcc_dir / 'arm-none-eabi-readelf.exe', '-h', elf])
    tracked = [p for p in ARM.rglob('*') if p.is_file() and p.suffix in {'.c', '.h', '.ld'}
               and 'tests_or_stubs' not in p.parts]
    tracked += [Path(__file__), Path(__file__).with_name('generate_arm_bsp.tcl'), Path(__file__).with_name('patch_board_bsp.py'), phy_source,
                includes / 'xparameters.h', includes / 'lwipopts.h', libraries / 'libxil.a', libraries / 'liblwip4.a',
                ROOT / 'fpga/builds/system_p8_idx32/zqnn_system.xsa',
                ROOT / 'fpga/builds/system_p8_idx32/zqnn_system_wrapper.bit', elf]
    manifest = {'status': 'PASS', 'backend': 'REAL', 'target': 'ELF32 ARM Cortex-A9 executable',
                'physical_execution': 'NOT_RUN', 'files': {str(p.relative_to(ROOT)).replace('\\', '/'): sha(p) for p in tracked}}
    (output / 'build_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(f'REAL ARM ELF LINKED: {elf}')
    print(f'Build evidence: {LOG}')


if __name__ == '__main__': main()
