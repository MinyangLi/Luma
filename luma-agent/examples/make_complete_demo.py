"""Edit a 110-second film from source videos and actual Luma renderer captures."""
import argparse
import json
import math
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/complete-demo"
ASSETS = OUT / "assets"
W, H, FPS = 1920, 1080, 30
BG, INK, MUTED, GREEN = "#F5F5EE", "#223B36", "#718078", "#2B4D3F"
FONT = ROOT / "web/v3/assets/NotoSansSC.ttf"
DATA = json.loads((ROOT / "results/candid-demo/results.json").read_text())
FEEDBACK = json.loads((OUT / "feedback-run.json").read_text())
SPECS = [
    {"id": "happy", "title": "开心", "subtitle": "享受收到好消息的这一刻", "music": "莫扎特 · 弦乐小夜曲", "track": "happy-mozart-k525-allegro"},
    {"id": "sad", "title": "悲伤", "subtitle": "给自己留一会儿独处的空间", "music": "萨蒂 · 第一号吉姆诺佩迪", "track": "calm-gymnopedie-1"},
    {"id": "angry", "title": "愤怒", "subtitle": "先停下来，离开电脑一会儿", "music": "萨蒂 · 第一号吉姆诺佩迪", "track": "calm-gymnopedie-1"},
]
for spec in SPECS:
    spec["record"] = next(c for c in DATA["cases"] if c["case"]["id"] == spec["id"])
    spec["video"] = ROOT / spec["record"]["case"]["video"].lstrip("/")


def run(args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)


@lru_cache(maxsize=32)
def font(size):
    f = ImageFont.truetype(str(FONT), size)
    f.set_variation_by_axes([460])
    return f


def txt(draw, xy, text, size=28, color=INK):
    draw.text(xy, text, font=font(size), fill=color, anchor="lt")


def center(draw, box, text, size=28, color=INK):
    x, y, w, h = box
    draw.text((x+w/2, y+h/2), text, font=font(size), fill=color, anchor="mm")


def paragraph(draw, xy, text, width, size=26, leading=40, color=INK):
    line, y = "", xy[1]
    for char in text:
        if draw.textlength(line+char, font=font(size)) > width and char not in "，。、；：！？）”":
            txt(draw, (xy[0], y), line, size, color)
            line, y = "", y+leading
        line += char
    if line:
        txt(draw, (xy[0], y), line, size, color)
    return y+leading


def rounded_paste(page, image, xy, size, radius=20):
    # No image tinting: scene colours are the actual Three.js captures.
    fitted = ImageOps.fit(image.convert("RGB"), size, method=Image.Resampling.LANCZOS)
    mask = Image.new("L", size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0]-1, size[1]-1), radius, fill=255)
    page.paste(fitted, xy, mask)


def shell(index=0, chapter="三种感受，同一间房"):
    page = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(page)
    txt(d, (48, 38), "栖光", 43)
    txt(d, (160, 51), "LUMA", 26, MUTED)
    txt(d, (592, 40), "让空间回应此刻的你", 36)
    txt(d, (592, 99), "视频 + 自由表达 → 灯光与音乐 → 反馈 → 下一次更合适", 22, MUTED)
    txt(d, (1652, 53), "DEMO / 01", 23, MUTED)
    d.line((48, 135, 1872, 135), fill="#DCE1D6", width=2)
    txt(d, (48, 159), chapter, 23, MUTED)
    for i, spec in enumerate(SPECS):
        x = 592+i*206
        selected = i == index
        d.rounded_rectangle((x, 150, x+184, 191), 21, fill=GREEN if selected else "#E7EBE1")
        center(d, (x, 150, 184, 41), spec["title"], 23, "#FFFFFF" if selected else MUTED)
    return page


