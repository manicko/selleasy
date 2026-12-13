"""Run one configured tool in a fresh process, without depending on global PATH."""
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
NATIVE = {'git':'git', 'uv':'uv', 'python-runtime':'python_runtime',
          'darktable':'darktable', 'magick':'imagemagick', 'exiftool':'exiftool'}


def command(root, tool, args, environ=None):
    root = root.resolve()
    env = dict(os.environ if environ is None else environ)
    config = json.loads((root/'.selleasy/tools.json').read_text(encoding='utf-8-sig'))
    venv = root/'components/tools/photo-xmp/Scripts'
    native = {alias: Path(config[key]) for alias,key in NATIVE.items()}
    for alias,path in native.items():
        if not path.is_absolute():
            raise ValueError(f'Invalid configured {alias} path: {path}; run install.cmd')
    paths = [str(venv)] + [str(native[x].parent) for x in ('darktable','magick','exiftool','uv','git','python-runtime')]
    legacy = root/'components/tools'
    paths += [p for p in env.get('PATH','').split(os.pathsep) if p and not Path(p.strip('"')).resolve().is_relative_to(legacy)]
    env['PATH'] = os.pathsep.join(dict.fromkeys(paths))
    env.update(PHOTO_XMP_SKILL_DIR=str(root/'.agents/skills/se-photo-xmp-editing'),
               FONTCONFIG_FILE=str(root/'components/tools/fontconfig/fonts.conf'),
               UV_CACHE_DIR=str(root/'.selleasy/uv-cache'), PYTHONUTF8='1',
               SE_BACKGROUND_PYTHON=str(root/'.selleasy/rembg/Scripts/python.exe'))
    if tool in native:
        argv = [str(native[tool])]
    elif tool == 'photo-xmp':
        argv = [str(venv/'photo-xmp.exe')]
    elif tool == 'python':
        argv = [str(venv/'python.exe')]
    elif tool == 'background':
        argv = [env['SE_BACKGROUND_PYTHON'], '-X', 'utf8', '-I', str(root/'components/scripts/background_removal.py')]
    else:
        raise ValueError(f'Unknown tool: {tool}')
    if not Path(argv[0]).is_file():
        raise FileNotFoundError(f'{tool}: {argv[0]}; run install.cmd')
    return argv + list(args), env


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h','--help'):
        print('Usage: se-tool.cmd <'+'|'.join((*NATIVE,'photo-xmp','python','background'))+'> [arguments...]')
        return 0
    try:
        argv, env = command(ROOT, sys.argv[1], sys.argv[2:])
        return subprocess.run(argv, env=env, shell=False).returncode
    except (OSError, ValueError, KeyError) as exc:
        print(f'SellEasy tool: {exc}', file=sys.stderr)
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
