#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
食用油商品名称NER识别 
模型: deepseek-ai/DeepSeek-V3.1-Terminus (SiliconFlow)
特性: 
1. 异步批处理 (aiohttp)
2. 缓存 ( JSON缓存, 避免重复请求)
3. 自动纠错与清洗 (clean_data)
4. 断点续传
"""

import csv
import json
import os
import sys
import asyncio
import aiohttp
import time
from typing import Dict, List, Any

# --- 用户指定配置 ---
MODEL_NAME = "deepseek-ai/DeepSeek-V3.1-Terminus"
API_KEY = "sk-agxadtgwxnvbdvzfwvgtxfzwvckbyfydjqpmjpveykioumba"
API_BASE = "https://api.siliconflow.cn/v1"
CHAT_ENDPOINT = f"{API_BASE}/chat/completions"

# --- 运行配置 ---
BATCH_SIZE = 10     # 批处理大小
CONCURRENCY = 5     # 并发请求数
INPUT_FILE = "key_products_new_202511271016.csv"
OUTPUT_FILE = "ner_batch_results.csv"
CACHE_FILE = "ner_cache.json"

# --- 进度可视化 ---
class ProgressMonitor:
    def __init__(self, total):
        self.total = total
        self.processed = 0
        self.start_time = time.time()
        self.lock = asyncio.Lock()
    
    async def update(self, count=1):
        async with self.lock:
            self.processed += count
            elapsed = time.time() - self.start_time
            speed = self.processed / elapsed if elapsed > 0 else 0
            percent = self.processed / self.total * 100 if self.total > 0 else 0
            remaining = (self.total - self.processed) / speed if speed > 0 else 0
            print(f"[Progress] {percent:.1f}% ({self.processed}/{self.total}) | Time: {elapsed:.1f}s | Speed: {speed:.2f}it/s | ETA: {remaining:.1f}s")

# --- 提示词 ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请从以下 {count} 个商品标题中提取关键属性。

核心规则：
1. **原文提取**：所有属性值必须在标题中逐字出现。
2. **宁缺毋滥**：无对应信息必须留空，禁止编造。
3. **关键修正**："非转基因"属于[功能特性]，**绝不是子品牌**。
4. **规格区分**：5L/500ml填入[规格]，**[容量]必须留空**。
5. **一词一用**：同一个词不能同时填入多个字段。

待处理商品：
{items_text}

请返回JSON列表：
[
    {{
        "id": "商品ID",
        "品牌": "", "子品牌": "", "品类": "", "口味": "", "工艺": "", 
        "功能": "", "包装": "", "规格": "", "产地": "", "等级": ""
    }}
]
"""

# 字段映射
FIELD_MAP = {
    "品牌": "brand", "子品牌": "sub_brand", "品类": "category",
    "口味": "flavor", "工艺": "process", "功能": "attribute",
    "包装": "package", "规格": "spec", "产地": "origin", "等级": "grade"
}

OUTPUT_HEADER = ["barcode", "product_name", "category_input"] + list(FIELD_MAP.values()) + ["capacity", "quantity", "unit", "model"]

# --- 缓存管理 ---
def get_cache_key(item: Dict) -> str:
    """生成缓存键 (参考用户逻辑: barcode_name_category)"""
    # 确保字段存在，避免KeyError
    b = str(item.get('barcode', '')).strip()
    n = str(item.get('name', '')).strip()
    c = str(item.get('category', '')).strip()
    return f"{b}_{n}_{c}"

def load_cache() -> Dict[str, Any]:
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"[Warning] 读取缓存失败: {e}")
            return {}
    return {}

