"""
Task Manager for Novel Translation Service
Handles background processing, queue management, and progress tracking.
"""
import threading
import queue
import time
import json
import uuid
import re
import logging
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Callable, List
from dataclasses import dataclass, field, asdict

import config
from extractor import PixivExtractor
from translator import get_translator

logger = logging.getLogger(__name__)

@dataclass
class TranslationTask:
    id: str
    url: str
    status: str = "pending"  # pending, extracting, translating, completed, error, paused
    title: str = "Unknown"
    author: str = "Unknown"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    total_paragraphs: int = 0
    current_paragraph_index: int = 0
    paragraphs: List[str] = field(default_factory=list)
    translations: List[str] = field(default_factory=list)
    error_message: Optional[str] = None
    
    def to_dict(self):
        return asdict(self)

class TaskManager:
    def __init__(self, status_callback: Optional[Callable] = None):
        """
        Initialize TaskManager with Dual Queues.
        """
        self.tasks: Dict[str, TranslationTask] = {}
        self.status_callback = status_callback
        self.stop_event = threading.Event()
        
        # Queues
        self.extraction_queue = queue.Queue()
        self.translation_queue = queue.Queue()
        
        # Workers
        self.ext_thread = threading.Thread(target=self._extraction_worker, daemon=True)
        self.trans_thread = threading.Thread(target=self._translation_worker, daemon=True)
        
        self.ext_thread.start()
        self.trans_thread.start()
        
        # Load existing checkpoints
        self._load_checkpoints()

    def _load_checkpoints(self):
        """Load saved tasks from checkpoint directory."""
        try:
            for file in config.CHECKPOINT_DIR.glob("*.json"):
                try:
                    with open(file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        task = TranslationTask(**data)
                        
                        # Handle interrupted states
                        if task.status == "translating":
                            task.status = "paused"
                        elif task.status == "extracting":
                             # Interrupted extraction -> Error (user can retry)
                             task.status = "error"
                             task.error_message = "Interrupted during extraction"
                             
                        self.tasks[task.id] = task
                except Exception as e:
                    logger.error(f"Failed to load checkpoint {file}: {e}")
        except Exception as e:
            logger.error(f"Error scanning checkpoints: {e}")

    def create_task(self, url: str) -> str:
        """Create a new translation task."""
        # Check if URL already exists
        for task in self.tasks.values():
            if task.url == url:
                return task.id

        task_id = str(uuid.uuid4())
        task = TranslationTask(id=task_id, url=url, status="pending") 
        # Mark as pending first, worker will update to extracting
        self.tasks[task_id] = task
        self._save_checkpoint(task)
        
        self._emit_status(task)
        
        # Add to extraction queue
        self.extraction_queue.put(task_id)
        
        return task_id

    def resume_task(self, task_id: str):
        """Resume a paused or error task."""
        if task_id in self.tasks:
            task = self.tasks[task_id]
            # Only resume translation if we have content
            if task.paragraphs:
                task.status = "pending"
                task.error_message = None
                self._save_checkpoint(task)
                self.translation_queue.put(task_id)
                self._emit_status(task)
            else:
                # If no content, retry extraction
                self.retry_extraction(task_id)

    def retry_extraction(self, task_id: str):
        """Reset task to restart from extraction phase."""
        if task_id in self.tasks:
            task = self.tasks[task_id]
            task.paragraphs = []
            task.translations = []
            task.current_paragraph_index = 0
            task.total_paragraphs = 0
            task.title = "Waiting..."
            task.status = "pending"
            task.error_message = None
            
            self._save_checkpoint(task)
            self._emit_status(task)
            
            # Re-queue for extraction
            self.extraction_queue.put(task_id)

    def retry_translation(self, task_id: str):
        """Reset translation progress but keep extracted text."""
        if task_id in self.tasks:
            task = self.tasks[task_id]
            if task.paragraphs:
                task.translations = []
                task.current_paragraph_index = 0
                task.status = "pending"
                task.error_message = None
                
                self._save_checkpoint(task)
                self.translation_queue.put(task_id)
                self._emit_status(task)

    def delete_task(self, task_id: str):
        """Delete task and checkpoint."""
        if task_id in self.tasks:
            try:
                file_path = config.CHECKPOINT_DIR / f"{task_id}.json"
                if file_path.exists():
                    file_path.unlink()
            except Exception as e:
                logger.error(f"Failed to delete checkpoint: {e}")
            
            del self.tasks[task_id]
            if self.status_callback:
                self.status_callback("task_deleted", {"id": task_id})

    def get_task(self, task_id: str) -> Optional[Dict]:
        if task_id in self.tasks:
            return self.tasks[task_id].to_dict()
        return None

    def get_all_tasks(self) -> List[Dict]:
        tasks = list(self.tasks.values())
        tasks.sort(key=lambda x: x.created_at, reverse=True)
        return [t.to_dict() for t in tasks]

    def _save_checkpoint(self, task: TranslationTask):
        try:
            file_path = config.CHECKPOINT_DIR / f"{task.id}.json"
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(task.to_dict(), f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Failed to save checkpoint for {task.id}: {e}")

    def _emit_status(self, task: TranslationTask):
        if self.status_callback:
            data = {
                "id": task.id,
                "status": task.status,
                "progress": f"{task.current_paragraph_index}/{task.total_paragraphs}",
                "percent": int((task.current_paragraph_index / max(1, task.total_paragraphs)) * 100),
                "title": task.title,
                "error": task.error_message,
                "current_paragraph_index": task.current_paragraph_index,
                "total_paragraphs": task.total_paragraphs,
                "timestamp": time.time()
            }
            try:
                self.status_callback("task_update", data)
            except Exception as e:
                logger.error(f"Callback error: {e}")

    def _emit_log(self, task_id: str, message: str):
        logger.info(f"[Task {task_id}] {message}")
        if self.status_callback:
            try:
                self.status_callback("task_log", {
                    "id": task_id,
                    "message": message,
                    "timestamp": datetime.now().strftime("%H:%M:%S")
                })
            except:
                pass

    # ==========================================
    # Workers
    # ==========================================

    def stop(self):
        """Stop all workers gracefully."""
        logger.info("Stopping Task Manager workers...")
        self.stop_event.set()
        
        # We don't need to wait long, main process will force exit anyway
        # Just give a brief moment for loops to break
        if self.ext_thread.is_alive():
            logger.info("Joining extraction thread...")
            self.ext_thread.join(timeout=0.5)
            logger.info("Extraction thread joined (or timed out)")
            
        if self.trans_thread.is_alive():
            logger.info("Joining translation thread...")
            self.trans_thread.join(timeout=0.5)
            logger.info("Translation thread joined (or timed out)")
            
        logger.info("Task Manager stopped.")

    def _extraction_worker(self):
        """Worker thread for serial extraction with throttling."""
        logger.info("Extraction worker started.")
        while not self.stop_event.is_set():
            try:
                task_id = self.extraction_queue.get(timeout=1)
                self._process_extraction(task_id)
                self.extraction_queue.task_done()
                
                # Throttle: Wait before next extraction
                delay = config.PIXIV_CONFIG.get("request_delay", 2.0)
                if delay > 0:
                    logger.info(f"Extraction worker sleeping for {delay}s...")
                    # Use wait instead of sleep to be interruptible
                    if self.stop_event.wait(delay):
                        break
                
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Extraction worker crash: {e}")

    def _translation_worker(self):
        """Worker thread for serial translation."""
        logger.info("Translation worker started.")
        while not self.stop_event.is_set():
            try:
                task_id = self.translation_queue.get(timeout=1)
                self._process_translation(task_id)
                self.translation_queue.task_done()
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Translation worker crash: {e}")

    # ==========================================
    # Processors
    # ==========================================

    def _process_extraction(self, task_id: str):
        """Extraction logic."""
        task = self.tasks.get(task_id)
        if not task: return

        try:
            task.status = "extracting"
            self._emit_status(task)
            self._emit_log(task_id, f"正在提取内容: {task.url}")
            
            # Sync call to async method
            data = asyncio.run(self._run_extractor(task.url))
            
            task.title = data["title"]
            task.author = data["author"]
            
            raw_paragraphs = data["paragraphs"]
            task.paragraphs = self._optimize_paragraphs(raw_paragraphs)
            task.total_paragraphs = len(task.paragraphs)
            
            self._emit_log(task_id, f"✅ 提取成功: 《{task.title}》 共 {task.total_paragraphs} 段")
            
            if task.total_paragraphs == 0:
                 raise Exception("未找到正文，请检查登录状态")
            
            # Queue for translation
            task.status = "pending" 
            self._save_checkpoint(task)
            self._emit_status(task)
            self.translation_queue.put(task_id)
            
        except Exception as e:
            logger.error(f"Extraction failed for {task_id}: {e}")
            task.status = "error"
            task.error_message = f"提取失败: {str(e)}"
            self._emit_log(task_id, f"❌ 提取失败: {str(e)}")
            self._save_checkpoint(task)
            self._emit_status(task)

    def _process_translation(self, task_id: str):
        """Translation logic."""
        task = self.tasks.get(task_id)
        if not task: return

        try:
            if not task.paragraphs:
                return

            task.status = "translating"
            self._emit_status(task)
            self._emit_log(task_id, "开始翻译...")
            
            translator = get_translator()
            
            start_index = len(task.translations)
            task.current_paragraph_index = start_index
            
            for i in range(start_index, len(task.paragraphs)):
                if self.stop_event.is_set():
                    break
                    
                source_text = task.paragraphs[i]
                
                if not source_text.strip():
                    task.translations.append("")
                    continue

                # Check if it's an image
                if source_text.startswith("[IMAGE:") and source_text.endswith("]"):
                    self._emit_log(task_id, f"Skipping translation for image.")
                    task.translations.append(source_text) # Keep original marker
                    task.current_paragraph_index = i + 1
                    self._emit_status(task)
                    continue

                self._emit_log(task_id, f"翻译中: {i+1}/{task.total_paragraphs}")
                
                para_start = time.time()
                context_window = task.translations[-config.TRANSLATION_CONFIG["context_paragraphs"]:]
                translated_text = translator.translate_paragraph(source_text, context=context_window)
                
                duration = time.time() - para_start
                speed = len(translated_text) / duration if duration > 0 else 0
                self._emit_log(task_id, f"✅ 完成第 {i+1} 段 ({speed:.1f}字/s)")
                
                task.translations.append(translated_text)
                task.current_paragraph_index = i + 1
                
                if (i + 1) % config.TASK_CONFIG["checkpoint_interval"] == 0:
                    self._save_checkpoint(task)
                
                self._emit_status(task)
                time.sleep(0.1)

            if len(task.translations) >= len(task.paragraphs):
                task.status = "completed"
                task.current_paragraph_index = task.total_paragraphs
                self._emit_log(task_id, "🎉 翻译完成！")
                self._save_checkpoint(task)
                self._emit_status(task)

        except Exception as e:
            logger.error(f"Translation failed for {task_id}: {e}")
            task.status = "error"
            task.error_message = str(e)
            self._save_checkpoint(task)
            self._emit_status(task)

    async def _run_extractor(self, url: str) -> Dict:
        async with PixivExtractor() as extractor:
            await extractor.login()
            return await extractor.extract_novel(url)

    def _optimize_paragraphs(self, paragraphs: List[str], target_chunk_size: int = 600) -> List[str]:
        """
        Smartly reorganize paragraphs for optimal LLM processing.
        1. Merge short paragraphs (soft grouping) until ~target_chunk_size.
        2. Split extremely long paragraphs by sentence boundaries.
        """
        optimized = []
        current_chunk = []
        current_length = 0
        
        for p in paragraphs:
            p = p.strip()
            if not p: continue
            
            # Check for Image marker
            is_image = p.startswith("[IMAGE:") and p.endswith("]")
            
            p_len = len(p)
            
            # If it's an image, we MUST flush current chunk and add image as standalone
            if is_image:
                # Flush existing text chunk
                if current_chunk:
                    optimized.append("\n".join(current_chunk))
                    current_chunk = []
                    current_length = 0
                
                # Add image paragraph
                optimized.append(p)
                continue
            
            # Case 1: A single paragraph is huge (e.g. > target_chunk_size)
            # We must split it, but first flush whatever is in the buffer
            if p_len > target_chunk_size:
                # Flush buffer if exists
                if current_chunk:
                    optimized.append("\n".join(current_chunk))
                    current_chunk = []
                    current_length = 0
                
                # Smart split by sentence delimiters
                # regex: split by (delimiter), keep delimiter
                parts = re.split(r'([。！？.!?…]+)', p)
                
                sub_chunk = ""
                for part in parts:
                    if len(sub_chunk) + len(part) > target_chunk_size:
                        if sub_chunk: optimized.append(sub_chunk)
                        sub_chunk = part
                    else:
                        sub_chunk += part
                if sub_chunk:
                    optimized.append(sub_chunk)
                continue

            # Case 2: Accumulate short paragraphs
            # Soft limit: We allow overshooting slightly to keep the last paragraph intact
            if current_length + p_len < target_chunk_size:
                current_chunk.append(p)
                current_length += p_len
            else:
                # Buffer is full, allow one last add if it's not too huge, or just flush
                # Here we strictly flush to keep latency low
                if current_chunk:
                    optimized.append("\n".join(current_chunk))
                
                # Start new chunk
                current_chunk = [p]
                current_length = p_len
        
        # Flush remaining
        if current_chunk:
            optimized.append("\n".join(current_chunk))
            
        return optimized

# Singleton
_task_manager = None

def get_task_manager(callback=None):
    global _task_manager
    if _task_manager is None:
        _task_manager = TaskManager(callback)
    elif callback and _task_manager.status_callback is None:
        _task_manager.status_callback = callback
    return _task_manager
