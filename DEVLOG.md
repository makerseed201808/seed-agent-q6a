# Radxa Dragon Q6A 开发记录

板子：Radxa Dragon Q6A（高通 QCS6490），地址写在本机的 `local.env`（不上传），Ubuntu + GNOME，conda 在 `~/anaconda3`。

---

## 2026-12-06

### 1. 环境与系统

| 项目 | 状态 / 位置 |
|---|---|
| 桌面缩放 | GNOME 125%，配置在 `~/.config/monitors.xml`（`~/set_scale.py` 可重设）。Qt 程序启动脚本里用 `QT_SCALE_FACTOR=1/缩放比` 抵消 |
| HDMI 黑屏 | WirePlumber 规则 `~/.config/wireplumber/main.lua.d/51-no-suspend.lua`：HDMI 输出不休眠（修复语音播完黑屏约 4 秒、句首被吞） |
| 风扇 | 5V 接 2 或 4 号针，GND 接 6 号针，向下吹芯片。有风扇后：YOLO-NPU 约 58℃，VLM+GPU 约 62℃ |
| 温度监控 | 系统服务 `q6a-tempmon` → `~/mon.sh`，每 5 秒写 `~/Desktop/power_mon.log`（CPU/GPU 温度、USB 事件） |
| CPU 版 VLM | 已删除（含 conda 环境），只保留 NPU 方案 |

### 2. 语音播报（识图片）
- TTS 用 sherpa-onnx **Matcha zh_en** + vocos 声码器，装在 conda **base**（用户要求：常用工具不单独建环境）。
- 英文单词由 piper_tts 的 espeak 音素器生成音标，作为额外词典（`lexicon-en.txt`）。
- 入口：`~/Desktop/tts/say.py`、`~/Desktop/tts/speak.sh`。YOLO UI 的「识图片」结果自动朗读，有「朗读/停止」按钮。

### 3. 种子菌（屏幕交互 Agent，Reachy Mini 风格）
- 目录 `~/Desktop/agent/`，conda 环境 **agent**；桌面图标「种子菌」；日志 `app/agent.log`。
- 启动：`app/run_agent.sh`（远程：`systemd-run --user --unit=q6a-seed --collect --setenv=WAYLAND_DISPLAY=wayland-0 --setenv=DISPLAY=:0 --setenv=XDG_RUNTIME_DIR=/run/user/1000 ~/Desktop/agent/app/run_agent.sh`）。
- 文件：`face.py`（形象）、`voice.py`（SenseVoice 识别 + Silero VAD + 朗读）、`tools.py`（摄像头/YOLO/NPU VLM/工具）、`brain.py`（本地/云端大脑）、`mcp.py`（MCP 客户端）、`seed_agent.py`（界面）。
- 远程调试：`touch app/snap.request` 截图到 `app/screen.png`；`echo 文字 > app/ask.request` 模拟提问；`touch app/settings.request` 打开设置窗口。

**大脑**
- **本地**：NPU 上的 Qwen3.5-0.8B（PrismPhi 服务，`q6a-vlm` 用户服务，端口 8000）。关键词路由选工具，简单工具（时间/数数/状态/跳舞/拍照）模板秒答。
- **云端（当前使用）**：通义千问 `qwen-plus`，看图 `qwen3-vl-plus`，Key 在 `~/Desktop/agent/config.json`（权限 600）。Mac 上用 `set_qwen_key.sh` 写入 Key（不经过聊天、不进日志）。
  - 时间/数数/状态/跳舞/拍照仍走本地工具（真实数据，不让模型编）；含「天气/新闻/为什么…」等词时交给云端模型。
  - **MCP**：百炼「联网搜索」`https://dashscope.aliyuncs.com/api/v1/mcps/WebSearch/mcp`（用同一个 Key），工具 `bailian_web_search`。可在 config.json 的 `mcp_servers` 里增加。
  - **断网切换**：云端失败 → 本轮改用本地；网络类错误后 60 秒内直接用本地。接口报错（HTTP 4xx）不算断网，下次照常试云端。
- 实测：云端首字 0.5～1.6 秒；看一看 1.4～2.2 秒；联网搜索天气/新闻 4～6 秒；本地首字 8～12 秒。

**本日修复**
- 「大脑卡了一下」：免提时杂音造成 NPU 请求重叠 → CDSP 崩溃。改为 NPU 请求加锁串行、被打断的请求排队时直接跳过、免提过滤 3 字以下杂音、增加唤醒词变体。
- 说话不识别：C920 摄像头 USB 掉线（其麦克风也随之消失），重新插好后恢复。**如果摄像头画面变黑，先重插 C920。**
- 本地模型（0.8B）偶尔答非所问或复读问题，这是能力上限，有网时用云端。

