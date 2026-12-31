"""Daily metadata-only inventory for a Windows PC. No cleanup commands."""
from pathlib import Path
from datetime import datetime
import os, stat, time, shutil

GB=1024**3
ROOT=Path("C:/")
HOME=Path.home()
WARN=30
BLOCK=0x400|0x1000|0x40000|0x400000

def safe(p):
    for x in [*reversed(p.parents),p]:
        try:
            info=x.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0)&BLOCK:
                return False
        except FileNotFoundError:
            return True
        except OSError:
            return False
    return True

def walk(p,until):
    size=count=skip=errors=0
    stack=[p]
    while stack:
        if time.monotonic()>=until:break
        try:
            with os.scandir(stack.pop()) as items:
                for e in items:
                    try:
                        info=e.stat(follow_symlinks=False)
                        if stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0)&BLOCK:
                            skip+=1
                        elif stat.S_ISDIR(info.st_mode):stack.append(e.path)
                        elif stat.S_ISREG(info.st_mode):size+=info.st_size;count+=1
                    except OSError:errors+=1
        except OSError:errors+=1
    return dict(bytes=size,files=count,skipped=skip,errors=errors,partial=bool(stack))

def browser_paths(name, root, missing):
    if not safe(root) or not root.is_dir():
        missing.append(str(root))
        return {}
    try:
        profiles = sorted(root.iterdir())
    except OSError as error:
        missing.append(f"{root}（{error}）")
        return {}
    paths = {}
    profile_caches = {
        "Cache": "网页缓存",
        "Code Cache": "代码缓存",
        "GPUCache": "GPU 缓存",
        "DawnGraphiteCache": "图形缓存",
        "DawnWebGPUCache": "WebGPU 缓存",
        "Media Cache": "媒体缓存",
        "Service Worker/CacheStorage": "网站离线数据（先保留）",
    }
    for profile in profiles:
        is_profile = profile.name in {"Default", "Guest Profile", "System Profile"}
        if not is_profile and not profile.name.startswith("Profile "):
            continue
        if not safe(profile):
            missing.append(str(profile))
            continue
        if not profile.is_dir():
            continue
        for folder, label in profile_caches.items():
            path = profile / folder
            if not safe(path):
                missing.append(str(path))
            elif path.is_dir():
                paths[f"{name} {profile.name} {label}"] = path
    for folder in ("ShaderCache", "GrShaderCache", "GraphiteDawnCache", "GPUPersistentCache"):
        path = root / folder
        if not safe(path):
            missing.append(str(path))
        elif path.is_dir():
            paths[f"{name} 公共图形缓存 {folder}"] = path
    return paths

def advice(k):
    if k in ('系统临时','用户临时'):return '到系统存储查看临时文件，先核对下载项。'
    if k=='下载':return '把仍要使用的素材归入相应项目，先核对备份。'
    if k in ('Codex','Claude Code','WorkBuddy'):return '含会话、配置和项目资料，先核对项目输出位置，保留整个配置目录。'
    if k=='剪映缓存':return '打开剪映的缓存管理，先区分草稿、原片和预览。'
    if k=='模型与工具缓存':return '先查哪些模型仍在使用，检查软件提供的存储位置设置。'
    return '在对应应用中查看存储占用，勿整目录删除。'

def main():
    if os.name!="nt":raise SystemExit("仅用于 Windows")
    now=datetime.now().astimezone()
    zones={}
    local=HOME/'AppData/Local'
    roaming=HOME/'AppData/Roaming'
    jianying=local/'JianyingPro/User Data'
    feishu=roaming/'LarkShell'
    paths={'用户临时':local/'Temp','系统临时':ROOT/'Windows/Temp','下载':HOME/'Downloads',
           'Codex':HOME/'.codex','Claude Code':HOME/'.claude','WorkBuddy':HOME/'.workbuddy',
           '模型与工具缓存':HOME/'.cache',
           '剪映缓存':jianying/'Cache','剪映日志':jianying/'Log','剪映引擎日志':jianying/'VELog',
           '飞书 SDK 存储（先保留）':feishu/'sdk_storage','飞书 AI 数据（先保留）':feishu/'aha',
           '钉钉更新器目录':roaming/'DingTalkUpdater',
           '钉盘升级目录':roaming/'DingTalk/DingpanSyncUpgrade',
           '微信 radium（先保留）':roaming/'Tencent/WeChat/radium',
           '新版微信 radium（先保留）':roaming/'Tencent/xwechat/radium',
           'Python 包缓存':local/'pip/Cache','npm 下载缓存':local/'npm-cache/_cacache'}
    limit=time.monotonic()+180
    missing=[]
    paths.update(browser_paths('Chrome', local/'Google/Chrome/User Data', missing))
    paths.update(browser_paths('Edge', local/'Microsoft/Edge/User Data', missing))
    for tag,path in paths.items():
        if path.drive.upper()!='C:' or not safe(path) or not path.is_dir():
            missing.append(f"{tag}（{path}）");continue
        zones[tag]=walk(path,min(limit,time.monotonic()+45))
    u=shutil.disk_usage(ROOT)
    free=u.free/GB
    warn=[]
    if free<WARN:warn.append(f"可用空间低于自设提醒线 {WARN} GB")
    date=now.strftime('%Y-%m-%d %H:%M')
    msg=[f"# C 盘空间巡检 · {date}",'',f"可用 {free:.2f} GB / 总计 {u.total/GB:.2f} GB。",'',
        '；'.join(warn) if warn else '未触及空间提醒线。','',
        '| 检查范围 | 文件大小 GB | 跳过链接等 | 读取失败 | 状态 | 目录 |','|---|---:|---:|---:|---|---|']
    ranking=sorted(zones,key=lambda k:zones[k]['bytes'],reverse=True)
    for k in ranking:
        z=zones[k]
        msg.append(f"| {k} | {z['bytes']/GB:.2f} | {z['skipped']} | {z['errors']} | {'超时，部分' if z['partial'] else '已遍历'} | {paths[k]} |")
    msg+=['','## 优先排查','']
    for k in ranking[:3]:msg.append(f"- {k}（{zones[k]['bytes']/GB:.2f} GB）　{advice(k)}")
    msg+=['','默认路径未找到、已重定向或不可访问的项目：'+('、'.join(missing) or '无')+'。',
          '只读检查。GB 按 1024³ 字节计算。全盘余量来自系统；表内仅统计指定目录可见文件逻辑大小，差值仅供参考，并非可释放容量。跳过链接、脱机占位及无权限项。没有读取业务文件正文，没有删除或移动任何资料。']
    print('\n'.join(msg))
    if not zones or all(z["partial"] or z['files']==0 for z in zones.values()):raise SystemExit("目录扫描未完成，查看范围与权限。")

if __name__=="__main__":main()
