# -*- coding: utf-8 -*-
r"""launcher_param_audit.py -- 启动器参数对账门（2026-12-19 用户令：更新启动器必须按规则，不按规则即截断）

判据：启动器【默认组合】(DEFAULTS) 与【实机口径预设】经它自己的
      build_command + env_for_launch 实算出来的 argv / flags / env，
      必须与 evidence\starts\launcher_param_baseline.json 逐项相等。
      基线来自最近一次权威实机起服的 start_ledger 条目（当前 = fixdsh4，2026-12-18 07:19:54）。

用法：
    python -X utf8 scripts\launcher_param_audit.py [--root DIR] [--launcher FILE] [--baseline FILE]

退出码：0 = PASS（0 差异）  1 = BLOCKED（有差异）  2 = 输入/环境错误
被谁调用：scripts\gates\launcher_dim_gate.ps1（exit 5 时 gates.ps1 拦 commit；pre-commit / pre-push 都跑 gates）
"""
import argparse
import io
import json
import os
import sys


def argmap(argv):
    """把 ['--k','v','--flag',...] 拆成 ({k:v}, {flags})。"""
    m, flags = {}, set()
    i = 0
    while i < len(argv):
        t = argv[i]
        if isinstance(t, str) and t.startswith('--'):
            if i + 1 < len(argv) and isinstance(argv[i + 1], str) and not argv[i + 1].startswith('--'):
                m[t] = argv[i + 1]
                i += 2
                continue
            flags.add(t)
        i += 1
    return m, flags


def diff_block(tag, got, want):
    out = []
    for k in sorted(set(got) | set(want)):
        if got.get(k) != want.get(k):
            out.append('  %s %s: 实算=%r 基线=%r' % (tag, k, got.get(k), want.get(k)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='')
    ap.add_argument('--launcher', default='')
    ap.add_argument('--baseline', default='')
    a = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.abspath(a.root or os.path.dirname(here))
    launcher = a.launcher or os.path.join(root, 'ninfer_launcher.py')
    baseline_path = a.baseline or os.path.join(root, 'evidence', 'starts', 'launcher_param_baseline.json')

    for p, nm in ((launcher, 'launcher'), (baseline_path, 'baseline')):
        if not os.path.exists(p):
            print('BLOCKED[launcher-params]: %s 不存在 -> %s' % (nm, p))
            return 2
    try:
        base = json.load(io.open(baseline_path, encoding='utf-8'))
    except Exception as e:
        print('BLOCKED[launcher-params]: 基线读取失败: %s' % e)
        return 2

    sys.path.insert(0, os.path.dirname(os.path.abspath(launcher)))
    try:
        import ninfer_launcher as L
    except Exception as e:
        print('BLOCKED[launcher-params]: import ninfer_launcher 失败: %s' % e)
        return 2

    preset_name = base.get('preset', '')
    want_argv = base.get('argv', {})
    want_flags = set(base.get('flags', []))
    want_env = base.get('env', {})
    skip_env = set(base.get('env_not_compared', []))

    combos = [('默认组合(DEFAULTS)', dict(L.DEFAULTS), None)]
    if preset_name:
        if preset_name not in L.PRESET_PROFILES:
            print('BLOCKED[launcher-params]: 基线的预设名不在 PRESET_PROFILES: %r' % preset_name)
            return 1
        combos.append(('预设' + preset_name, dict(L.PRESET_PROFILES[preset_name]), preset_name))

    diffs = []
    for label, combo, profile in combos:
        try:
            exe, argv = L.build_command(combo)
            env = L.env_for_launch(exe=L.ENGINE_SELF, profile=profile, combo=combo)
        except Exception as e:
            diffs.append('  [%s] 实算异常: %s' % (label, e))
            continue
        am, fl = argmap(list(argv))
        if am != want_argv:
            diffs.append('  [%s] argv 不一致（%d 项）:' % (label, len(diff_block('argv', am, want_argv))))
            diffs += ['  ' + label + x for x in diff_block('argv', am, want_argv)]
        if fl != want_flags:
            diffs.append('  [%s] flags: 实算=%s 基线=%s' % (label, sorted(fl), sorted(want_flags)))
        for k in sorted(want_env):
            if k in skip_env:
                continue
            if str(env.get(k, '')) != str(want_env[k]):
                diffs.append('  [%s] env %s: 实算=%r 基线=%r' % (label, k, env.get(k, ''), want_env[k]))

    if diffs:
        print("BLOCKED[launcher-params]: 启动器默认/预设与实机基线 '%s' 不一致（%d 处）——按《启动器规则》第六节改 1.1 真源" % (base.get('source', '?'), len(diffs)))
        for d in diffs[:16]:
            print(d)
        if len(diffs) > 16:
            print('  ... 还有 %d 处' % (len(diffs) - 16))
        return 1

    print('PASS[launcher-params]: 默认+预设 = 基线 %s（%d CLI / %d flags / %d env 全等）' % (
        base.get('source', '?'), len(want_argv), len(want_flags), len([k for k in want_env if k not in skip_env])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
