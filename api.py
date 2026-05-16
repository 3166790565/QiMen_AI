import json
import time
from typing import List
import os

import requests
from openai import OpenAI

from utils.logger import setup_logger

# 设置日志记录器
logger = setup_logger(__name__)

def AI(text: str, model: str = "gpt-4", agent: str = "chat") -> str:
    """
    调用AI模型进行文本生成
    
    参数:
        text (str): 输入文本
        model (str): 模型名称，如"gpt-4"、"gpt-4.1"等
        agent (str): 系统提示词
        
    返回:
        str: AI生成的回复内容
    """
    # 记录API调用信息，便于调试和监控

    logger.info(f"调用AI API - 模型: {model}, 文本长度: {len(text)}字符")
    
    try:
        # 检查是否为自定义模型
        is_custom_model = False
        custom_api_url = None
        custom_api_key = None
        
        # 读取自定义模型配置
        custom_models_file = 'custom_models.json'
        if os.path.exists(custom_models_file):
            with open(custom_models_file, 'r', encoding='utf-8') as f:
                custom_models = json.load(f)
            
            for custom_model in custom_models:
                if custom_model['name'] == model:
                    is_custom_model = True
                    custom_api_url = custom_model['api_url']
                    custom_api_key = custom_model['api_key']
                    break
        
        if is_custom_model:
            # 使用自定义模型的API URL和Key
            url = custom_api_url
            headers = {
                "Authorization": f"Bearer {custom_api_key}",
                "Content-Type": "application/json"
            }
            logger.info(f"使用自定义模型 - API URL: {url}")
        else:
            # 使用默认API配置
            url = "https://gateway.api.airapps.co/aa_service=server5/aa_apikey=5N3NR9SDGLS7VLUWSEN9J30P//v3/proxy/open-ai/v1/chat/completions"
            headers = {
                "Host": "gateway.api.airapps.co",
                "Content-Type": "application/json",
                "User-Agent": "iOS-TranslateNow/8.17.2.1001 CFNetwork/3826.500.111.2.2 Darwin/24.4.0",
                "Connection": "keep-alive",
                "Accept": "*/*",
                "Accept-Language": "zh-CN,zh-Hans;q=0.9",
                "Air-User-Id": "49CE3053-FC0C-4FB0-9F6F-141EF7CA5DE8"
            }
        
        # 构建请求数据
        data = {
            "model": model,
            "top_p": 0.3,
            "messages": [
                {
                    "role": "system", 
                    "content": agent
                },
                {
                    "role": "user",
                    "content": text
                }
            ],
            "temperature": 0.3,
            "stream": False
        }

        # 发送请求并计时
        max_retries = 3
        retry_delay = 5  # 重试间隔时间（秒）
        res = None
        for attempt in range(max_retries):
            try:
                start_time = time.time()
                res = requests.post(url, headers=headers, json=data, timeout=60)
                res.encoding = 'utf-8'
                elapsed_time = time.time() - start_time
                if is_custom_model:
                    logger.info(f"自定义模型API响应时间: {elapsed_time:.2f}秒")
                else:
                    logger.info(f"OpenAI API响应时间: {elapsed_time:.2f}秒")
                
                # 检查HTTP状态码
                res.raise_for_status()
                break  # 请求成功，跳出重试循环
            except requests.RequestException as e:
                if attempt < max_retries - 1:
                    logger.warning(f"API请求失败（尝试{attempt+1}/{max_retries}），{retry_delay}秒后重试: {str(e)}")
                    time.sleep(retry_delay)
                else:
                    logger.error(f"API请求失败，已达到最大重试次数: {str(e)}")
                    raise  # 最后一次尝试失败，抛出异常
        
        # 解析JSON响应
        result = res.json()
        
        # 检查响应格式是否正确
        if 'choices' not in result or len(result['choices']) == 0:
            raise ValueError(f"API响应格式不正确: {result}")
            
        return result['choices'][0]['message']['content']
        
    except requests.RequestException as e:
        logger.error(f'API请求失败: {str(e)}')
        return f"API请求失败，请稍后再试。错误: {str(e)}"
    except json.JSONDecodeError as e:
        logger.error(f'JSON解析失败: {str(e)}')
        return f"API响应解析失败，请稍后再试。错误: {str(e)}"
    except Exception as e:
        logger.error(f'AI响应处理失败: {str(e)}')
        return f"处理失败，请稍后再试。错误: {str(e)}"



