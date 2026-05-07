# 微信公众号文章存档工具

半自动收集指定公众号近一年文章链接并转为 Markdown 格式存档。符合合规要求：不绕过登录、验证码、反爬或频控，只读取用户已可正常访问的页面内容。

## 工具

| 文件 | 用途 |
|---|---|
| `collect_links.py` | 打开微信页面，自动滚动并收集文章链接 |
| `convert_to_md.py` | 读取链接列表，逐一转为 Markdown 文件 |
| `urls.txt` | 收集到的文章链接（由 collect_links.py 生成） |
| `articles/` | Markdown 输出目录（由 convert_to_md.py 生成） |
| `failed.txt` | 转换失败的链接（由 convert_to_md.py 生成） |

## 环境要求

- Windows 10/11
- Python 3.10+
- Chrome / Edge Chromium 浏览器

## 安装

```batch
# 1. 进入项目目录
cd wechat-archiver

# 2. 创建虚拟环境（推荐）
python -m venv venv
venv\Scripts\activate

# 3. 安装依赖
pip install -r requirements.txt

# 4. 安装 Playwright 浏览器
playwright install chromium
```

---

## 第一步：收集链接

```batch
python collect_links.py
```

可选参数：

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--max-scrolls` | 300 | 最大滚动次数（设 0 不限） |
| `--stop-days` | 365 | 只收集最近 N 天的文章（设 0 关闭） |
| `--scroll-min` | 2 | 滚动间隔最小值（秒） |
| `--scroll-max` | 5 | 滚动间隔最大值（秒） |
| `--output` | urls.txt | 输出文件路径 |

示例：

```batch
:: 只收集最近 180 天的文章，最多滚动 150 次
python collect_links.py --stop-days 180 --max-scrolls 150

:: 加快速度（间隔 1-3 秒），不限制滚动次数
python collect_links.py --scroll-min 1 --scroll-max 3 --max-scrolls 0
```

### 操作步骤

1. 运行命令后，Chrome 浏览器会自动打开
2. **在浏览器中手动操作**：
   - 登录微信公众平台或微信网页版
   - 打开目标公众号的「历史消息」页面
   - 等待文章列表正常加载显示
3. **切回命令行窗口**，按 Enter 键
4. 程序开始自动向下滚动页面，控制台实时显示发现链接数
5. 到达停止条件时自动结束，链接保存在 `urls.txt`

### 停止条件

程序在以下任一条件满足时停止：

- 滚动达到 `--max-scrolls` 次数
- 检测到的文章已超出 `--stop-days` 设定的日期范围
- 连续 8 次滚动都没有发现新链接（已到底部）

---

## 第二步：转为 Markdown

```batch
python convert_to_md.py
```

可选参数：

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--input` | urls.txt | 待处理的链接文件 |
| `--output-dir` | ./articles | Markdown 输出目录 |
| `--delay` | 4.0 | 每次请求的间隔秒数 |
| `--no-scroll` | (关闭) | 禁用页面滚动（懒加载图片需要滚动） |

示例：

```batch
:: 加快速度，间隔 2 秒
python convert_to_md.py --delay 2

:: 指定输入和输出
python convert_to_md.py --input my_urls.txt --output-dir ./my_articles
```

运行后每篇文章保存为 `articles/{序号}_{标题}.md`，格式如下：

```markdown
# 文章标题

> 作者：作者名
> 公众号：公众号名
> 日期：2024-12-01
> 原文链接：https://mp.weixin.qq.com/s/xxxxx

---

文章正文 Markdown 内容……
```

失败的链接写入 `failed.txt`，可稍后重试。

---

## 典型工作流

```batch
# 一天内完成全部操作

:: 1. 收集链接（打开浏览器，手动登录后按 Enter）
python collect_links.py --stop-days 365 --max-scrolls 300

:: 2. 转为 Markdown（静默运行，无需干预）
python convert_to_md.py --delay 4
```

---

## 注意事项

- **合规使用**：本工具不绕过任何访问限制。用户须自行完成登录，工具只读取已正常加载的页面内容
- **请求频率**：默认 2-5 秒滚动间隔 / 4 秒文章间隔，不会对服务器造成压力
- **断点续传**：`urls.txt` 已存在时不会清空，而是追加新链接。如需重新收集请手动删除或改名
- **网络中断**：`convert_to_md.py` 可在下次运行时选择继续处理失败的链接
- **浏览器依赖**：确保系统已安装 Chrome 或 Edge Chromium，Playwright 会自动使用

## 许可证

仅供个人学习研究使用。
