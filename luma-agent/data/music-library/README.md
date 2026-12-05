# Luma 免费音频素材

曲库共 9 首。仓库附带 5 首完整音频，4 段 Apple/iTunes 官方试听（每段约 30 秒）可在本机运行 `python3 scripts/music_assets.py --download-missing` 获取（从仓库根目录执行）。现已接入 Luma 的音乐选择、默认播放与独立音乐反馈；曲库接口为 `/api/music/catalog`。

免费获取与开放使用授权分别记录。官方试听片段是选曲参考，不作为已获授权的公开背景配乐。

| 分类 | 曲目 | 版本 | 时长 | 本地文件 |
|---|---|---|---|---|
| 平静 | 月光 / Clair de lune — Claude Debussy / David O | 完整音频 | 6:22 | [calm-clair-de-lune.mp3](audio/calm-clair-de-lune.mp3) |
| 平静 | 梦幻曲 / Rêverie — Claude Debussy / Simone Renzi | 完整音频 | 5:12 | [MP3](audio/calm-reverie.mp3) · [M4A 播放版](audio/calm-reverie.m4a) |
| 平静 | 第一号吉姆诺佩迪 / Gymnopédie No. 1 — Erik Satie / Robin Alciatore | 完整音频 | 3:04 | [calm-gymnopedie-1.ogg](audio/calm-gymnopedie-1.ogg) |
| 兴奋／开心 | G大调弦乐小夜曲·第一乐章 / Eine kleine Nachtmusik: Allegro — W. A. Mozart / Advent Chamber Orchestra | 完整音频 | 5:55 | [happy-mozart-k525-allegro.ogg](audio/happy-mozart-k525-allegro.ogg) |
| 兴奋／开心 | 艺人 / The Entertainer — Scott Joplin / Kevin MacLeod | 完整音频 | 3:13 | [happy-the-entertainer.ogg](audio/happy-the-entertainer.ogg) |
| 兴奋／开心 | 第二圆舞曲 / The Second Waltz, Op. 99a — Dmitri Shostakovich / André Rieu & Johann Strauss Orchestra | 官方试听片段 | 0:30 | [happy-second-waltz-preview.m4a](audio/happy-second-waltz-preview.m4a) |
| 愤怒 | Twilight of the Thunder God — Amon Amarth | 官方试听片段 | 0:30 | [angry-thunder-god-preview.m4a](audio/angry-thunder-god-preview.m4a) |
| 愤怒 | Stranded — Gojira | 官方试听片段 | 0:30 | [angry-stranded-preview.m4a](audio/angry-stranded-preview.m4a) |
| 愤怒 | Fuel (Live) — Metallica | 官方试听片段 | 0:30 | [angry-fuel-live-preview.m4a](audio/angry-fuel-live-preview.m4a) |

## 来源与署名

### 月光 / Clair de lune

来源：https://davidomusic.net/clairdelune

Performer explicitly permits use, editing and broadcast without restriction.

Clair de lune by Claude Debussy, performed by David O. Source: https://davidomusic.net/clairdelune

### 梦幻曲 / Rêverie

已补齐 MP3 的 ID3 文件头，解码后的音频采样与下载原文件一致。另提供 M4A/AAC 播放版。

来源：https://orangefreesounds.com/reverie-debussy/

CC BY-NC 3.0; attribution and non-commercial use required.

Rêverie by Claude Debussy, performed by Simone Renzi. Source: https://orangefreesounds.com/reverie-debussy/ — CC BY-NC 3.0 https://creativecommons.org/licenses/by-nc/3.0/

### 第一号吉姆诺佩迪 / Gymnopédie No. 1

来源：https://commons.wikimedia.org/wiki/File:Erik_Satie_-_gymnopedies_-_la_1_ere._lent_et_douloureux.ogg

Recording released to public domain by Robin Alciatore; source requests Musopen attribution.

Gymnopédie No. 1 by Erik Satie, performed by Robin Alciatore. Musopen / Wikimedia Commons. Public domain.

### G大调弦乐小夜曲·第一乐章

Mozart: Eine kleine Nachtmusik, K.525, I. Allegro. Performed by Advent Chamber Orchestra, 2005/2006. Al Goldstein Collection / Wikimedia Commons.

来源：https://commons.wikimedia.org/wiki/File:Mozart_-_Eine_kleine_Nachtmusik_-_1._Allegro.ogg

CC BY-SA 2.0：https://creativecommons.org/licenses/by-sa/2.0/ 。完整 OGG 原样保存，未修改录音；试听片段仅截取并转码，沿用该许可。

### 艺人 / The Entertainer

Scott Joplin composition, performed by Kevin MacLeod (incompetech.com), ISRC USUAN1900059.

来源：https://commons.wikimedia.org/wiki/File:The_Entertainer_by_Kevin_MacLeod.ogg

CC BY 4.0：https://creativecommons.org/licenses/by/4.0/ 。完整 OGG 原样保存；试听片段仅截取并转码。

### 第二圆舞曲 / The Second Waltz, Op. 99a

来源：https://music.apple.com/us/album/the-second-waltz-op-99a/1776351591?i=1776351597

Official Apple/iTunes promotional preview, not an open-license background track. Reference audition only; no redistribution grant established.

The Second Waltz, Op. 99a — André Rieu & Johann Strauss Orchestra. Official Apple/iTunes preview.

### Twilight of the Thunder God

来源：https://music.apple.com/us/album/twilight-of-the-thunder-god/288236836?i=288236837

Official Apple/iTunes promotional preview, not an open-license background track. Reference audition only; no redistribution grant established.

Twilight of the Thunder God — Amon Amarth. Official Apple/iTunes preview.

### Stranded

来源：https://music.apple.com/us/album/stranded/1104432592?i=1104432807

Official Apple/iTunes promotional preview, not an open-license background track. Reference audition only; no redistribution grant established.

Stranded — Gojira. Official Apple/iTunes preview.

### Fuel (Live)

来源：https://music.apple.com/us/album/fuel-live/679166887?i=679167183

Official Apple/iTunes promotional preview, not an open-license background track. Reference audition only; no redistribution grant established.

Fuel (Live) — Metallica, Metallica Through the Never. Official Apple/iTunes preview.

## 文件校验

catalog.json 包含分类、音频类型、实测时长、来源、SHA-256 与使用条件。verification.json 记录完整解码与文件哈希检查结果。
