#!/usr/bin/env python3
"""每小时进来的欧洲标题，并进当天的数据包。无人值守：不答题、不联网、不用模型。

    python3 欧洲快讯.py --live api/v1/live.json --包 当天/daten.json --出 网页目录

--包 永远给当天出的那一份，不给上次并好的：每次从头并，那条线停了、撤下了哪条，这里跟着没有。
旁边放着当天的 记账.json 就自己用上：当天的人看过、决定不收的，不会从这里绕回来。
没有译文，三种语言都放原文标题，那条带 nur_original: true，页面据此写明原文是什么语言。

退出码 0：写好了。1：并进去过不了检查，已经放回当天那一份（不带每小时的标题）。2：参数或文件不对，什么都没写。
只靠标准库和同目录这几个文件，拿去公开仓也能跑：热度.py 归组.py 拼装.py 规矩.py 检查.py 来源.json 固定.json 字段.json 卡片.json 配图.json。
"""
import sys
sys.dont_write_bytecode = True
import argparse, json, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import 拼装 as P, 热度 as H, 检查


def lies(p):
    with open(p, encoding='utf-8') as d:
        return json.load(d)


def main(argv=None):
    p = argparse.ArgumentParser(description='把每小时进来的欧洲标题并进当天的数据包')
    p.add_argument('--live', required=True)
    p.add_argument('--包', required=True, help='当天那一份 daten.json')
    p.add_argument('--出', required=True, help='写到哪个目录')
    p.add_argument('--记账', help='不写就用和 daten.json 放在一起的那份')
    p.add_argument('--现在', help='不给就用 live.json 自己的时间')
    o = p.parse_args(argv)
    neben = pathlib.Path(o.记账 or pathlib.Path(o.包).parent / '记账.json')
    try:
        D, live = lies(o.包), lies(o.live)
        konto = lies(neben) if o.记账 or neben.exists() else None
        tag = P.ohne_live(D)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f'停：读不了，什么都没写。{type(e).__name__} {e}')
        return 2
    if not konto:
        print('提醒：没有当天的 记账.json，当天决定不收的那些可能会从这里绕回来。')
    try:
        neu, n, weg = P.mit_live(D, live, konto, H.zeit(o.现在) if o.现在 else None)
        schlecht = 检查.leicht(tag, neu, live)
    except Exception as e:                                                   # 那条线换了格式也不能让整个网站停在半路
        print(f'不过 | 并到一半出错：{type(e).__name__} {e}')
        schlecht = 1
    if schlecht:
        P.schreibe(o.出, tag)
        print(f'停：没并成，放回了当天那一份，不带每小时的标题。写到 {o.出}')
        return 1
    P.schreibe(o.出, neu)
    print(f"放进 {n} 条欧洲标题，欧洲现在一共 {neu['europa']['anzahl']} 条，「现在」是柏林时间 {neu['jetzt']['uhr']}。" + (f"没放的：{'；'.join(f'{w} {z} 条' for w, z in weg.items() if z)}。" if any(weg.values()) else '') + f'\n写到 {o.出}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