### 4. 百炼能力测试（用同一个 Key）
| 能力 | 结果 |
|---|---|
| CosyVoice 语音合成 | cosyvoice-v2 / v3-flash / v3-plus 均可用，首包约 0.6 秒。**选定 1 号音色 `cosyvoice-v2 · longxiaochun_v2`** |
| 文生图 | `wanx2.1-t2i-turbo` 约 10 秒（选用）；`wan2.2-t2i-flash` 本次 237 秒；`qwen-image` 账号不可用 |
| 视觉 | `qwen3-vl-plus` 可用；`qwen-vl-plus`/`qwen-vl-max` 不可用 |
| 试听/样图 | 板子 `~/Desktop/agent/bltest/`；测试脚本 `agent-src/bl_test.py` |

---

## 2026-12-20 ~ 12-22 外壳设计

- **旧版（楔形，4 件）**：177×88×133.7，Fusion 文档「种子菌外壳」，脚本 `case/build_fusion.py`，打印包 `case/打印包/`。保留备用。
- **瘦身版（已被 3D Builder 版取代，前壳 + 后盖）**：170.2×70×111.2，脚本 `case/build_slim.py`，文件在 `case/瘦身版/`（拓竹 3MF、STL、STEP、效果图）。Fusion 里是未保存的新文档。
  - 屏幕带着 Q6A 从正面放入，下边插卡边，上边 2 颗 M2.5×6 从背后锁；敞着后面插线；后盖 4 颗 M3×6 沉头（热熔螺母 M3×4×5）。
  - 后盖二选一：A 装 Type-C 面板母座（M3，孔距 17~18）；B 底边开口槽，直接过电源线（线径 5 以内）。
  - 顶部、底部各一个 1/4-20 六角螺母坑；C920 底座是母螺纹，要配 1/4 双头螺柱。
  - 选配桌面底座：不装时按屏幕上沿约 1.2~1.7 N 会后翻，装上约 3.0~4.8 N（估算，屏幕和板子重量未实称）。
  - 已核对：0 干涉、屏幕装入路径 0 碰撞、网格封闭、可切片（A1 / 0.2 / PLA）。**未核对**：线材走向、实物试装、风扇位置。
  - microSD 不留口（用 SSD）。后盖内侧 (14, 21) 处有 0.6 薄皮的开机键预留孔（直径 7.2）。
- **Fusion 注意**：脚本里调用 `viewport.saveAsImageFile` 让 Fusion 崩溃过两次（调用栈相同），截图改用导出的 STL 离线渲染。

---

## 2026-12-22 外壳重新设计（3D Builder 版，当前方案）

