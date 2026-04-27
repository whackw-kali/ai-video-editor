# 产品化文档索引

这组文档不是面向最终用户的使用说明，而是面向继续开发本项目的 AI / 工程师 / 产品负责人。

目标：

- 统一产品方向，避免后续继续把项目做成“参数很多但难用”的工具
- 明确什么能力必须默认自动完成，什么能力才允许人工微调
- 给其他 AI 一个可以直接接手执行的拆分方案

建议阅读顺序：

1. [当前进度状态](./STATUS.md)
2. [产品策略与路线图](./PRODUCT_STRATEGY.md)
3. [交互与自动化原则](./PRODUCT_AUTOMATION_PRD.md)
4. [AI 实施清单](./AI_EXECUTION_BACKLOG.md)

当前核心结论：

- 产品必须坚持“默认全自动，人工只做加分，不做前提”
- 用户应该感觉自己是在“审片”，而不是“做片”
- 后续最重要的不是继续堆底层参数，而是把“模板系统 + 字体系统 + 动效系统 + 自动匹配系统”做成产品能力

快速接手建议：

- 先看 [STATUS.md](./STATUS.md)，确认当前做到哪一步
- 再看 [AI_EXECUTION_BACKLOG.md](./AI_EXECUTION_BACKLOG.md)，决定下一轮只做哪个模块
- 如果要理解为什么这么做，再看策略和 PRD 文档

## 接手开发注意事项

后续其他 AI / 工程师接手时，务必先确认下面这些环境约束，不然很容易把“代码问题”和“环境问题”混在一起。

### 1. 必须在项目虚拟环境里运行

项目标准运行环境是：

- 虚拟环境目录：`/Users/june/claudeMov/ai-video-editor/venv`

推荐启动方式：

```bash
cd /Users/june/claudeMov/ai-video-editor
source venv/bin/activate
python webui.py
```

或者直接：

```bash
/Users/june/claudeMov/ai-video-editor/venv/bin/python webui.py
```

不要默认使用系统 Python。否则最常见的问题是：

- `ModuleNotFoundError: No module named 'yaml'`
- Gradio / Whisper / OpenCV 依赖缺失
- 以为代码坏了，其实只是没进 `venv`

### 2. 依赖和启动优先级

推荐顺序：

1. 先确认 `venv/` 存在
2. 再确认 `ffmpeg` 已安装
3. 再用 `venv/bin/python` 跑 WebUI 或测试

如果依赖缺失，优先用：

```bash
/Users/june/claudeMov/ai-video-editor/setup_venv.command
```

### 3. WebUI 启动注意

- 默认端口是 `7860`
- 如果端口占用，优先用环境变量换端口：

```bash
GRADIO_SERVER_PORT=7861 /Users/june/claudeMov/ai-video-editor/venv/bin/python webui.py
```

- 不要先怀疑代码坏了，很多时候只是旧进程还占着端口

### 4. 测试运行方式

本项目测试不是标准 `pytest` 套件为主，而是大量 `python tests/test_xxx.py` 的脚本式回归。

推荐执行方式：

```bash
/Users/june/claudeMov/ai-video-editor/venv/bin/python tests/test_pipeline.py
/Users/june/claudeMov/ai-video-editor/venv/bin/python tests/test_trigger_alignment.py
/Users/june/claudeMov/ai-video-editor/venv/bin/python tests/test_side_logic.py
```

不要默认写成：

```bash
python tests/test_xxx.py
```

除非已经确认当前 shell 已经 `source venv/bin/activate`。

### 5. 真实验收优先级

接手开发时，不要只跑单元测试或脚本回归。

这个项目很多问题是：

- 功能测试能过
- 但真实视频截图一看就不值钱

所以每次涉及以下改动，都要至少拿真实视频做一轮截图验收：

- 卡片样式
- 标题卡
- 字幕颜色
- 提示卡时机
- 手势位置
- 风格推荐

### 6. Git 与交接要求

这个项目当前约定是：

1. 完成一项明确任务
2. 更新 `docs/STATUS.md`
3. 如涉及路线或交互变化，同步更新相关文档
4. 再提交 git

如果用户明确要求同步到 GitHub，再执行 push。
