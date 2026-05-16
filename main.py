import json
from typing import Any, Dict, Optional
from datetime import datetime, timezone

from fastapi import FastAPI, Form, Request, Body, WebSocket, WebSocketDisconnect, Depends, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from api import AI
from prompts import FINAL_SYSTEM, GUALI_SYSTEM, YONGSHEN_SYSTEM
from utils.logger import setup_logger
from database import init_db, get_db
from models import User, DivinationRecord, Session as DB_Session
from utils.auth import get_password_hash, verify_password, generate_captcha, generate_session_token, get_session_expiry


logger = setup_logger(__name__)
app = FastAPI(title="奇门遁甲AI解读")
templates = Jinja2Templates(directory="templates")

# 配置CORS中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 允许所有来源
    allow_credentials=True,
    allow_methods=["*"],  # 允许所有HTTP方法
    allow_headers=["*"],  # 允许所有HTTP头
)

# 初始化数据库
init_db()

# 全局会话存储（用于验证码）
captcha_store = {}

# 请求模型
class InterpretRequest(BaseModel):
    question: str
    gua_text: str

# 获取当前用户
def get_current_user(request: Request, db: Session = Depends(get_db)) -> Optional[User]:
    """从会话中获取当前用户"""
    session_token = request.cookies.get("session_token")
    if not session_token:
        return None
    
    # 查询数据库中的会话
    db_session = db.query(DB_Session).filter(
        DB_Session.session_token == session_token,
        DB_Session.expires_at > datetime.utcnow()
    ).first()
    
    if not db_session:
        return None
    
    return db_session.user

# 要求登录的依赖
def require_login(request: Request, current_user: Optional[User] = Depends(get_current_user)) -> User:
    """要求用户已登录"""
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_302_FOUND,
            detail="请先登录",
            headers={"Location": "/login"}
        )
    return current_user


def _safe_json_loads(raw: str) -> Dict[str, Any]:
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except Exception:
        logger.warning("AI返回非JSON格式，已原样返回。")
    return {"raw": raw}


def determine_yongshen(question: str, gua_text: str) -> Dict[str, Any]:
    payload = (
        f"问题与分析角度：{question}\n"
        f"奇门盘信息：{gua_text}\n"
        "请只返回用神选择JSON。"
    )
    resp = AI(payload, model="gpt-4", agent=YONGSHEN_SYSTEM)
    return _safe_json_loads(resp)


def analyze_guali(gua_text: str) -> Dict[str, Any]:
    payload = (
        f"奇门盘信息：{gua_text}\n"
        "任务：提取卦理与用神相关卦理。"
    )
    resp = AI(payload, model="gpt-4", agent=GUALI_SYSTEM)
    return _safe_json_loads(resp)


def interpret_full(
    question: str,
    gua_text: str,
    yongshen: Dict[str, Any],
    guali: Dict[str, Any],
) -> str:
    yongshen_txt = json.dumps(yongshen, ensure_ascii=False)
    guali_txt = json.dumps(guali, ensure_ascii=False)
    user_content = (
        f"问题与分析角度：{question}\n"
        f"奇门盘信息：{gua_text}\n"
        f"用神分析结果：{yongshen_txt}\n"
        f"卦理与用神卦理：{guali_txt}\n"
        "请基于以上信息生成综合解读。"
    )
    return AI(user_content, model="gpt-4", agent=FINAL_SYSTEM)


# 验证码生成
@app.get("/captcha")
async def get_captcha():
    """生成图形验证码"""
    captcha_text, captcha_image = generate_captcha()
    # 生成唯一ID存储验证码
    captcha_id = generate_session_token()
    # 存储验证码，有效期5分钟
    captcha_store[captcha_id] = {
        "text": captcha_text,
        "expires_at": datetime.utcnow().timestamp() + 300
    }
    return {
        "captcha_id": captcha_id,
        "image": captcha_image
    }

# 注册页面
@app.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    """注册页面"""
    return templates.TemplateResponse(
        "register.html",
        {"request": request}
    )

