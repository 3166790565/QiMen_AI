# 奇门遁甲AI解读系统

基于FastAPI的奇门遁甲AI解读应用，集成长安AI大模型，为用户提供专业的奇门遁甲与六爻预测分析服务。

## 功能特性

- **用户系统**：支持用户注册、登录、登出功能
- **图形验证码**：防止自动化攻击
- **解卦分析**：通过AI进行奇门遁甲与六爻预测分析
- **实时通信**：支持WebSocket实时推送分析进度
- **历史记录**：保存用户的解卦记录，随时查看和删除

## 技术栈

- **后端框架**：FastAPI
- **数据库**：SQLite（通过SQLAlchemy ORM）
- **模板引擎**：Jinja2
- **AI集成**：OpenAI API（支持自定义模型配置）
- **密码加密**：bcrypt
- **会话管理**：itsdangerous

## 项目结构

```
奇门遁甲/
├── main.py              # 主应用入口
├── api.py               # AI API调用模块
├── database.py          # 数据库配置
├── models.py            # 数据模型定义
├── prompts.py           # AI提示词管理
├── requirements.txt     # 项目依赖
├── utils/
│   ├── auth.py          # 认证工具（密码哈希、验证码、会话）
│   └── logger.py        # 日志工具
└── templates/
    ├── index.html       # 主页面
    ├── login.html       # 登录页面
    └── register.html    # 注册页面
```

## 环境要求

- Python 3.8+
- 依赖包（见 requirements.txt）

## 安装部署

1. 安装依赖：

```bash
pip install -r requirements.txt
```

2. 启动服务：

```bash
python main.py
```

服务将在 `http://0.0.0.0:8000` 启动。

## 配置说明

### AI模型配置

如需使用自定义AI模型，可在项目根目录创建 `custom_models.json` 文件：

```json
[
  {
    "name": "自定义模型名称",
    "api_url": "https://your-api-url.com/v1/chat/completions",
    "api_key": "your-api-key"
  }
]
```

### 会话密钥

在 `utils/auth.py` 中修改 `SECRET_KEY` 为生产环境的安全密钥。

## 主要接口

| 接口 | 方法 | 说明 |
|------|------|------|
| `/` | GET | 主页面（需登录） |
| `/login` | GET/POST | 登录页面 |
| `/register` | GET/POST | 注册页面 |
| `/logout` | GET | 登出 |
| `/captcha` | GET | 获取图形验证码 |
| `/interpret` | POST | 解卦请求（需登录） |
| `/ws/interpret` | WebSocket | WebSocket解卦（需登录） |
| `/history/{id}` | GET/DELETE | 历史记录管理 |

## 数据库

系统使用SQLite数据库，数据库文件为 `qimen.db`，首次运行会自动创建。

### 数据表

- `users`：用户表
- `divination_records`：解卦记录表
- `sessions`：会话表

## 日志

应用日志保存在 `logs/app.log`，支持日志轮转。