import bcrypt
import secrets
from PIL import Image, ImageDraw, ImageFont
from io import BytesIO
import base64
from datetime import datetime, timedelta, timezone
from itsdangerous import URLSafeTimedSerializer

# 密码哈希和验证
def get_password_hash(password: str) -> str:
    """生成密码哈希"""
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """验证密码"""
    return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))

# 图形验证码生成
def generate_captcha(length: int = 4) -> tuple:
    """生成图形验证码"""
    # 生成随机验证码文本
    captcha_text = ''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(length))
    
    # 创建验证码图片
    width, height = 120, 40
    image = Image.new('RGB', (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(image)
    
    # 尝试使用系统字体，如果失败则使用默认字体
    try:
        font = ImageFont.truetype('arial.ttf', 28)
    except:
        font = ImageFont.load_default()
    
    # 绘制验证码文本
    text_width, text_height = draw.textbbox((0, 0), captcha_text, font=font)[2:4]
    x = (width - text_width) // 2
    y = (height - text_height) // 2
    draw.text((x, y), captcha_text, font=font, fill=(0, 0, 0))
    
    # 绘制干扰线
    for _ in range(5):
        x1, y1 = secrets.randbelow(width), secrets.randbelow(height)
        x2, y2 = secrets.randbelow(width), secrets.randbelow(height)
        draw.line((x1, y1, x2, y2), fill=(0, 0, 0), width=1)
    
    # 绘制干扰点
    for _ in range(50):
        x, y = secrets.randbelow(width), secrets.randbelow(height)
        draw.point((x, y), fill=(0, 0, 0))
    
    # 将图片转换为base64编码
    buffer = BytesIO()
    image.save(buffer, format='PNG')
    img_str = base64.b64encode(buffer.getvalue()).decode('utf-8')
    
    return captcha_text, f'data:image/png;base64,{img_str}'

# 会话管理
SECRET_KEY = 'your-secret-key'  # 生产环境中应使用更安全的密钥
session_serializer = URLSafeTimedSerializer(SECRET_KEY)

def generate_session_token() -> str:
    """生成会话令牌"""
    return secrets.token_urlsafe(32)

def get_session_expiry() -> datetime:
    """获取会话过期时间（默认7天）"""
    return datetime.now(timezone.utc) + timedelta(days=7)