def save_cache(cache_data: Dict[str, Any]):
    """保存缓存到文件"""
    try:
        with open(CACHE_FILE, 'w', encoding='utf-8') as f:
            json.dump(cache_data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[Warning] 保存缓存失败: {e}")

# --- 数据处理 ---
def clean_data(res: Dict, original_name: str) -> Dict:
    """清洗数据：修正非转基因、去除幻觉"""
    data = {k: str(v).strip() for k, v in res.items() if v and str(v).strip() != 'None'}
    
    # 修正非转基因
    if "非转基因" in data.get("子品牌", ""):
        data["子品牌"] = data["子品牌"].replace("非转基因", "").strip()
        data["功能"] = "非转基因"
        
    # 原文验证
    for k, v in data.items():
        if k not in ["id", "品类"] and v not in original_name:
             data[k] = "" 
             
    return data

async def call_llm(session: aiohttp.ClientSession, batch: List[Dict]) -> List[Dict]:
    """发送批处理请求"""
    if not batch: return []
    
    items_text = "\n".join([f"ID:{i['id']} 标题:{i['name']}" for i in batch])
    prompt = PROMPT_TEMPLATE.format(count=len(batch), items_text=items_text)
    
    try:
        payload = {
            "model": MODEL_NAME,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
            "max_tokens": 4096
        }
        headers = {
            "Authorization": f"Bearer {API_KEY}", 
            "Content-Type": "application/json"
        }
        
        async with session.post(CHAT_ENDPOINT, json=payload, headers=headers, timeout=60) as resp:
            if resp.status != 200:
                print(f"[API Error] {resp.status} - {await resp.text()}")
                # 遇到错误，稍作休眠重试
                await asyncio.sleep(1)
                return []
            
            res_json = await resp.json()
            content = res_json['choices'][0]['message']['content']
            content = content.replace("```json", "").replace("```", "")
            
            data = json.loads(content)
            
            # 兼容处理：支持 list 或 dict 格式返回
            if isinstance(data, dict):
                for v in data.values():
                    if isinstance(v, list): return v
                return [data]
            return data if isinstance(data, list) else []
        
    except Exception as e:
        print(f"[Request Error] {e}")
        return []

async def call_llm_single(session: aiohttp.ClientSession, item: Dict) -> Dict:
    if not item:
        return {}
    single_prompt = PROMPT_TEMPLATE.format(count=1, items_text=f"ID:{item['id']} 标题:{item['name']}")
    try:
        payload = {
            "model": MODEL_NAME,
            "messages": [{"role": "user", "content": single_prompt}],
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
            "max_tokens": 1024
        }
        headers = {
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json"
        }
        async with session.post(CHAT_ENDPOINT, json=payload, headers=headers, timeout=45) as resp:
            if resp.status != 200:
                return {}
            res_json = await resp.json()
            content = res_json['choices'][0]['message']['content']
            content = content.replace("```json", "").replace("```", "")
            data = json.loads(content)
            if isinstance(data, list) and len(data) >= 1:
                return data[0]
            if isinstance(data, dict):
                # 可能直接返回对象
                return data
            return {}
    except Exception:
        return {}

def build_row(item: Dict, res: Dict) -> Dict:
    row = {
        "barcode": item['barcode'],
        "product_name": item['name'],
        "category_input": item['category'],
        "capacity": "",
        "quantity": "",
        "unit": "",
        "model": ""
    }
    for cn, en in FIELD_MAP.items():
        row[en] = res.get(cn, "") if res else ""
    return row

async def process_batch(session, batch, writer_lock, cache, cache_lock, monitor, sem):
    async with sem:
        results_map = {}
        items_to_fetch = []
        for item in batch:
            cache_key = get_cache_key(item)
            if cache_key in cache:
                results_map[item['id']] = cache[cache_key]
            else:
                items_to_fetch.append(item)
        if items_to_fetch:
            retry_count = 3
            fetched_results = []
            for attempt in range(retry_count):
                fetched_results = await call_llm(session, items_to_fetch)
                if fetched_results:
                    break
                await asyncio.sleep(2 * (attempt + 1))
            for res in fetched_results:
                item_id = str(res.get("id"))
                original = next((x for x in items_to_fetch if x['id'] == item_id), None)
                if original:
                    cleaned = clean_data(res, original['name'])
                    results_map[item_id] = cleaned
                    async with cache_lock:
                        cache[get_cache_key(original)] = cleaned
            missing_items = [x for x in items_to_fetch if x['id'] not in results_map]
            if missing_items:
                for mi in missing_items:
                    for _ in range(2):
                        single = await call_llm_single(session, mi)
                        if single:
                            cleaned = clean_data(single, mi['name'])
                            results_map[mi['id']] = cleaned
                            async with cache_lock:
                                cache[get_cache_key(mi)] = cleaned
                            break
        rows = []
        for item in batch:
            res = results_map.get(item['id'])
            rows.append(build_row(item, res))
        async with writer_lock:
            with open(OUTPUT_FILE, 'a', newline='', encoding='utf-8-sig') as f:
                writer = csv.DictWriter(f, fieldnames=OUTPUT_HEADER)
                writer.writerows(rows)
                f.flush()
        async with cache_lock:
            save_cache(cache)
        await monitor.update(len(batch))

async def main():
    # 0. 清理旧文件 (根据用户需求，每次启动清理)
    print("正在清理旧文件...")
    if os.path.exists(OUTPUT_FILE): os.remove(OUTPUT_FILE)
    if os.path.exists(CACHE_FILE): os.remove(CACHE_FILE)
    
    print(f"=== 启动 NER 批处理任务 (DeepSeek-V3.1) ===")
    
    # 1. 加载缓存
    cache = load_cache()
    # print(f"已加载缓存: {len(cache)} 条记录")
    
    # 2. 读取 CSV
    processed_barcodes = set() # 既然删除了文件，这里就是空的
    with open(OUTPUT_FILE, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_HEADER)
        writer.writeheader()
            
    # print(f"已处理文件记录: {len(processed_barcodes)} 条")

    # 3. 读取输入
    items = []
    try:
        # 尝试多种编码
        for enc in ['utf-8-sig', 'gbk', 'gb18030']:
            try:
                with open(INPUT_FILE, 'r', encoding=enc) as f:
                    reader = csv.DictReader(f)
                    items = [
                        {
                            "id": str(i+1), 
                            "name": (row.get('product_name') or row.get('产品名')).strip(),
                            "barcode": (row.get('barcode') or row.get('item_barcode')).strip(),
                            "category": (row.get('category') or row.get('科脉四级品类') or "").strip()
                        }
                        for i, row in enumerate(reader)
                        if (row.get('product_name') or row.get('产品名'))
                    ]
                break
            except: continue
    except Exception as e:
        print(f"读取输入文件失败: {e}")
        return

    # 4. 过滤待处理项
    pending = [x for x in items if x['barcode'] not in processed_barcodes]
    total_items = len(pending)
    print(f"任务总数: {total_items} 条")
    
    if not pending:
        print("所有任务已完成！")
        return

    # 5. 启动批次并发处理（信号量控制并发）
    writer_lock = asyncio.Lock()
    cache_lock = asyncio.Lock()
    monitor = ProgressMonitor(total_items)
    sem = asyncio.Semaphore(CONCURRENCY)
    batches = [pending[i : i + BATCH_SIZE] for i in range(0, len(pending), BATCH_SIZE)]
    print(f"批次数: {len(batches)}")
    async with aiohttp.ClientSession() as session:
        tasks = [asyncio.create_task(process_batch(session, b, writer_lock, cache, cache_lock, monitor, sem)) for b in batches]
        await asyncio.gather(*tasks)

    print(f"\n任务结束。结果已保存至 {OUTPUT_FILE}")

if __name__ == "__main__":
    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