def layout(spec, view="overview", phase="reference", repeat=False, manual=False, feedback_quote=False):
    index = SPECS.index(spec)
    chapter = "04 / 反馈，让下一次更合适" if repeat or manual or feedback_quote else f"0{index+1} / {spec['subtitle']}"
    page = shell(index, chapter)
    d = ImageDraw.Draw(page)
    d.rounded_rectangle((48, 214, 552, 920), 20, fill="#FFFEF8", outline="#DCE1D6", width=2)
    txt(d, (72, 238), "演示反馈" if feedback_quote or manual else spec["title"], 32)
    if repeat:
        txt(d, (362, 248), "相同视频与文字", 18, MUTED)
    elif manual or feedback_quote:
        txt(d, (370, 248), "示例用户操作", 18, MUTED)
    else:
        txt(d, (370, 248), "真人视频输入", 18, MUTED)
    rounded_paste(page, Image.open(ASSETS/(spec["id"]+"-face.jpg")), (66, 294), (468, 264), 10)
    d = ImageDraw.Draw(page)
    txt(d, (72, 575), "演示反馈" if feedback_quote or manual else "此刻的表达", 20, MUTED)
    quote = FEEDBACK["feedback_text"] if feedback_quote or manual else spec["record"]["case"]["expression"]
    paragraph(d, (72, 619), "“"+quote+"”", 450, size=24, leading=37)
    if manual:
        txt(d, (72, 853), "✓ 保留当前效果 · 5 分", 24, GREEN)
    elif feedback_quote:
        txt(d, (72, 853), "这一次，想换一种回应。", 22, MUTED)
    else:
        note = "相同输入，带上这次演示反馈" if repeat else "首轮生成 · 无个人反馈"
        txt(d, (72, 858), note, 21, MUTED)

    result = phase == "result"
    image_id = "feedback-manual" if manual else "feedback-result" if repeat and result else spec["id"] if result else "reference"
    if feedback_quote:
        image_id = "angry"
    light = FEEDBACK["manually_retained_light"] if manual else FEEDBACK["decision"]["target"] if repeat and result else spec["record"]["actual_light"] if result or feedback_quote else DATA["reference"]
    rounded_paste(page, Image.open(ASSETS/f"{view}-{image_id}.png"), (592, 214), (1280, 720), 20)
    d = ImageDraw.Draw(page)
    label = "手动修正 · 已保留" if manual else "首轮结果 · 等待反馈" if feedback_quote else "反馈后 · Result" if repeat and result else "Result · 调整后" if result else "Reference · 调整前"
    d.rounded_rectangle((616, 238, 1060, 291), 27, fill=GREEN)
    center(d, (616, 238, 444, 53), label, 24, "#F5F5EE")
    d.rounded_rectangle((1584, 238, 1848, 291), 27, fill="#223635")
    center(d, (1584, 238, 264, 53), "远景 · 全屋" if view == "overview" else "近景 · 沙发与灯光", 22, "#E4EADC")
    d.rounded_rectangle((616, 854, 1848, 910), 13, fill="#132522")
    txt(d, (641, 869), f"亮度  {light['brightness']}%", 23, "#F2F4E8")
    txt(d, (873, 869), f"色温  {light['temperature']} K", 23, "#F2F4E8")
    d.ellipse((1150, 873, 1170, 893), fill=light["color"])
    txt(d, (1187, 869), light["color"], 23, "#F2F4E8")
    music = "重金属 · Thunder God（试听）" if manual or repeat and result else spec["music"] if result or feedback_quote else "生成后自动配乐"
    txt(d, (1402, 873), music, 17, "#E0E8D5")
    if manual:
        primary, secondary, note = "已保留这个效果", "已选择重金属", "记住这次实际选择"
    elif feedback_quote:
        primary, secondary, note = "提出反馈", "手动微调", "灯光与音乐都可以纠正"
    elif result:
        primary, secondary = "已显示 Result", "切回 Reference"
        note = "已检索演示记忆" if repeat else "灯光 + 音乐，已应用"
    elif phase == "input":
        primary, secondary, note = "视频 + 表达", "分析当前输入", "同一 Reference 起点"
    else:
        primary, secondary = "再次生成 →" if repeat else "一键生成 →", "保持 Reference"
        note = "相同输入 · 带上反馈记忆" if repeat else "同一镜头，直接看见改变"
    d.rounded_rectangle((592, 956, 974, 1022), 12, fill="#869789" if result else GREEN)
    center(d, (592, 956, 382, 66), primary, 27, "#FFFFFF")
    d.rounded_rectangle((998, 956, 1338, 1022), 12, outline="#BBC9B5", width=2)
    center(d, (998, 956, 340, 66), secondary, 25, MUTED if not result else INK)
    txt(d, (1385, 976), note, 23, MUTED)
    txt(d, (48, 979), "视频 → 表达 → 场景 → 反馈", 23, MUTED)
    txt(d, (592, 1045), "真实运行结果剪辑 · 等待时间已压缩 · 前后画面直接切换", 18, MUTED)
    name = f"{spec['id']}-{view}-{phase}"+("-repeat" if repeat else "-manual" if manual else "-feedback" if feedback_quote else "")
    path = ASSETS/(name+".png")
    page.save(path)
    return path


