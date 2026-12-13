"""Read-only validation of the shared skill namespace and explicit references."""
import argparse
from pathlib import Path
import re
import subprocess
import sys
ROOT = Path(__file__).resolve().parents[2]
KNOWN = ('photo-edit', 'product-identify', 'listing-write', 'price-research',
         'listing-prepare', 'photo-xmp-editing', 'image-manipulation-image-magick')
NEW = 'se-background-remove'
TEXT = {'.md', '.markdown', '.txt', '.py', '.ps1', '.psm1', '.cmd', '.bat', '.sh', '.toml', '.json', '.jsonc', '.yaml', '.yml', '.ini', '.cfg', '.js', '.ts', '.xml', '.html'}
EXCLUDED = {'check_skills.py', 'test_workflow_tools.py'}
URL = re.compile(r'https?://[^\s<>\)\]`"\']+')
def skill_dirs(root):
    base = root / '.agents/skills'
    if not base.is_dir():
        raise RuntimeError(f'Missing skill directory: {base}')
    result = {}
    for path in sorted(base.iterdir()):
        if path.is_dir() and (path / 'SKILL.md').is_file():
            if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
                raise RuntimeError(f'External/symlink skill directory: {path}')
            result[path.name] = path
    return result


def project_files(root, git):
    candidates = set(root.iterdir())
    for folder in ('.agents', '.codex', '.opencode', 'components/scripts', 'tests', 'dependencies'):
        base = root / folder
        if base.is_dir():
            candidates.update(base.rglob('*'))
    # Include other tracked project files (e.g. CI or agent config elsewhere).
    if (root / '.git').exists():
        result = subprocess.run([git, '-C', str(root), 'ls-files', '-z'], check=True, stdout=subprocess.PIPE)
        candidates.update(root / name for name in result.stdout.decode('utf-8').split('\0') if name)
    for path in sorted(candidates):
        if not path.is_file() or path.is_symlink() or path.name in EXCLUDED:
            continue
        rel = path.relative_to(root)
        if not path.resolve().is_relative_to(root.resolve()):
            continue
        if any(part in ('.git', '.selleasy', '__pycache__', '.venv', 'node_modules') for part in rel.parts):
            continue
        if rel.parts[0] == 'data' or rel.parts[:2] == ('components', 'tools'):
            continue
        if path.name.lower().startswith(('license', 'copying', 'notice')) or path.suffix.lower() not in TEXT:
            continue
        yield path


def validate_refs(text, path, names):
    text = URL.sub(lambda m: m.group() if 'github.com/manicko/selleasy/' in m.group() else '', text)
    refs = set(re.findall(r'(?:\$|@|\.agents[/\\]skills[/\\]|\.\.[/\\])(se-[a-z0-9][a-z0-9-]*)(?![a-z0-9-])', text))
    unknown = refs - names
    if unknown:
        raise RuntimeError(f'Unresolved skill reference in {path}: {sorted(unknown)}')



def check(root, git='git'):
    dirs = skill_dirs(root)
    expected = {'se-' + name for name in KNOWN} | {NEW}
    if not expected <= set(dirs):
        raise ValueError(f'Missing skills: {sorted(expected - set(dirs))}')
    for name, folder in dirs.items():
        if not name.startswith('se-'):
            raise ValueError(f'Old skill directory still present: {folder}; apply the source update, not an overlay')
        text = (folder/'SKILL.md').read_text(encoding='utf-8-sig')
        header = text.split('---', 2)
        if len(header) != 3 or not re.search(rf'(?m)^name: {re.escape(name)}\s*$', header[1]):
            raise ValueError(f'Incorrect skill frontmatter: {folder}')
    for path in project_files(root, git):
        text = path.read_text(encoding='utf-8-sig')
        validate_refs(text, path.relative_to(root), set(dirs))
        without_urls = URL.sub(lambda m: m.group() if 'github.com/manicko/selleasy/' in m.group() else '', text)
        for old in KNOWN:
            if re.search(rf'(?<![A-Za-z0-9_-]){re.escape(old)}(?![A-Za-z0-9_-])', without_urls):
                raise ValueError(f'Stale skill reference {old}: {path.relative_to(root)}')
    print(f'Passed {len(dirs)} skill namespaces and explicit references.')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--git', default='git')
    args = parser.parse_args()
    try:
        check(args.root.resolve(), args.git)
    except Exception as exc:
        print(f'Skill audit failed: {exc}', file=sys.stderr)
        raise SystemExit(1)
