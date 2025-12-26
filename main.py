import os
import requests
import whisper
import yt_dlp
import ssl
import time
import json  # 引入 json 库以便格式化打印

# 忽略 SSL 验证
ssl._create_default_https_context = ssl._create_unverified_context

# --- 1. 配置区域 ---
# 请务必确保这里的 App ID 和 Secret 正确，且飞书表格列名与代码完全一致
FEISHU_APP_ID = "cli_a9c112d9b63adcd3"
FEISHU_APP_SECRET = "coNdcNMFyaL7BtJQVDGfbdQihBn4uyoB"
BITABLE_APP_ID = "McjBbZkzmaZ8uOsaLDhcYwDknvd"
TABLE_HOT_SPOTS = "tbluKjjYkPbdQWKx"  # 第一个表：热点视频表
TABLE_PROCESSING = "tblXjYrr4FpmpAMD"  # 第二个表：文案处理表

DEEPSEEK_API_KEY = "sk-6aa11f344f134ba48611660188757a0d"
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"

NBA_KEYWORDS = [
    "NBA latest news analysis",
    "2026 NBA Mock Draft Breakdown",
    "NBA game breakdown",
    "NBA tactical analysis",
    "NBA advanced stats explained",
    "NBA playoff race analysis",
    "NBA power rankings analysis",
    "NBA young players breakout",
    "NBA team rebuild analysis",
    "Lakers postgame analysis",
    "Warriors latest team news",
    "Rockets latest team news",
    "Celtics tactical breakdown",
    "Heat defensive analysis",
    "Nuggets offensive system breakdown",
    "Thunder young core analysis",
    "Spurs rebuild strategy analysis",
    "Stephen Curry shooting analysis",
    "LeBron James game breakdown",
    "Luka Doncic offensive analysis",
    "Shai Gilgeous-Alexander breakout season",
    "Victor Wembanyama rookie analysis",
    "Jayson Tatum playoff performance",
    "Anthony Edwards two way impact",
    "NBA trade rumors analysis",
    "NBA trade deadline winners and losers",
    "NBA blockbuster trade breakdown",
    "NBA salary cap impact analysis",
    "NBA free agency predictions",
    "NBA roster construction analysis",
    "NBA offensive schemes explained",
    "NBA defensive coverage breakdown",
    "NBA pick and roll analysis",
    "NBA spacing and ball movement",
    "NBA advanced metrics explained",
    "NBA lineup efficiency analysis",
    "NBA player development analysis",
    "NBA young star progression",
    "NBA breakout season explained",
    "NBA role player to star",
    "NBA rookie development curve",
    "NBA second year leap analysis"
]


# --- 2. 工具函数 ---
def get_feishu_token():
    url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
    payload = {"app_id": FEISHU_APP_ID, "app_secret": FEISHU_APP_SECRET}
    try:
        r = requests.post(url, json=payload, timeout=10)
        resp = r.json()
        if resp.get("code") == 0:
            return resp.get("tenant_access_token")
        else:
            print(f"❌ 获取飞书 Token 失败: {resp}")
            return None
    except Exception as e:
        print(f"❌ 获取 Token 异常: {e}")
        return None


def call_deepseek(text, system_prompt, timeout=120):
    headers = {"Authorization": f"Bearer {DEEPSEEK_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": "deepseek-chat",
        "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": text}],
        "temperature": 0.3
    }
    try:
        r = requests.post(DEEPSEEK_URL, headers=headers, json=payload, timeout=timeout)
        if r.status_code == 200:
            return r.json()['choices'][0]['message']['content'].strip()
        else:
            print(f"⚠️ DeepSeek API 错误: {r.text}")
            return "翻译失败"
    except Exception as e:
        return f"❌ 翻译出错: {str(e)}"


# --- 3. 第一部分：批量发现热点并写入表 1 ---
def part_one_batch_discovery(keyword, token):
    print(f"\n🔍 正在通过移动端模拟搜索 '{keyword}'...")

    ydl_opts = {
        'quiet': True,
        'extract_flat': True,
        'cookiesfrombrowser': ('chrome',),
        'ignoreerrors': True,
        'extractor_args': {'youtube': {'player_client': ['android'], 'player_skip': ['js']}},
    }

    video_list = []
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            result = ydl.extract_info(f"ytsearch10:{keyword}", download=False)
            if 'entries' in result:
                for entry in result['entries']:
                    if not entry: continue
                    video_list.append({
                        "title_en": entry.get('title'),
                        "url": f"https://www.youtube.com/watch?v={entry.get('id')}",
                        "views": entry.get('view_count', 0),
                        "date": entry.get('upload_date', "Today"),
                    })
    except Exception as e:
        print(f"❌ yt-dlp 搜索出错: {e}")
        return []

    if not video_list:
        print("❌ 未获取到视频。")
        return []

    print(f"🤖 正在批量翻译 {len(video_list)} 个标题...")
    titles_payload = "\n".join([f"{i + 1}. {v['title_en']}" for i, v in enumerate(video_list)])
    translation_res = call_deepseek(titles_payload, "你是一个NBA专家。请翻译以下标题列表为中文，按原序号返回，不要解释。")

    ch_titles = translation_res.split('\n')
    for i in range(len(video_list)):
        translated = ch_titles[i] if i < len(ch_titles) else "翻译失败"
        # 简单清理一下序号
        parts = translated.split('. ', 1)
        video_list[i]['title_ch'] = parts[-1] if len(parts) > 1 else translated

    print("📝 正在批量同步至热点表...")
    api_url = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{BITABLE_APP_ID}/tables/{TABLE_HOT_SPOTS}/records/batch_create"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    records = [{"fields": {
        "视频标题-en": v["title_en"],
        "视频标题-ch": v["title_ch"],
        "视频链接": v["url"],
        "发布时间": str(v["date"]),
        "观看次数": str(v["views"])
    }} for v in video_list]

    try:
        r = requests.post(api_url, headers=headers, json={"records": records})
        resp = r.json()
        if resp.get("code") == 0:
            print(f"✅ 成功写入 {len(records)} 条热点记录。")
        else:
            print(f"❌ 批量写入失败: {json.dumps(resp, ensure_ascii=False)}")
    except Exception as e:
        print(f"❌ 写入请求异常: {e}")

    return video_list


