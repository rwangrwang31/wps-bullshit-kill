#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WPS Office 完全卸载脚本 - 第二阶段
负责：HKCU 注册表深度清理（仅需普通用户权限）

清理范围：
  - HKCU\Software\Classes  (ProgID / CLSID / TypeLib / Interface / ContextMenu / MIMEdb)
  - HKCU\Software\Kingsoft
  - HKCU\Software\RegisteredApplications
  - HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts (UserChoice/OpenWithProgids)
  - HKCU\Software\Microsoft\Windows\CurrentVersion\ApplicationAssociationToasts
  - HKCU\Software\Microsoft\Windows\CurrentVersion\App Paths
  - HKCU\Software\Classes\Local Settings\...\MuiCache
  - HKCU\Software\Microsoft\Windows\ShellNoRoam\MUICache (旧版)

用法：直接双击 或 python 02_registry_deep_clean.py
不需要第三方库，仅需 Python 3.x（Windows 自带 winreg）
"""

import winreg
import re
import subprocess
import sys
import time
import os

# ── 关键字正则 ──────────────────────────────────────────
WPS_KW = re.compile(
    r'(?i)(wps|kingsoft|qing|kso|kwps|kswps|kpdf|'
    r'WPP\.|ET\.[A-Z]|KET\.|ksobak|photolaunch|wpsofd|'
    r'wpscloud|wpsimg|wpspdf)'
)

HKCU = winreg.HKEY_CURRENT_USER
cleaned_total = 0


def is_wps(s: str) -> bool:
    return bool(WPS_KW.search(s)) if s else False


def del_key_tree(hive, path: str) -> bool:
    """递归删除注册表键树"""
    global cleaned_total
    try:
        k = winreg.OpenKey(hive, path, 0, winreg.KEY_ALL_ACCESS)
        while True:
            try:
                sub = winreg.EnumKey(k, 0)
                del_key_tree(hive, path + '\\' + sub)
            except OSError:
                break
        winreg.CloseKey(k)
        winreg.DeleteKey(hive, path)
        cleaned_total += 1
        return True
    except Exception:
        return False


def del_value(hive, key_path: str, val_name: str) -> bool:
    global cleaned_total
    try:
        k = winreg.OpenKey(hive, key_path, 0, winreg.KEY_ALL_ACCESS)
        winreg.DeleteValue(k, val_name)
        winreg.CloseKey(k)
        cleaned_total += 1
        return True
    except Exception:
        return False


def enum_subkeys(hive, path: str) -> list:
    result = []
    try:
        k = winreg.OpenKey(hive, path, 0, winreg.KEY_READ)
        i = 0
        while True:
            try:
                result.append(winreg.EnumKey(k, i))
                i += 1
            except OSError:
                break
        winreg.CloseKey(k)
    except Exception:
        pass
    return result


def enum_values(hive, path: str) -> list:
    """返回 [(name, data, type), ...]"""
    result = []
    try:
        k = winreg.OpenKey(hive, path, 0, winreg.KEY_READ)
        i = 0
        while True:
            try:
                result.append(winreg.EnumValue(k, i))
                i += 1
            except OSError:
                break
        winreg.CloseKey(k)
    except Exception:
        pass
    return result


def read_default(hive, path: str) -> str:
    try:
        k = winreg.OpenKey(hive, path, 0, winreg.KEY_READ)
        v, _ = winreg.QueryValueEx(k, '')
        winreg.CloseKey(k)
        return str(v) if v else ''
    except Exception:
        return ''


def set_default_empty(hive, path: str):
    global cleaned_total
    try:
        k = winreg.OpenKey(hive, path, 0, winreg.KEY_ALL_ACCESS)
        winreg.SetValueEx(k, '', 0, winreg.REG_SZ, '')
        winreg.CloseKey(k)
        cleaned_total += 1
    except Exception:
        pass


# ══════════════════════════════════════════════════════════
# 清理函数
# ══════════════════════════════════════════════════════════

def clean_hkcu_software_kingsoft():
    print("\n[1] HKCU\\Software\\Kingsoft")
    del_key_tree(HKCU, r'Software\Kingsoft')
    del_key_tree(HKCU, r'Software\WPS')


def clean_hkcu_classes_context_menus():
    """清理 *\shellex 和 Directory\shellex 中的WPS处理器"""
    print("\n[2] ContextMenu / ShellEx handlers")
    for base in [
        r'Software\Classes\*\shellex\ContextMenuHandlers',
        r'Software\Classes\Directory\shellex\ContextMenuHandlers',
        r'Software\Classes\Directory\Background\shellex\ContextMenuHandlers',
        r'Software\Classes\Folder\shellex\ContextMenuHandlers',
    ]:
        for sk in enum_subkeys(HKCU, base):
            if is_wps(sk):
                r = del_key_tree(HKCU, base + '\\' + sk)
                if r:
                    print(f"  Removed: ...\\ContextMenuHandlers\\{sk}")

    # CopyHookHandlers
    for base in [
        r'Software\Classes\Directory\shellex\CopyHookHandlers',
        r'Software\Classes\*\shellex\CopyHookHandlers',
    ]:
        for sk in enum_subkeys(HKCU, base):
            if is_wps(sk):
                del_key_tree(HKCU, base + '\\' + sk)
                print(f"  Removed CopyHook: {sk}")


def clean_hkcu_classes_progids():
    """清理 HKCU\Software\Classes 下的WPS ProgID顶层键"""
    print("\n[3] HKCU\\Classes ProgIDs")
    for sk in enum_subkeys(HKCU, r'Software\Classes'):
        if not sk.startswith('.'): # 扩展名单独处理
            if is_wps(sk):
                r = del_key_tree(HKCU, r'Software\Classes\\' + sk)
                if r:
                    print(f"  Removed ProgID: {sk}")
            else:
                # 检查 shell\open\command 是否指向WPS
                cmd_path = r'Software\Classes\\' + sk + r'\shell\open\command'
                d = read_default(HKCU, cmd_path)
                if is_wps(d):
                    del_key_tree(HKCU, r'Software\Classes\\' + sk)
                    print(f"  Removed (by command): {sk}")


def clean_hkcu_classes_extensions():
    """清理 HKCU\Software\Classes 下所有文件扩展名的WPS关联"""
    print("\n[4] HKCU\\Classes 文件扩展名关联")
    for ext in enum_subkeys(HKCU, r'Software\Classes'):
        if not ext.startswith('.'):
            continue
        ext_path = r'Software\Classes\\' + ext

        # 清空默认值（如果指向WPS ProgID）
        dv = read_default(HKCU, ext_path)
        if is_wps(dv):
            set_default_empty(HKCU, ext_path)
            print(f"  Cleared default: {ext} (was {dv})")

        # 删除 Content Type
        for nm, data, _ in enum_values(HKCU, ext_path):
            if nm == 'Content Type' and is_wps(str(data)):
                del_value(HKCU, ext_path, nm)

        # OpenWithProgids
        owp = ext_path + r'\OpenWithProgids'
        for nm, _, _ in enum_values(HKCU, owp):
            if is_wps(nm):
                del_value(HKCU, owp, nm)
                print(f"  Removed OpenWithProgids: {ext}\\{nm}")

        # 删除WPS ProgID 子键（如 .doc\WPS.Doc.6）
        for sk in enum_subkeys(HKCU, ext_path):
            if is_wps(sk):
                del_key_tree(HKCU, ext_path + '\\' + sk)
                print(f"  Removed ext subkey: {ext}\\{sk}")


def clean_hkcu_classes_clsid():
    """清理 HKCU\Software\Classes\CLSID 和 WOW6432Node\CLSID"""
    print("\n[5] HKCU\\Classes CLSID")
    for clsid_root in [r'Software\Classes\CLSID', r'Software\Classes\WOW6432Node\CLSID']:
        for clsid in enum_subkeys(HKCU, clsid_root):
            path = clsid_root + '\\' + clsid
            dv = read_default(HKCU, path)
            inproc = read_default(HKCU, path + r'\InprocServer32')
            localsvr = read_default(HKCU, path + r'\LocalServer32')
            if any(is_wps(x) for x in [dv, inproc, localsvr]):
                del_key_tree(HKCU, path)
                print(f"  Removed CLSID: {clsid} ({dv[:40]})")


def clean_hkcu_classes_typelib_interface():
    """清理 TypeLib / Interface"""
    print("\n[6] TypeLib / Interface")
    for tl_id in enum_subkeys(HKCU, r'Software\Classes\TypeLib'):
        tl_path = r'Software\Classes\TypeLib\\' + tl_id
        found = False
        for ver in enum_subkeys(HKCU, tl_path):
            ver_path = tl_path + '\\' + ver
            dv = read_default(HKCU, ver_path)
            hd = read_default(HKCU, ver_path + r'\HELPDIR')
            if is_wps(dv) or is_wps(hd):
                found = True
                break
        if found:
            del_key_tree(HKCU, tl_path)
            print(f"  Removed TypeLib: {tl_id}")

    for iface_root in [r'Software\Classes\Interface', r'Software\Classes\WOW6432Node\Interface']:
        for iid in enum_subkeys(HKCU, iface_root):
            dv = read_default(HKCU, iface_root + '\\' + iid)
            if is_wps(dv):
                del_key_tree(HKCU, iface_root + '\\' + iid)
                print(f"  Removed Interface: {iid} ({dv})")


def clean_hkcu_classes_misc():
    """清理 MIME、SystemFileAssociations、Applications、PackagedCom"""
    print("\n[7] MIME / SystemFileAssociations / Applications / PackagedCom")

    # MIME Database
    for mime in enum_subkeys(HKCU, r'Software\Classes\MIME\Database\Content Type'):
        if is_wps(mime):
            del_key_tree(HKCU, r'Software\Classes\MIME\Database\Content Type\\' + mime)
            print(f"  Removed MIME: {mime}")

    # SystemFileAssociations TypeOverlay
    for ext in enum_subkeys(HKCU, r'Software\Classes\SystemFileAssociations'):
        sfa_path = r'Software\Classes\SystemFileAssociations\\' + ext
        for nm, data, _ in enum_values(HKCU, sfa_path):
            if is_wps(str(data)):
                del_value(HKCU, sfa_path, nm)
                print(f"  Cleared SFA: {ext}[{nm}]")
        # 整个WPS专属格式键
        if is_wps(ext):
            del_key_tree(HKCU, sfa_path)
            print(f"  Removed SFA ext: {ext}")

    # Applications (photolaunch.exe, wps.exe, etc.)
    for app in enum_subkeys(HKCU, r'Software\Classes\Applications'):
        if is_wps(app):
            del_key_tree(HKCU, r'Software\Classes\Applications\\' + app)
            print(f"  Removed Application: {app}")

    # PackagedCom wpsappext
    for pkg in enum_subkeys(HKCU, r'Software\Classes\PackagedCom\Package'):
        if is_wps(pkg):
            del_key_tree(HKCU, r'Software\Classes\PackagedCom\Package\\' + pkg)
            print(f"  Removed PackagedCom: {pkg}")


def clean_file_exts_userChoice():
    """清理 FileExts UserChoice / OpenWithProgids"""
    print("\n[8] FileExts UserChoice / OpenWithProgids")
    fe_root = r'Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts'

    for ext in enum_subkeys(HKCU, fe_root):
        ext_path = fe_root + '\\' + ext

        # UserChoice
        uc_path = ext_path + r'\UserChoice'
        try:
            k = winreg.OpenKey(HKCU, uc_path, 0, winreg.KEY_READ)
            pv, _ = winreg.QueryValueEx(k, 'ProgId')
            winreg.CloseKey(k)
            if is_wps(str(pv)):
                pk = winreg.OpenKey(HKCU, ext_path, 0, winreg.KEY_ALL_ACCESS)
                try:
                    winreg.DeleteKey(pk, 'UserChoice')
                    cleaned_total_inc()
                    print(f"  Removed UserChoice: {ext} -> {pv}")
                except Exception as e:
                    print(f"  WARN UserChoice {ext}: {e}")
                finally:
                    winreg.CloseKey(pk)
        except Exception:
            pass

        # UserChoiceLatest
        ucl_path = ext_path + r'\UserChoiceLatest'
        ucl_pv = ''
        try:
            k = winreg.OpenKey(HKCU, ucl_path + r'\ProgId', 0, winreg.KEY_READ)
            ucl_pv, _ = winreg.QueryValueEx(k, 'ProgId')
            winreg.CloseKey(k)
        except Exception:
            pass
        if is_wps(ucl_pv) or is_wps(ext):
            try:
                pk = winreg.OpenKey(HKCU, ext_path, 0, winreg.KEY_ALL_ACCESS)
                winreg.DeleteKey(pk, 'UserChoiceLatest')
                winreg.CloseKey(pk)
            except Exception:
                pass

        # OpenWithProgids
        owp_path = ext_path + r'\OpenWithProgids'
        for nm, _, _ in enum_values(HKCU, owp_path):
            if is_wps(nm):
                del_value(HKCU, owp_path, nm)
                print(f"  Removed OWP: {ext}\\{nm}")

        # OpenWithList
        owl_path = ext_path + r'\OpenWithList'
        for nm, data, _ in enum_values(HKCU, owl_path):
            if is_wps(str(data)):
                del_value(HKCU, owl_path, nm)
                print(f"  Removed OWL: {ext} entry={nm}:{data}")

        # WPS专属格式的整个 FileExts 子键可删除
        if is_wps(ext) and ext in ['.wps','.wpt','.wptx','.ofd','.opg','.dps','.dpt','.pos','.posf','.posm','.ets','.fdf']:
            del_parent = fe_root
            try:
                pk = winreg.OpenKey(HKCU, del_parent, 0, winreg.KEY_ALL_ACCESS)
                del_key_tree(HKCU, ext_path)
                winreg.CloseKey(pk)
            except Exception:
                pass


def cleaned_total_inc():
    global cleaned_total
    cleaned_total += 1


def clean_association_toasts():
    print("\n[9] ApplicationAssociationToasts")
    tp = r'Software\Microsoft\Windows\CurrentVersion\ApplicationAssociationToasts'
    for nm, _, _ in enum_values(HKCU, tp):
        if is_wps(nm):
            del_value(HKCU, tp, nm)
            print(f"  Removed Toast: {nm[:60]}")


def clean_app_paths():
    print("\n[10] App Paths (HKCU)")
    ap = r'Software\Microsoft\Windows\CurrentVersion\App Paths'
    for exe in enum_subkeys(HKCU, ap):
        if is_wps(exe):
            del_key_tree(HKCU, ap + '\\' + exe)
            print(f"  Removed App Path: {exe}")


def clean_registered_applications():
    print("\n[11] RegisteredApplications (HKCU)")
    ra = r'Software\RegisteredApplications'
    for nm, data, _ in enum_values(HKCU, ra):
        if is_wps(nm) or is_wps(str(data)):
            del_value(HKCU, ra, nm)
            print(f"  Removed: {nm}")


def clean_muicache():
    print("\n[12] MUICache")
    for mp in [
        r'Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\MuiCache',
        r'Software\Microsoft\Windows\ShellNoRoam\MUICache',
    ]:
        cnt = 0
        for nm, _, _ in enum_values(HKCU, mp):
            if is_wps(nm):
                del_value(HKCU, mp, nm)
                cnt += 1
        if cnt:
            print(f"  Cleaned {cnt} MUICache entries from {mp.split(chr(92))[-1]}")


def clean_run_autostart():
    print("\n[13] HKCU Run / Startup")
    run_key = r'Software\Microsoft\Windows\CurrentVersion\Run'
    for nm, data, _ in enum_values(HKCU, run_key):
        if is_wps(nm) or is_wps(str(data)):
            del_value(HKCU, run_key, nm)
            print(f"  Removed Run: {nm}")


# ══════════════════════════════════════════════════════════
# 最终验证扫描
# ══════════════════════════════════════════════════════════
def final_scan() -> int:
    SKIP = {'MuiCache','MUICache','ShellNoRoam','ThumbCache','BagMRU','Bags','StreamMRU'}
    found = []

    def scan(path, depth=4):
        if depth == 0 or any(s in path for s in SKIP):
            return
        try:
            k = winreg.OpenKey(HKCU, path, 0, winreg.KEY_READ)
            i = 0
            while True:
                try:
                    nm, dv, _ = winreg.EnumValue(k, i)
                    i += 1
                    vs = str(dv) if not isinstance(dv, bytes) else ''
                    if WPS_KW.search(nm) or WPS_KW.search(vs):
                        found.append(f"VAL {path.split(chr(92))[-1]}[{nm[:30]}]")
                except OSError:
                    break
            i = 0
            while True:
                try:
                    sk = winreg.EnumKey(k, i)
                    i += 1
                    if WPS_KW.search(sk):
                        found.append(f"KEY ...\\{sk}")
                    else:
                        scan(path + '\\' + sk, depth - 1)
                except OSError:
                    break
            winreg.CloseKey(k)
        except Exception:
            pass

    for root in [
        r'Software\Classes',
        r'Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts',
        r'Software\Microsoft\Windows\CurrentVersion\App Paths',
        r'Software\RegisteredApplications',
        r'Software\Kingsoft',
        r'Software\Microsoft\Windows\CurrentVersion\ApplicationAssociationToasts',
    ]:
        scan(root)

    found = [x for x in found if not any(s in x for s in SKIP)]
    return found


# ══════════════════════════════════════════════════════════
# 主流程
# ══════════════════════════════════════════════════════════
def main():
    print("=" * 55)
    print("  WPS Office 注册表深度清理 - 阶段2")
    print("  HKCU 全面扫描和清理")
    print("=" * 55)

    clean_hkcu_software_kingsoft()
    clean_hkcu_classes_context_menus()
    clean_hkcu_classes_progids()
    clean_hkcu_classes_extensions()
    clean_hkcu_classes_clsid()
    clean_hkcu_classes_typelib_interface()
    clean_hkcu_classes_misc()
    clean_file_exts_userChoice()
    clean_association_toasts()
    clean_app_paths()
    clean_registered_applications()
    clean_muicache()
    clean_run_autostart()

    print(f"\n{'=' * 55}")
    print(f"  共清理: {cleaned_total} 条注册表条目")
    print("  正在进行最终验证扫描...")
    print("=" * 55)

    remaining = final_scan()
    if not remaining:
        print("\n  [完全干净] 未发现任何WPS残留！")
    else:
        print(f"\n  [仍有残留] {len(remaining)} 条，请检查：")
        for item in remaining[:30]:
            print(f"    {item}")
        if len(remaining) > 30:
            print(f"    ... 共 {len(remaining)} 条")

    # 重启 Explorer
    print("\n正在重启 Explorer...")
    subprocess.Popen(['taskkill', '/F', '/IM', 'explorer.exe'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    subprocess.Popen(['explorer.exe'])
    print("Explorer 已重启。")

    print("\n全部完成！建议重启电脑以彻底生效。")
    input("按 Enter 退出...")


if __name__ == '__main__':
    main()