# 注册提交
@app.post("/register")
async def register(
    request: Request,
    username: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    captcha: str = Form(...),
    captcha_id: str = Form(...),
    db: Session = Depends(get_db)
):
    """用户注册"""
    # 验证密码一致
    if password != confirm_password:
        return templates.TemplateResponse(
            "register.html",
            {
                "request": request,
                "error": "两次输入的密码不一致"
            }
        )
    
    # 验证验证码
    if captcha_id not in captcha_store:
        return templates.TemplateResponse(
            "register.html",
            {
                "request": request,
                "error": "验证码已过期，请重新获取"
            }
        )
    
    stored_captcha = captcha_store[captcha_id]
    if stored_captcha["expires_at"] < datetime.utcnow().timestamp():
        del captcha_store[captcha_id]
        return templates.TemplateResponse(
            "register.html",
            {
                "request": request,
                "error": "验证码已过期，请重新获取"
            }
        )
    
    if stored_captcha["text"].lower() != captcha.lower():
        return templates.TemplateResponse(
            "register.html",
            {
                "request": request,
                "error": "验证码错误"
            }
        )
    
    # 清理使用过的验证码
    del captcha_store[captcha_id]
    
    # 检查用户名和邮箱是否已存在
    if db.query(User).filter(User.username == username).first():
        return templates.TemplateResponse(
            "register.html",
            {
                "request": request,
                "error": "用户名已存在"
            }
        )
    
    if db.query(User).filter(User.email == email).first():
        return templates.TemplateResponse(
            "register.html",
            {
                "request": request,
                "error": "邮箱已被注册"
            }
        )
    
    # 创建新用户
    hashed_password = get_password_hash(password)
    new_user = User(
        username=username,
        email=email,
        password_hash=hashed_password
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    # 重定向到登录页面
    return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)

# 登录页面
@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """登录页面"""
    return templates.TemplateResponse(
        "login.html",
        {"request": request}
    )

# 登录提交
@app.post("/login")
async def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    captcha: str = Form(...),
    captcha_id: str = Form(...),
    db: Session = Depends(get_db)
):
    """用户登录"""
    # 验证验证码
    if captcha_id not in captcha_store:
        return templates.TemplateResponse(
            "login.html",
            {
                "request": request,
                "error": "验证码已过期，请重新获取"
            }
        )
    
    stored_captcha = captcha_store[captcha_id]
    if stored_captcha["expires_at"] < datetime.utcnow().timestamp():
        del captcha_store[captcha_id]
        return templates.TemplateResponse(
            "login.html",
            {
                "request": request,
                "error": "验证码已过期，请重新获取"
            }
        )
    
    if stored_captcha["text"].lower() != captcha.lower():
        return templates.TemplateResponse(
            "login.html",
            {
                "request": request,
                "error": "验证码错误"
            }
        )
    
    # 清理使用过的验证码
    del captcha_store[captcha_id]
    
    # 验证用户
    user = db.query(User).filter(User.username == username).first()
    if not user or not verify_password(password, user.password_hash):
        return templates.TemplateResponse(
            "login.html",
            {
                "request": request,
                "error": "用户名或密码错误"
            }
        )
    
    # 创建会话
    session_token = generate_session_token()
    expires_at = get_session_expiry()
    db_session = DB_Session(
        user_id=user.id,
        session_token=session_token,
        expires_at=expires_at
    )
    db.add(db_session)
    db.commit()
    
    # 设置cookie，使用max_age代替expires，避免时区问题
    response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        key="session_token",
        value=session_token,
        httponly=True,
        max_age=604800  # 7天，单位秒
    )
    return response

# 登出
@app.get("/logout")
async def logout(
    request: Request,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user)
):
    """用户登出"""
    session_token = request.cookies.get("session_token")
    if session_token:
        # 删除数据库中的会话
        db.query(DB_Session).filter(DB_Session.session_token == session_token).delete()
        db.commit()
    
    # 清除cookie
    response = RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie("session_token")
    return response

# 主页面
@app.get("/", response_class=HTMLResponse)
async def index(
    request: Request,
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> HTMLResponse:
    """主页面，检查登录状态"""
    # 如果未登录，重定向到登录页面
    if not current_user:
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    
    # 获取用户的解卦记录
    divination_records = db.query(DivinationRecord).filter(
        DivinationRecord.user_id == current_user.id
    ).order_by(DivinationRecord.created_at.desc()).limit(10).all()
    
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "current_user": current_user,
            "question": "",
            "gua_text": "",
            "divination_records": divination_records,
        },
    )


