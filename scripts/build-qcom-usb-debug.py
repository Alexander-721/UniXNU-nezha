#!/usr/bin/env python3
"""Adapt the pinned standalone USB archive recipe to UniXNU's component outputs.

The module owns all driver compilation and symbol audits. Use this target's
real PE record; never reuse an archive from another kernel or candidate.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from kernel_target import check_object

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--component', type=Path, required=True)
    parser.add_argument('--soc', required=True)
    parser.add_argument('--profile', required=True)
    args = parser.parse_args()
    component = args.component.resolve()
    userlog_enabled = os.environ.get('UNIXNU_QCOM_USB_USERLOG') == '1'
    actual_tree = None
    comp_prefix = subprocess.check_output(
        ['git', '-C', component, 'rev-parse', '--show-prefix'], text=True).strip().rstrip('/')
    if userlog_enabled:
        if comp_prefix:
            actual_tree = subprocess.check_output(
                ['git', '-C', component, 'rev-parse', f'HEAD:{comp_prefix}'], text=True).strip()
        else:
            actual_tree = subprocess.check_output(['git', '-C', component, 'write-tree'], text=True).strip()
        expected_tree = os.environ.get('UNIXNU_QCOM_USB_USERLOG_TREE')
        if expected_tree and actual_tree != expected_tree:
            raise SystemExit(f'USB component tree {actual_tree} differs from expected {expected_tree}')
        if (subprocess.check_output(['git', '-C', component, 'diff', '--name-only', '--', '.']) or
                subprocess.check_output(['git', '-C', component, 'ls-files', '--others', '--exclude-standard', '--', '.'])):
            raise SystemExit('USB component has unstaged or untracked input outside its reviewed overlay')
    elif subprocess.check_output(['git', '-C', component, 'status', '--porcelain', '--', '.']):
        raise SystemExit('USB component must be a clean pinned source checkout')
    record = ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/pexpert/DEVELOPMENT/pe_kprintf.o.json'
    if not record.is_file():
        raise SystemExit('Generate the actual target PE compile record before building USB')
    xnu_work = (ROOT / '.cache/xnu-work').resolve()
    patch_dir = component / 'patches' / args.profile
    patches = sorted(patch_dir.glob('*.patch'))
    if not patches:
        raise SystemExit('No USB debug patches found for profile: ' + args.profile)
    rev_check = subprocess.run(
        ['git', '-C', str(xnu_work), 'apply', '--reverse', '--check', *[str(p) for p in reversed(patches)]],
        capture_output=True, text=True,
    )
    if rev_check.returncode != 0:
        raise SystemExit('USB debug hooks are not cleanly applied in .cache/xnu-work:\n' + rev_check.stderr)
    patch_state = {
        'profile': args.profile,
        'xnu': str(xnu_work),
        'xnu_revision': os.environ.get('UNIXNU_XNU_COMMIT', 'younixnu-uck-12377'),
        'action': 'status',
        'state_before': 'applied',
        'younixnu_uck_verified': True,
        'patch_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in patches},
    }
    cache = ROOT / '.cache/qcom-usb-debug'
    cache.mkdir(parents=True, exist_ok=True)
    # Standalone build.py deliberately rejects reused output directories.
    # Keep failed evidence; every attempt recompiles with this target's headers.
    attempt = Path(tempfile.mkdtemp(prefix='archive-', dir=cache)) / 'module'
    command = ['python3', component / 'scripts/build.py', '--compile-record', record,
               '--soc', args.soc, '--xnu-profile', args.profile, '--output', attempt]
    userlog_record = None
    if userlog_enabled:
        userlog_record = ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/bsd/DEVELOPMENT/subr_prf.o.json'
        if not userlog_record.is_file():
            raise SystemExit('Generate this target BSD compile record before building UserLog')
        command += ['--userlog-compile-record', userlog_record]
    subprocess.run(command, check=True)
    for obj in sorted(attempt.glob('*.o')):
        check_object(obj.read_bytes(), str(obj))
    archive = attempt / 'libQcomXnuUsbDebug.a'
    report = json.loads((attempt / 'build-report.json').read_text())
    if userlog_record is not None and (report.get('userlog_enabled') is not True or
            report.get('userlog_compile_record_sha256') != hashlib.sha256(userlog_record.read_bytes()).hexdigest()):
        raise SystemExit('Standalone UserLog did not consume the actual target BSD compile record')
    if hashlib.sha256(archive.read_bytes()).hexdigest() != report['archive_sha256']:
        raise SystemExit('Standalone USB archive report/hash mismatch')
    report.update(component_revision=subprocess.check_output(
        ['git', '-C', component, 'rev-parse', 'HEAD'], text=True).strip(),
        target_objects_validated=True, evidence_directory=str(attempt))
    report['consumer_patch_state'] = patch_state
    if userlog_enabled:
        report.update(component_base_tree=subprocess.check_output(
            ['git', '-C', component, 'rev-parse', 'HEAD^{tree}'], text=True).strip(),
            component_source_tree=actual_tree, component_source_directory=str(component),
            userlog_compile_record=str(userlog_record))
    output = ROOT / 'build/qcom-usb-debug'
    output.mkdir(parents=True, exist_ok=True)
    temporary = output / 'libQcomXnuUsbDebug.a.new'
    shutil.copyfile(archive, temporary)
    temporary.replace(output / archive.name)
    (output / 'build-report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(output / archive.name)


if __name__ == '__main__':
    main()