def title_pages():
    intro = Image.new("RGB", (W, H), "#10231F")
    d = ImageDraw.Draw(intro)
    txt(d, (80, 80), "栖光  LUMA", 46, "#F3F4E7")
    txt(d, (80, 273), "让空间", 76, "#F3F4E7")
    txt(d, (80, 382), "回应此刻的你。", 65, "#F3F4E7")
    txt(d, (85, 557), "三种感受 · 一间房", 31, "#CBD6BF")
    txt(d, (85, 621), "灯光、音乐，也能听懂反馈。", 28, "#CBD6BF")
    rounded_paste(intro, Image.open(ASSETS/"overview-reference.png"), (738, 203), (1120, 630), 24)
    d = ImageDraw.Draw(intro)
    txt(d, (85, 970), "110 秒完整演示 / 视频输入 → 环境生成 → 反馈记忆", 24, "#B5C7AE")
    intro.save(ASSETS/"intro.png")

    memory = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(memory)
    txt(d, (70, 65), "栖光  LUMA", 40)
    txt(d, (70, 181), "记住这次选择，下次用得上。", 59)
    txt(d, (73, 280), "RAG / 演示反馈记忆", 26, MUTED)
    columns = [
        ("01", "用户修正", ["暖暗光 → 更亮、更冷", "安抚型钢琴 → 重金属"]),
        ("02", "保存实际选择", ["80% · 5500 K · 冷蓝", "保留效果，评分 5 分"]),
        ("03", "再次生成时检索", ["同一视频、同一段表达", "结合刚刚的灯光与音乐反馈"]),
    ]
    for i, (n, title, lines) in enumerate(columns):
        x = 70+i*610
        d.rounded_rectangle((x, 393, x+566, 804), 23, fill="#FFFEF8", outline="#DCE1D6", width=2)
        txt(d, (x+32, 431), n, 24, MUTED)
        txt(d, (x+32, 494), title, 37)
        for j, line in enumerate(lines):
            txt(d, (x+32, 606+j*58), line, 25, MUTED)
    txt(d, (73, 916), "以下继续使用相同输入与初始 Reference，观察反馈后的结果。", 29)
    txt(d, (73, 1001), "演示反馈在独立记忆库中运行；正式用户记忆保持清空。", 23, MUTED)
    memory.save(ASSETS/"memory.png")

    recap = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(recap)
    txt(d, (64, 73), "空间回应感受，也回应你的选择。", 54)
    for i, spec in enumerate(SPECS):
        x = 64+i*608
        key = "feedback-result" if spec["id"] == "angry" else spec["id"]
        rounded_paste(recap, Image.open(ASSETS/f"overview-{key}.png"), (x, 247), (576, 324), 18)
        d = ImageDraw.Draw(recap)
        txt(d, (x, 629), spec["title"]+(" · 反馈后" if i == 2 else ""), 34)
        lines = ["暖亮空间 + 明快弦乐", "柔和暖光 + 安静钢琴", "明亮冷光 + 重型音乐"]
        txt(d, (x, 701), lines[i], 28, MUTED)
    center(d, (0, 861, W, 60), "你可以继续调整。Luma 会记住这次反馈。", 34)
    recap.save(ASSETS/"recap.png")

    credit = Image.new("RGB", (W, H), "#10231F")
    d = ImageDraw.Draw(credit)
    center(d, (0, 127, W, 100), "栖光  LUMA", 68, "#F2F3E7")
    center(d, (0, 272, W, 65), "视频感知 · 灯光与音乐 · 反馈记忆", 34, "#CAD6BE")
    center(d, (0, 441, W, 50), "视频素材 / Pexels：fatiha maarouf · Gustavo Fring · james", 25, "#B4C5AD")
    center(d, (0, 519, W, 50), "Mozart / Advent Chamber Orchestra · CC BY-SA 2.0", 25, "#B4C5AD")
    center(d, (0, 587, W, 50), "Satie / Robin Alciatore · Musopen · Public Domain", 25, "#B4C5AD")
    center(d, (0, 655, W, 50), "Amon Amarth / Twilight of the Thunder God · 官方试听片段", 25, "#B4C5AD")
    center(d, (0, 820, W, 50), "基于真实模型输出与实际 Three.js 渲染剪辑；反馈情节为明确标注的演示。", 23, "#B4C5AD")
    credit.save(ASSETS/"credits.png")