# --- 4. 第二部分：深度加工选中的视频 (重点排查区) ---
def part_two_deep_process(v_data, token):
    print(f"\n🚀 正在深度加工: {v_data['title_ch']}")
    audio_file = f"temp_{int(time.time())}.mp3"

    ydl_opts = {
        'format': 'bestaudio/best',
        'outtmpl': audio_file.replace('.mp3', '.%(ext)s'),
        'cookiesfrombrowser': ('chrome',),
        'postprocessors': [{'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3', 'preferredquality': '192'}],
        'quiet': True  # 减少 ffmpeg 刷屏，只看关键日志
    }

    try:
        # 1. 下载
        print("📥 开始下载音频...")
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([v_data['url']])

        if not os.path.exists(audio_file):
            print("❌ 音频文件未找到，下载可能失败。")
            return

        # 2. Whisper 提取
        print("🎙️ Whisper 正在提取文案 (此过程可能较慢)...")
        model = whisper.load_model("base")
        res = model.transcribe(audio_file, fp16=False)
        content_en = res.get('text', '')

        if not content_en:
            print("❌ Whisper 未提取到任何文本，跳过后续步骤。")
            return

        print(f"✅ 提取成功，英文字数: {len(content_en)}")

        # 3. DeepSeek 翻译与总结
        print("🤖 正在生成全文翻译与总结...")
        chunk_size = 3000
        chunks = [content_en[i:i + chunk_size] for i in range(0, len(content_en), chunk_size)]

        translated_list = []
        for idx, c in enumerate(chunks):
            print(f"   正在翻译第 {idx + 1}/{len(chunks)} 段...")
            t_res = call_deepseek(c, "将此NBA文案段落翻译为专业中文。")
            translated_list.append(t_res)

        content_ch = "\n".join(translated_list)
        summary_ch = call_deepseek(content_ch[:4000], "总结此视频文案的3-5个核心要点。", 60)

        # 4. 写入飞书 (DEBUG 核心)
        print("\n📤 准备写入飞书 Processing 表...")

        api_url = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{BITABLE_APP_ID}/tables/{TABLE_PROCESSING}/records"
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

        fields_data = {
            "视频标题-ch": v_data['title_ch'],
            "视频链接": v_data['url'],
            "文案-en": content_en,  # 确保飞书对应列是 "多行文本"
            "文案-ch": content_ch,  # 确保飞书对应列是 "多行文本"
            "视频总结-ch": summary_ch
        }

        payload = {"fields": fields_data}

        # 打印一下要发送的字段名，便于核对
        print(f"ℹ️  尝试写入的字段名: {list(fields_data.keys())}")

        r = requests.post(api_url, headers=headers, json=payload)
        resp_json = r.json()

        if resp_json.get("code") == 0:
            print(f"✅ 深度加工完成！记录ID: {resp_json.get('data', {}).get('record', {}).get('record_id')}")
        else:
            print("=" * 30)
            print("❌ 写入飞书失败！")
            print(f"❌ 错误代码 (Code): {resp_json.get('code')}")
            print(f"❌ 错误信息 (Msg): {resp_json.get('msg')}")
            print(f"❌ 错误详情 (Error): {resp_json.get('error')}")
            print("💡 建议检查：")
            print("   1. 飞书多维表格中的列名是否和代码中完全一致？(注意空格、全角半角)")
            print("   2. '文案-en' 和 '文案-ch' 列类型是否为'多行文本'？")
            print("=" * 30)

    except Exception as e:
        print(f"❌ 处理过程中发生未捕获异常: {e}")
    finally:
        if os.path.exists(audio_file):
            try:
                os.remove(audio_file)
            except:
                pass


# --- 5. 主程序 ---
def main():
    token = get_feishu_token()
    if not token:
        print("❌ 无法获取 Token，程序退出。")
        return

    # 第一阶段
    print("\n🏀 第一阶段：热点发现")
    for i, kw in enumerate(NBA_KEYWORDS): print(f"[{i + 1}] {kw}")
    try:
        choice_kw_input = input("\n👉 选择主题编号: ")
        choice_kw = int(choice_kw_input) - 1
        hot_videos = part_one_batch_discovery(NBA_KEYWORDS[choice_kw], token)
    except:
        print("输入无效或跳过搜索。")
        hot_videos = []  # 仅供调试，实际使用请按流程

    if not hot_videos: return
    for i, v in enumerate(hot_videos): print(f"[{i + 1}] {v['title_ch']}")

    # 第二阶段
    print("\n🏀 第二阶段：文案加工")
    choice_v = input("\n👉 输入视频编号进行加工 (如 1,2): ")
    if choice_v:
        try:
            indices = [int(x.strip()) - 1 for x in choice_v.split(',')]
            for i in indices:
                if 0 <= i < len(hot_videos):
                    part_two_deep_process(hot_videos[i], token)
                else:
                    print(f"⚠️ 编号 {i + 1} 超出范围")
        except ValueError:
            print("❌ 输入格式错误")


if __name__ == "__main__":
    main()