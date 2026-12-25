"""四格漫画的故事：自带 5 个，断网也能玩；有网时可以让种子菌现编。"""
import json
import random
import re

# pose = 请同学做的动作；text = 对白（最多 12 个字最好看）；mood = 旁边种子菌的表情
STORIES = [
    {"title": "我的第一个机器人", "panels": [
        {"pose": "低头，假装在拧螺丝", "text": "再拧一颗就完成啦！", "mood": "curious"},
        {"pose": "瞪大眼睛，张大嘴", "text": "咦？它眨眼睛了！", "mood": "surprised"},
        {"pose": "举起双手，吓一跳", "text": "哇！它跑起来了！", "mood": "surprised"},
        {"pose": "开心大笑，比个耶", "text": "成功！你就叫小豆！", "mood": "laugh"}]},
    {"title": "消失的齿轮", "panels": [
        {"pose": "手托下巴，皱眉思考", "text": "我的齿轮去哪儿了？", "mood": "curious"},
        {"pose": "眯起眼睛，凑近镜头", "text": "一定有线索……", "mood": "neutral"},
        {"pose": "嘟起嘴，不高兴", "text": "到底是谁拿走的！", "mood": "pout"},
        {"pose": "指着头顶，哈哈大笑", "text": "原来在我头上！", "mood": "laugh"}]},
    {"title": "太空快递员", "panels": [
        {"pose": "敬个礼，很神气", "text": "太空快递，出发！", "mood": "happy"},
        {"pose": "身体歪向一边", "text": "糟糕，陨石雨！", "mood": "surprised"},
        {"pose": "闭紧眼睛，抓紧", "text": "冲过去——", "mood": "sleepy"},
        {"pose": "笑着把手伸向镜头", "text": "您的奶茶，请签收。", "mood": "laugh"}]},
    {"title": "作业会说话", "panels": [
        {"pose": "打一个大哈欠", "text": "这道题好难啊……", "mood": "sleepy"},
        {"pose": "凑近镜头，瞪大眼", "text": "谁在说话？", "mood": "surprised"},
        {"pose": "捂住嘴巴，很惊讶", "text": "作业本在提示我！", "mood": "curious"},
        {"pose": "竖起大拇指", "text": "原来要先画图！", "mood": "happy"}]},
    {"title": "小小发明家", "panels": [
        {"pose": "手指头顶，灵光一闪", "text": "我有一个好主意！", "mood": "curious"},
        {"pose": "认真脸，假装写写画画", "text": "先画图，再动手。", "mood": "neutral"},
        {"pose": "难过，垂下嘴角", "text": "唉，又失败了……", "mood": "sad"},
        {"pose": "握紧拳头，开心笑", "text": "第十次，亮了！", "mood": "laugh"}]},
]

PROMPT = ("请为科创课堂的小学生编一个四格漫画。主题：{topic}。主角是拍照的同学自己，要有一个好笑的反转，积极、安全、适合儿童。"
          "只输出 JSON，不要解释：{{\"title\":\"8个字以内的标题\",\"panels\":[{{\"pose\":\"请同学对着镜头做的表情或动作，12个字以内，坐着就能做到\","
          "\"text\":\"主角说的话，12个字以内\",\"mood\":\"happy|laugh|sad|surprised|curious|pout|sleepy|angry 选一个\"}}, 一共4格]}}")
TOPICS = ["机器人第一次去上学", "会飞的书包", "3D 打印机打出了一只小恐龙", "和外星人比赛做实验", "无人机把午饭送错了地方", "传感器闻到了臭袜子", "时间机器带回了昨天的作业"]
MOODS = {"happy", "laugh", "sad", "surprised", "curious", "pout", "sleepy", "angry", "neutral"}


def parse(text):
    """大模型的回答 → 故事；格式不对就抛异常，由调用方改用自带故事"""
    d = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
    ps = d["panels"][:4]
    if len(ps) != 4:
        raise ValueError("不是四格")
    clean = lambda s, n: re.sub(r"[\s\"“”*#]", "", str(s))[:n]  # noqa: E731
    return {"title": clean(d["title"], 10), "panels": [
        {"pose": clean(p["pose"], 16), "text": clean(p["text"], 16), "mood": p.get("mood") if p.get("mood") in MOODS else "happy"} for p in ps]}


def make(chat, topic=""):
    """chat(提示词) → 文字。返回一个新故事"""
    return parse(chat(PROMPT.format(topic=topic or random.choice(TOPICS))))
