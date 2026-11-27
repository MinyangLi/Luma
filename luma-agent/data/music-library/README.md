# Luma 免费音频素材

原本地曲库共 9 首：5 首完整音频、4 段 Apple/iTunes 官方免费试听（每段约 30 秒）。公开仓库只附带下列三首平静类音频；其余六首保留来源和元数据，可按根目录 README 在本机补齐，不作为公开文件再分发。现已接入 Luma 的音乐选择、默认播放与独立音乐反馈；曲库接口为 `/api/music/catalog`。

免费获取与开放使用授权分别记录。官方试听片段是选曲参考，不作为已获授权的公开背景配乐；NCS 音源按其具体使用政策使用。

| 分类 | 曲目 | 版本 | 时长 | 本地文件 |
|---|---|---|---|---|
| 平静 | 月光 / Clair de lune — Claude Debussy / David O | 完整音频 | 6:22 | [calm-clair-de-lune.mp3](audio/calm-clair-de-lune.mp3) |
| 平静 | 梦幻曲 / Rêverie — Claude Debussy / Simone Renzi | 完整音频 | 5:12 | [MP3](audio/calm-reverie.mp3) · [M4A 播放版](audio/calm-reverie.m4a) |
| 平静 | 第一号吉姆诺佩迪 / Gymnopédie No. 1 — Erik Satie / Robin Alciatore | 完整音频 | 3:04 | [calm-gymnopedie-1.ogg](audio/calm-gymnopedie-1.ogg) |
| 兴奋／开心 | Sky High — Elektronomia | 完整音频 | 3:56 | [happy-sky-high.mp3](audio/happy-sky-high.mp3) |
| 兴奋／开心 | Invincible — DEAF KEV | 完整音频 | 4:40 | [happy-invincible.mp3](audio/happy-invincible.mp3) |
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

已补齐 MP3 的 ID3 文件头，解码后的音频采样与下载原文件一致。另提供 M4A/AAC 播放版；原下载备份未放入公开仓库。

来源：https://orangefreesounds.com/reverie-debussy/

CC BY-NC 3.0; attribution and non-commercial use required.

Rêverie by Claude Debussy, performed by Simone Renzi. Source: https://orangefreesounds.com/reverie-debussy/ — CC BY-NC 3.0 https://creativecommons.org/licenses/by-nc/3.0/

### 第一号吉姆诺佩迪 / Gymnopédie No. 1

来源：https://commons.wikimedia.org/wiki/File:Erik_Satie_-_gymnopedies_-_la_1_ere._lent_et_douloureux.ogg

Recording released to public domain by Robin Alciatore; source requests Musopen attribution.

Gymnopédie No. 1 by Erik Satie, performed by Robin Alciatore. Musopen / Wikimedia Commons. Public domain.

### Sky High

来源：https://ncs.io/skyhigh

NCS usage policy, https://ncs.io/usage-policy ; free download is not unrestricted redistribution.

Song: Elektronomia - Sky High [NCS Release]
Music provided by NoCopyrightSounds
Free Download/Stream: https://ncs.io/skyhigh

### Invincible

来源：https://ncs.io/invincible

NCS usage policy, https://ncs.io/usage-policy ; free download is not unrestricted redistribution.

Song: DEAF KEV - Invincible [NCS Release]
Music provided by NoCopyrightSounds
Free Download/Stream: https://ncs.io/invincible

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