def prepare():
    for spec in SPECS:
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", "5.7", "-i", str(spec["video"]),
             "-frames:v", "1", "-vf", "scale=468:264:force_original_aspect_ratio=decrease,pad=468:264:(ow-iw)/2:(oh-ih)/2", str(ASSETS/(spec["id"]+"-face.jpg"))])
    cursor = Image.new("RGBA", (56, 68))
    d = ImageDraw.Draw(cursor)
    d.polygon([(3, 3), (3, 52), (16, 40), (27, 64), (37, 59), (26, 36), (45, 35)], fill="white", outline="#152D24", width=3)
    cursor.save(ASSETS/"cursor.png")
    title_pages()
    timeline = []
    def add(name, duration, image, **kwargs):
        start = sum(x["duration"] for x in timeline)
        timeline.append(dict(name=name, start=start, duration=duration, image=str(image), **kwargs))
    add("intro", 4, ASSETS/"intro.png")
    for spec in SPECS:
        key = spec["id"]
        add(key+"-input", 6, layout(spec, phase="input"), video=str(spec["video"]))
        add(key+"-reference", 3, layout(spec), cursor=True)
        add(key+"-far-result", 5, layout(spec, phase="result"))
        add(key+"-near-reference", 2, layout(spec, view="immersive"), cursor=True)
        add(key+"-near-result", 4, layout(spec, view="immersive", phase="result"))
    angry = SPECS[-1]
    add("feedback", 6, layout(angry, phase="result", feedback_quote=True))
    add("manual-far", 4, layout(angry, phase="result", manual=True))
    add("manual-near", 3, layout(angry, view="immersive", phase="result", manual=True))
    add("memory", 5, ASSETS/"memory.png")
    add("repeat-input", 6, layout(angry, phase="input", repeat=True), video=str(angry["video"]))
    add("repeat-reference", 3, layout(angry, repeat=True), cursor=True)
    add("repeat-far-result", 6, layout(angry, phase="result", repeat=True))
    add("repeat-near-reference", 2, layout(angry, view="immersive", repeat=True), cursor=True)
    add("repeat-near-result", 5, layout(angry, view="immersive", phase="result", repeat=True))
    add("recap", 3, ASSETS/"recap.png")
    add("credits", 3, ASSETS/"credits.png")
    assert sum(x["duration"] for x in timeline) == 110
    (OUT/"timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2)+"\n")
    return timeline


def render_segment(segment):
    duration = segment["duration"]
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-filter_complex_threads", "2",
           "-loop", "1", "-framerate", "30", "-i", segment["image"]]
    filters = None
    if segment.get("video"):
        cmd += ["-i", segment["video"]]
        filters = "[1:v]scale=468:264:force_original_aspect_ratio=decrease,pad=468:264:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30[face];[0:v][face]overlay=66:294:shortest=1,format=yuv420p[out]"
    elif segment.get("cursor"):
        cmd += ["-loop", "1", "-framerate", "30", "-i", str(ASSETS/"cursor.png")]
        progress = f"min(1,max(0,(t-{duration-1})/.9))"
        filters = f"[0:v][1:v]overlay=x='1200-410*{progress}':y='1040-80*{progress}':enable='gte(t,{duration-1})',format=yuv420p[out]"
    if filters:
        cmd += ["-filter_complex", filters, "-map", "[out]"]
    else:
        cmd += ["-map", "0:v"]
    dest = OUT/"segments"/(segment["name"]+".mp4")
    dest.parent.mkdir(exist_ok=True)
    cmd += ["-an", "-t", str(duration), "-r", "30", "-c:v", "libx264", "-preset", "fast", "-crf", "19",
            "-pix_fmt", "yuv420p", "-threads", "4", "-movflags", "+faststart", str(dest)]
    run(cmd)