def parse_ai_response(response_text: str) -> List[str]:
    """
    解析AI返回的JSON格式字符串，转换为Python列表
    
    参数:
        response_text (str): AI返回的字符串，预期是JSON数组格式
        
    返回:
        List[str]: 解析后的Python列表，如果解析失败则返回空列表
    """
    if not response_text or not isinstance(response_text, str):
        logger.warning(f'无效的响应文本: {response_text}')
        return []
        
    # 记录原始响应文本（截断过长内容）
    log_text = response_text[:200] + '...' if len(response_text) > 200 else response_text
    logger.debug(f'解析AI响应: {log_text}')
    
    try:
        # 尝试直接解析JSON字符串
        result = json.loads(response_text)
        
        # 验证结果是否为列表类型
        if isinstance(result, list):
            logger.info(f'成功解析JSON数组，包含{len(result)}个元素')
            return result
        else:
            logger.warning(f'AI返回格式不是列表: {type(result)}')
            return []
            
    except json.JSONDecodeError as e:
        # JSON解析错误，尝试提取JSON部分
        logger.warning(f'JSON解析错误: {str(e)}')
        
        # 尝试查找方括号内的内容
        try:
            # 使用正则表达式查找JSON数组
            import re
            json_arrays = re.findall(r'\[\s*".*?"\s*(,\s*".*?"\s*)*\]', response_text)
            
            if json_arrays:
                # 使用找到的第一个JSON数组
                json_str = json_arrays[0]
                result = json.loads(json_str)
                if isinstance(result, list):
                    logger.info(f'通过正则表达式成功提取JSON数组，包含{len(result)}个元素')
                    return result
            
            # 如果正则表达式方法失败，尝试简单的方括号查找
            start_idx = response_text.find('[')
            end_idx = response_text.rfind(']')
            
            if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                json_str = response_text[start_idx:end_idx+1]
                result = json.loads(json_str)
                if isinstance(result, list):
                    logger.info(f'通过方括号查找成功提取JSON数组，包含{len(result)}个元素')
                    return result
        except Exception as e2:
            logger.warning(f'提取JSON失败: {str(e2)}')
        
        # 如果所有尝试都失败，尝试将文本分割为列表
        try:
            # 查找可能的列表项（以引号括起来的文本）
            items = re.findall(r'"([^"]+)"', response_text)
            if items and len(items) >= 2:  # 至少有两个项才可能是有效列表
                logger.info(f'通过提取引号内容创建列表，包含{len(items)}个元素')
                return items
        except Exception as e3:
            logger.warning(f'创建备选列表失败: {str(e3)}')
        
        # 如果所有尝试都失败，返回空列表
        logger.error(f'无法从响应中提取有效列表: {log_text}')
        return []
    
    except Exception as e:
        # 其他未预期的错误
        logger.error(f'解析AI响应时发生未知错误: {str(e)}')
        return []

def AI_chat(data: dict) -> str:
    """
    调用AI模型进行多轮对话
    
    参数:
        data (dict): 包含模型名称、消息列表等信息的字典
        
    返回:
        str: AI生成的回复内容
    """
    # 记录API调用信息，便于调试和监控
    model = data.get("model", "gpt-4")
    logger.info(f"调用AI_chat API - 模型: {model}, 消息数量: {len(data.get('messages', []))}")
    
    try:
        # 调用OpenAI API
        url = "https://gateway.api.airapps.co/aa_service=server5/aa_apikey=5N3NR9SDGLS7VLUWSEN9J30P//v3/proxy/open-ai/v1/chat/completions"
        headers = {
            "Host": "gateway.api.airapps.co",
            "Content-Type": "application/json",
            "User-Agent": "iOS-TranslateNow/8.17.2.1001 CFNetwork/3826.500.111.2.2 Darwin/24.4.0",
            "Connection": "keep-alive",
            "Accept": "*/*",
            "Accept-Language": "zh-CN,zh-Hans;q=0.9",
            "Air-User-Id": "49CE3053-FC0C-4FB0-9F6F-141EF7CA5DE8"
        }
        
        # 发送请求并计时
        max_retries = 3
        retry_delay = 5  # 重试间隔时间（秒）
        res = None
        for attempt in range(max_retries):
            try:
                start_time = time.time()
                res = requests.post(url, headers=headers, json=data, timeout=60)
                res.encoding = 'utf-8'
                elapsed_time = time.time() - start_time
                logger.info(f"OpenAI API响应时间: {elapsed_time:.2f}秒")
                
                # 检查HTTP状态码
                res.raise_for_status()
                break  # 请求成功，跳出重试循环
            except requests.RequestException as e:
                if attempt < max_retries - 1:
                    logger.warning(f"API请求失败（尝试{attempt+1}/{max_retries}），{retry_delay}秒后重试: {str(e)}")
                    time.sleep(retry_delay)
                else:
                    logger.error(f"API请求失败，已达到最大重试次数: {str(e)}")
                    raise  # 最后一次尝试失败，抛出异常
        
        # 解析JSON响应
        result = res.json()
        
        # 检查响应格式是否正确
        if 'choices' not in result or len(result['choices']) == 0:
            raise ValueError(f"API响应格式不正确: {result}")
            
        return result['choices'][0]['message']['content']
        
    except requests.RequestException as e:
        logger.error(f'API请求失败: {str(e)}')
        return f"API请求失败，请稍后再试。错误: {str(e)}"
    except json.JSONDecodeError as e:
        logger.error(f'JSON解析失败: {str(e)}')
        return f"API响应解析失败，请稍后再试。错误: {str(e)}"
    except Exception as e:
        logger.error(f'AI响应处理失败: {str(e)}')
        return f"处理失败，请稍后再试。错误: {str(e)}"




def main(arg1: str, Prompt_YongShen: str, file1: str) -> dict:
    if not file1:
        AI_FanHui = AI(arg1, "gpt-4", Prompt_YongShen)
    else:
        AI_FanHui = AI(file1, "gpt-4",Prompt_YongShen)

    if "API请求失败，请稍后再试" in AI_FanHui:
        return {
            "result": AI_FanHui,
        }
    else:
        return 1



if __name__ == '__main__':
    print(AI("你好","gpt-4.1",agent="chat"))