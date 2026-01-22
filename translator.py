import logging
import time
import requests
import json
from typing import List, Dict
import config

logger = logging.getLogger(__name__)

class TranslationError(Exception):
    pass

class NovelTranslator:
    def __init__(self):
        # Use URL from config (which might be updated by command line args)
        self.api_url = config.LLM_API_URL
        logger.info(f"初始化翻译器，将连接到 API: {self.api_url}")
        
    def translate_paragraph(self, text: str, context: List[str] = None) -> str:
        if not text or not text.strip():
            return ""

        context = context or []
        recent_context = context[-config.TRANSLATION_CONFIG["context_paragraphs"]:]
        
        # 构造 prompt
        messages = self._construct_prompt(text, recent_context)
        
        # 调用 API
        payload = {
            "model": "sakura", # 名字不重要，兼容 OpenAI 格式
            "messages": messages,
            "temperature": config.TRANSLATION_CONFIG["temperature"],
            "top_p": config.TRANSLATION_CONFIG["top_p"],
            "max_tokens": config.TRANSLATION_CONFIG["max_tokens"],
            "stream": False 
        }

        try:
            logger.debug(f"发送请求到 KoboldCPP...")
            response = requests.post(self.api_url, json=payload, timeout=120)
            
            if response.status_code != 200:
                raise TranslationError(f"API Error {response.status_code}: {response.text}")
                
            result = response.json()
            translated_text = result['choices'][0]['message']['content'].strip()
            
            return translated_text
            
        except requests.exceptions.ConnectionError:
            raise TranslationError("无法连接到 KoboldCPP 服务。请确保你已经启动了 KoboldCPP 并开启了 API 模式！")
        except Exception as e:
            logger.error(f"翻译请求失败: {e}")
            raise TranslationError(f"API 请求失败: {e}")

    def _construct_prompt(self, current_text: str, context: List[str]) -> List[Dict[str, str]]:
        # Sakura 专用 Prompt
        system_prompt = (
            "你是一个轻小说翻译模型，可以流畅通顺地以日本轻小说的风格将日文翻译成简体中文，"
            "并联系上下文正确使用人称代词，不擅自添加原文中没有的代词。"
        )
        
        messages = [{"role": "system", "content": system_prompt}]
        
        user_content = ""
        if context:
            context_str = "\n".join(context)
            user_content += f"前文（仅供参考）：\n{context_str}\n\n"
            
        user_content += f"将下面的日文文本翻译成中文：\n{current_text}"
        messages.append({"role": "user", "content": user_content})
            
        return messages

# Singleton
_translator_instance = None

def initialize_translator():
    global _translator_instance
    if _translator_instance is None:
        _translator_instance = NovelTranslator()
    return _translator_instance

def get_translator():
    return initialize_translator()