def soundtrack():
    library = {t["id"]: t for t in json.loads((ROOT/"data/music-library/catalog.json").read_text())["tracks"]}
    paths = [ROOT/"data/music-library"/library[k]["file"] for k in
             ["happy-mozart-k525-allegro", "calm-gymnopedie-1", "angry-thunder-god-preview"]]
    # Editorial timing only: the application and Agent have no loudness parameter.
    placements = [(0, 0, 11, 13), (1, 0, 11, 33), (1, 0, 11, 53), (2, 0, 7, 70), (2, 7, 16, 91)]
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    for p in paths:
        cmd += ["-i", str(p)]
    filters = ["[1:a]asplit=2[s1][s2]", "[2:a]asplit=2[m1][m2]"]
    sources = ["0:a", "s1", "s2", "m1", "m2"]
    for i, ((_, offset, duration, start), src) in enumerate(zip(placements, sources)):
        filters.append(f"[{src}]atrim=start={offset}:duration={duration},asetpts=PTS-STARTPTS,aresample=48000,afade=t=in:d=0.08,afade=t=out:st={duration-.15}:d=0.15,adelay={start*1000}:all=1[a{i}]")
    rate = 48000
    clicks = np.zeros(110*rate, dtype=np.float32)
    for moment in (13, 20, 33, 40, 53, 60, 70, 91, 99):
        t = np.arange(int(.045*rate))/rate
        tone = .065*np.sin(2*math.pi*1500*t)*np.exp(-t*115)
        clicks[int(moment*rate):int(moment*rate)+len(t)] += tone
    with wave.open(str(ASSETS/"clicks.wav"), "wb") as f:
        f.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        f.writeframes((clicks*32767).astype("<i2").tobytes())
    cmd += ["-i", str(ASSETS/"clicks.wav")]
    filters.append("[a0][a1][a2][a3][a4][3:a]amix=inputs=6:duration=longest:normalize=0,apad,atrim=duration=110[out]")
    cmd += ["-filter_complex", ";".join(filters), "-map", "[out]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", str(OUT/"soundtrack.m4a")]
    run(cmd)


def credits():
    library = json.loads((ROOT/"data/music-library/catalog.json").read_text())["tracks"]
    selected = {"happy-mozart-k525-allegro", "calm-gymnopedie-1", "angry-thunder-god-preview"}
    lines = ["# Luma complete demo", "", "Edited from actual model outputs and unretouched Three.js scene renders.",
             "The feedback sequence is a scripted demonstration run in an isolated temporary memory store.",
             "The formal application memory is not used or modified by this film run.", "", "## Footage", ""]
    sources = json.loads((ROOT/"results/new-demo-inputs/sad-angry-candid-sources.json").read_text())
    sources += [json.loads((ROOT/"results/new-demo-inputs/happy-candid-laptop-source.json").read_text())]
    for item in sources:
        lines.append(f"- {item['creator']} / Pexels: {item['source']}. Six-second excerpt, original framing and speed; no source audio.")
    lines += ["", "## Music", ""]
    for track in library:
        if track["id"] in selected:
            lines += [f"- {track['credit']}", f"  Source: {track['source']}", f"  Rights: {track['rights']}"]
    lines += ["", "Mozart recording excerpt is trimmed and transcoded for the edit; attribution and CC BY-SA 2.0 apply.",
              "Amon Amarth is an official promotional preview excerpt, for this local demo audition; no open-license redistribution grant is asserted.",
              "Happy-case soundtrack follows the user's requested replacement; the original model's removed EDM choice is not represented as a new model decision."]
    (OUT/"CREDITS.md").write_text("\n".join(lines)+"\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--assets-only", action="store_true")
    parser.add_argument("--assemble-only", action="store_true")
    args = parser.parse_args()
    timeline = json.loads((OUT/"timeline.json").read_text()) if args.assemble_only else prepare()
    credits()
    print("Prepared 110-second timeline and layouts.", flush=True)
    if args.assets_only:
        return
    if not args.assemble_only:
        for i, segment in enumerate(timeline):
            render_segment(segment)
            print(f"{i+1}/{len(timeline)} {segment['name']} rendered", flush=True)
    soundtrack()
    segments = OUT/"segments.txt"
    segments.write_text("".join("file 'segments/"+x["name"]+".mp4'\n" for x in timeline))
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(segments),
         "-i", str(OUT/"soundtrack.m4a"), "-map", "0:v", "-map", "1:a", "-c", "copy", "-t", "110",
         "-movflags", "+faststart", str(OUT/"Luma-complete-demo.mp4")])
    manifest = {"duration_seconds": 110, "resolution": [W, H], "fps": FPS, "hard_cuts_only": True,
                "reference": DATA["reference"], "feedback_is_scripted_demonstration": True,
                "formal_memory_modified": False, "feedback_run": "feedback-run.json", "timeline": timeline}
    (OUT/"film-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n")
    print("Finished: "+str(OUT/"Luma-complete-demo.mp4"), flush=True)


if __name__ == "__main__":
    main()