用户不满意 Fusion 瘦身版，改用 Claude 的 3D Builder 重做（设计页是私有的，模型源文件在 `case/3D-Builder版/模型源文件/`）。效果图在 `case/3D-Builder版/效果图/`。
- 5 个打印件：前框、宽窄压条、后盖、可拆底座。机身约 170×117×66（最厚处；左右和顶边约 28–33，底边约 44；不含底座），约 233 g PLA，不需要支撑。
- 用户确认的尺寸：热熔螺母 M3×6×5（长 6、外径 5，孔 4.6 深 9，配 M3×10 螺丝）；屏幕玻璃正面到风扇最外面 58 mm；开发板 HDMI 口朝上。
- 屏幕背面看左下角（正面右下）的螺柱已掉，所以四角都用压条压住，不用屏幕螺柱。拧进打印件的 M3 螺丝全部配热熔螺母（8 颗）。
- 开发板方向：HDMI 和 Type-C 朝上，USB 和网口在正面看的右侧（背面看左侧），40 针朝下。右侧露出 2 个 USB 和网口，另 2 个 USB 在壳内（1 个接触摸）。Type-C 从顶部后侧开槽直接插。
- 顶部、底部各一个 1/4 六角螺母，离外表面 3.2 mm。顶部那个偏正面看的右侧约 18 mm，给 HDMI 弯头让位。
- 估算：桌面按屏幕上沿 3 N 不倒、3.5 N 后翻；拎摄像头约 4.8 倍；三脚架上约 1 kg 推力余量约 2.8 倍（后盖按 4 道壁、30% 填充）。
- 用户已确认：从背面看 USB 和网口在左边；设计先定为这一版。
- 打印文件（2026-12-22 导出）：`case/3D-Builder版/打印文件/`，按打印顺序分 4 个 3MF：螺母试块（4.4/4.6/4.8 孔，14 分钟）、前框和压条（1 小时 33 分）、后盖（2 小时 49 分）、底座（1 小时 35 分），共约 240 g。按 A1、0.2 层高、PLA 切片复核过，都不需要支撑。
- 导出时发现后盖三脚架螺母座有一条边悬空，已改成斜坡并存入设计页（版本 1797951122-43b1）；重跑强度：提摄像头约 4.7 倍，三脚架推屏约 3.2 倍。
- 装配步骤图（2026-12-23）：`case/3D-Builder版/装配步骤图/`，A4 PDF 共 13 页（总览、备料、11 步），另有每页 PNG。零件形状和位置取自设计模型；线和插头是示意画的，走线没有实物试过。
- USB 开孔修正（2026-12-23）：用户发现上面一组两个 USB 口被后盖挡住。后盖侧面缺口上沿从 z=7.6 提到 28（`front_frame.port_z`），4 个 USB 口和网口全部露出；触摸线从缺口顶上的线槽出来，插上面那组靠电路板的口，剩 3 个口外接。只有后盖和宽压条（USB 侧）变了，前框、窄压条、底座没变；已打过前框的只补打 `补打-只有宽压条.3mf`。两项强度估算 4.92 / 3.23（目标 2），后盖仍不用支撑。打印文件和装配图已同步。 命名：打印文件统一叫宽压条/窄压条；设计文件里仍是 `clamp_right`（宽，从背面看在左边）和 `clamp_left`（窄）。
- 1/4 英制件：底座 1/4-20 六角螺母 + 1/4-20×12.7 圆头内六角；顶部摄像头同款螺母 + 双头螺柱 12–15 mm（原来写的 10–12 mm 偏短，已更正）。
- 1/4 件选型（2026-12-23，核对过商品图上的尺寸）：金超 304 六角螺母 1/4-20，对边 11.05、厚 4.76（比设计薄 0.8，槽高 5.8，靠机身内侧垫约 1 mm 泡棉胶）；金超圆柱头内六角 1/4-20×1/2（头 9.3×6.2，扳手 3/16 英寸）。别买 1/4-28 细牙；底座螺丝长度 12.7–16 mm。装配图第 10 步仍写圆头 + 4 mm 扳手，按圆柱头 + 3/16 装。
- 风扇长宽仍是假设（40×40，占位核对过最大约 60×60）；HDMI、触摸线弯头尺寸买线时核对。
- **实物打印（2026-12-25 用户确认）**：外观打印测试没有问题。照片在 `docs/images/`：屏幕、开发板、风扇已装进外壳，能开机进桌面，种子菌能运行；Type-C 从顶部开槽插入，触摸线在外侧插 USB。压条用的是十字沉头螺丝。**还没有实测**：强度、三脚架和 C920 顶装、合盖后长时间运行的温度。

---

## 待办（下次继续）

**外壳**：已打印，外观没问题。还要测：合盖后长时间运行的温度、底座螺丝、三脚架、C920 装在顶部。


**进行中：把 CosyVoice 和画画接入种子菌**。代码写了一半，**未部署、未测试**，板子上运行的仍是稳定版。
- 半成品：Mac `agent-src/wip/`，板子 `~/Desktop/agent/wip/`（brain.py、voice.py）。
- 已完成（wip 里）：
  - `voice.py`：`CloudMouth`（CosyVoice）、`HybridMouth`（云端失败 60 秒内退回 Matcha）、`Speaker` 改为合成/播放两个线程流水线。
  - `brain.py`：`draw()` 调通义万相、`draw_picture` 工具、「帮我画…」直接路由（先说「等我十秒」，画完显示）。
- 还要做：
  1. `seed_agent.py`：`boot()` 里用 `HybridMouth(Mouth())` 并 `configure(cfg)`；设置保存后重新 `configure`；`on_act` 增加 `"picture"`：在形象区域上方大图显示（点击关闭，30 秒自动隐藏），同时加入聊天记录。
  2. config.json 的 cloud 里加 `"tts_voice": "longxiaochun_v2"`、`"tts_model": "cosyvoice-v2"`、`"image_model": "wanx2.1-t2i-turbo"`；`CLOUD_PRESETS`/设置界面保存时带上这几项。
  3. 部署后测试：朗读延迟、打断、断网退回 Matcha、「帮我画一个会飞的自行车」。
- 之后可选：百炼知识库（上传课程讲义）、云端语音识别（Paraformer）、代码助手、开机自启种子菌。

## 注意事项
- NPU 一次只能跑一个大模型；不要反复杀 NPU 进程（fastrpc 内存泄漏，只能重启恢复）。`q6a-vlm` 只启动不停止。
- 不要停/启 ADSP remoteproc。
- 备份：Mac `agent-src/app/` 是板子上当前稳定版代码的副本。