@app.post("/interpret")
async def interpret(
    request: Request,
    interpret_request: InterpretRequest = Body(...),
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """解卦请求，需要登录"""
    yongshen_data = await run_in_threadpool(determine_yongshen, interpret_request.question, interpret_request.gua_text)
    guali_data = await run_in_threadpool(analyze_guali, interpret_request.gua_text)
    final_text = await run_in_threadpool(
        interpret_full, interpret_request.question, interpret_request.gua_text, yongshen_data, guali_data
    )
    
    # 保存解卦记录到数据库
    divination_record = DivinationRecord(
        user_id=current_user.id,
        question=interpret_request.question,
        gua_text=interpret_request.gua_text,
        yongshen_data=yongshen_data,
        guali_data=guali_data,
        final_text=final_text
    )
    db.add(divination_record)
    db.commit()
    db.refresh(divination_record)

    return {
        "yongshen_data": yongshen_data,
        "guali_data": guali_data,
        "final_text": final_text,
    }


@app.websocket("/ws/interpret")
async def websocket_interpret(websocket: WebSocket):
    logger.info("收到WebSocket连接请求")
    await websocket.accept()
    try:
        # 接收请求数据
        logger.info("等待接收WebSocket请求数据")
        data = await websocket.receive_json()
        logger.info(f"收到WebSocket请求数据: {data}")
        
        # 获取session_token和请求参数
        session_token = data.get("session_token")
        question = data.get("question")
        gua_text = data.get("gua_text")
        
        if not session_token:
            logger.warning("WebSocket请求缺少session_token")
            await websocket.send_json({"error": "请先登录"})
            await websocket.close()
            return
        
        if not question or not gua_text:
            logger.warning("WebSocket请求缺少必要参数")
            await websocket.send_json({"error": "缺少必要参数"})
            await websocket.close()
            return
        
        # 获取数据库会话
        db = next(get_db())
        
        # 验证session_token
        db_session = db.query(DB_Session).filter(
            DB_Session.session_token == session_token,
            DB_Session.expires_at > datetime.utcnow()
        ).first()
        
        if not db_session:
            logger.warning("WebSocket请求的session_token无效或已过期")
            await websocket.send_json({"error": "登录已过期，请重新登录"})
            await websocket.close()
            return
        
        current_user = db_session.user
        logger.info(f"WebSocket请求用户: {current_user.username}")
        
        # 1. 分析用神与理由
        logger.info("开始分析用神与理由")
        await websocket.send_json({"status": "processing", "step": "yongshen", "message": "正在分析用神与理由..."})
        yongshen_data = await run_in_threadpool(determine_yongshen, question, gua_text)
        logger.info(f"用神与理由分析完成: {yongshen_data}")
        await websocket.send_json({"status": "completed", "step": "yongshen", "data": yongshen_data})
        
        # 2. 分析卦理与用神卦理
        logger.info("开始分析卦理与用神卦理")
        await websocket.send_json({"status": "processing", "step": "guali", "message": "正在分析卦理与用神卦理..."})
        guali_data = await run_in_threadpool(analyze_guali, gua_text)
        logger.info(f"卦理与用神卦理分析完成: {guali_data}")
        await websocket.send_json({"status": "completed", "step": "guali", "data": guali_data})
        
        # 3. 生成综合解读
        logger.info("开始生成综合解读")
        await websocket.send_json({"status": "processing", "step": "final", "message": "正在生成综合解读..."})
        final_text = await run_in_threadpool(
            interpret_full, question, gua_text, yongshen_data, guali_data
        )
        logger.info(f"综合解读生成完成")
        await websocket.send_json({"status": "completed", "step": "final", "data": final_text})
        
        # 保存解卦记录到数据库
        divination_record = DivinationRecord(
            user_id=current_user.id,
            question=question,
            gua_text=gua_text,
            yongshen_data=yongshen_data,
            guali_data=guali_data,
            final_text=final_text
        )
        db.add(divination_record)
        db.commit()
        logger.info(f"解卦记录已保存: {divination_record.id}")
        
        # 完成所有步骤
        logger.info("WebSocket分析完成")
        await websocket.send_json({"status": "finished", "message": "分析完成"})
        await websocket.close()
    except WebSocketDisconnect:
        logger.info("WebSocket连接已断开")
    except Exception as e:
        logger.error(f"WebSocket处理错误: {e}", exc_info=True)
        await websocket.send_json({"error": str(e)})
        await websocket.close()

# 获取单条历史记录
@app.get("/history/{record_id}")
async def get_history_record(
    record_id: int,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """获取单条历史记录"""
    record = db.query(DivinationRecord).filter(
        DivinationRecord.id == record_id,
        DivinationRecord.user_id == current_user.id
    ).first()
    
    if not record:
        raise HTTPException(status_code=404, detail="历史记录不存在")
    
    return {
        "id": record.id,
        "question": record.question,
        "gua_text": record.gua_text,
        "created_at": record.created_at
    }

# 删除历史记录
@app.delete("/history/{record_id}")
async def delete_history_record(
    record_id: int,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """删除历史记录"""
    record = db.query(DivinationRecord).filter(
        DivinationRecord.id == record_id,
        DivinationRecord.user_id == current_user.id
    ).first()
    
    if not record:
        raise HTTPException(status_code=404, detail="历史记录不存在")
    
    db.delete(record)
    db.commit()
    
    return {"message": "历史记录已删除"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)


