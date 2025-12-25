#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
蔬菜佐餐小菜NER识别 - DeepSeek V3 优化版 (高并发单条模式)
模型: Pro/deepseek-ai/DeepSeek-V3 (SiliconFlow)
"""

import csv
import json
import os
import sys
import asyncio
import aiohttp
import time
import random
import re
from typing import Dict, List, Any

# --- 用户指定配置 ---
MODEL_NAME = "Pro/deepseek-ai/DeepSeek-V3"
API_KEY = "sk-rxtfeeajhzggovvqowryvuresvyceokafnsfkuvfrojabyot"
API_BASE = "https://api.siliconflow.cn/v1"
CHAT_ENDPOINT = f"{API_BASE}/chat/completions"

# --- 运行配置 ---
CONCURRENCY = 15      # 并发请求数
INPUT_FILE = "test_vegetable_side_dish.csv"
OUTPUT_FILE = "ner_results_vegetable_side_dish.csv"
CACHE_FILE = "ner_cache_vegetable_side_dish.json"

if len(sys.argv) > 3:
    INPUT_FILE = sys.argv[1]
    OUTPUT_FILE = sys.argv[2]
    CACHE_FILE = sys.argv[3]
    print(f"Using command line args:\nInput: {INPUT_FILE}\nOutput: {OUTPUT_FILE}\nCache: {CACHE_FILE}")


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
            if self.processed % 5 == 0 or self.processed == self.total:
                print(f"[Progress] {percent:.1f}% ({self.processed}/{self.total}) | Time: {elapsed:.1f}s | Speed: {speed:.2f}it/s | ETA: {remaining:.1f}s")

# --- 优化后的提示词 (蔬菜佐餐小菜专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【蔬菜佐餐小菜】类商品标题进行NER识别，严格提取关键属性。

商品标题：{product_name}

核心原则（必须严格遵守）：
1. **全覆盖原则（宁滥勿缺）**：
   - 名称中**所有**具有语义的实体词汇都**必须**被识别并填入对应的标签中。
   - **严禁**出现“觉得不合适就不填”的情况。
   - **实体词归类阶梯（防丢失）**：
     - **第一优先级**：优先填入 **[品牌]**（若该字段为空）。
     - **第二优先级**：如果[品牌]已被占用，则填入 **[子品牌/系列]**（若该字段为空）。
     - **第三优先级（兜底）**：如果[品牌]和[子品牌/系列]**都已被占用**，则**必须强制**将该词填入 **[功能特性]** 或 **[附加功能特性]**。
     - **绝对确保信息不丢失**。

2. **一词一用（严禁重复）**：
   - 同一个词（或字符片段）只能归属到一个实体标签中，禁止在多个字段中重复出现。
   - **核心冲突规避**：如果“麻辣”、“香辣”等词汇已经是 **[品类]**（如“麻辣海带丝”）的一部分，则 **严禁** 再将其单独提取为 **[口味]**。

3. **保持完整语义（避免拆分）**：
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：乌江、吉香居、饭扫光、陶华碧、老干妈、川南、味聚特、惠通、鱼泉、涪陵、辣妹子、海天、李记乐宝、宏绿、湘汝、六必居、备得福、博鸿小菜、阿一波。
   - **[子品牌/系列]**：产品系列名。
     - 常见：微辣、清爽、脆口、下饭菜、开味、红油、古法。
   - **[品类]**：核心产品形态。
     - 常见：榨菜、萝卜、海带、下饭菜、泡菜、酱菜、酸菜、橄榄菜、笋、贡菜、豆角、什锦菜、芥菜、黄瓜、大头菜、金针菇、木耳、雪菜、梅菜。
   - **[口味]**：**指具体风味描述**。
     - 常见：微辣、香辣、麻辣、鲜脆、清淡、五香、酱香、酸辣、甜辣、原味。
   - **[附加口味]**：
     - 如果标题中包含多个口味描述，将**第一个**填入[口味]，**其余所有**填入此处（用|分隔）。
   - **[加工工艺]**：
     - 常见：腌制、泡制、酱渍、油焖、风干、脱水。
   - **[功能特性]**：**第一优先级的功能属性**（优先提取核心特征）。
     - 常见：开味、下饭、脆、嫩、鲜、即食、免洗、低盐、清口。
   - **[附加功能特性]**：**第二优先级的功能属性**。
     - 常见：整箱、独立小包装、组合装、家庭装、促销装。
   - **[包装类型]**：如瓶装、袋装、坛装、罐装、盒装、礼盒。
   - **[包装数量]**：如*6、x10、6瓶、80g*5、整箱。
   - **[包装单位]**：如瓶、袋、坛、罐、盒、箱。
   - **[规格]**：净含量（80g、70g、150g、280g、400g、1kg等）。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：通常留空。
   - **[等级]**：如特级、一级。
   - **[场景]**：如佐餐、早餐、下饭、配粥、厨房。
   - **[型号]**：通常留空。

参考示例（Few-Shot）：
1. 「乌江涪陵榨菜清爽80g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "乌江", "子品牌/系列": "涪陵", "品类": "榨菜", "口味": "清爽", "附加口味": "", 
       "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", 
       "规格": "80g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「吉香居暴下饭香辣菜280g/瓶」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "吉香居", "子品牌/系列": "暴下饭", "品类": "香辣菜", "口味": "香辣", "附加口味": "", 
       "加工工艺": "", "功能特性": "下饭", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "瓶", 
       "规格": "280g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

3. 「饭扫光野香菌280g开味下饭菜」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "饭扫光", "子品牌/系列": "", "品类": "野香菌", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "开味|下饭", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", 
       "规格": "280g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "佐餐", "型号": ""
   }}

4. 「川南油辣海带丝108g*10袋整箱」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "川南", "子品牌/系列": "", "品类": "海带丝", "口味": "油辣", "附加口味": "", 
       "加工工艺": "", "功能特性": "", "附加功能特性": "整箱", "包装类型": "袋装", "包装数量": "10", "包装单位": "袋", 
       "规格": "108g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

请返回单个JSON对象：
{{
    "id": "{barcode}",
    "企业": "", "品牌": "", "子品牌/系列": "", "品类": "", "口味": "", "附加口味": "", 
    "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", 
    "包装单位": "", "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
    "产地": "", "等级": "", "场景": "", "型号": ""
}}
"""

# 字段映射
FIELD_MAP = {
    "企业": "enterprise",
    "品牌": "brand",
    "子品牌/系列": "sub_brand",
    "品类": "category",
    "口味": "flavor",
    "附加口味": "extra_flavor",
    "加工工艺": "process",
    "功能特性": "attribute",
    "附加功能特性": "extra_attribute",
    "包装类型": "pack_type",
    "包装数量": "pack_quantity",
    "包装单位": "pack_unit",
    "规格": "spec",
    "容量": "capacity",
    "尺寸": "size",
    "颜色": "color",
    "材质": "material",
    "产地": "origin",
    "等级": "grade",
    "场景": "scene",
    "型号": "model"
}

OUTPUT_HEADER = ["barcode", "product_name"] + list(FIELD_MAP.values())

# --- 缓存管理 ---
def get_cache_key(item: Dict) -> str:
    b = str(item.get('barcode', '')).strip()
    n = str(item.get('product_name', '')).strip() 
    if not n:
        n = str(item.get('name', '')).strip()
    return f"{b}_{n}"

def load_cache() -> Dict[str, Any]:
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except json.JSONDecodeError:
            print("缓存文件损坏，重新开始...")
            return {}
    return {}

def save_cache(cache: Dict[str, Any]):
    with open(CACHE_FILE, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)

# --- 核心处理逻辑 ---
async def process_item_impl(session: aiohttp.ClientSession, item: Dict, cache: Dict, monitor: ProgressMonitor):
    key = get_cache_key(item)
    
    # 检查缓存
    if key in cache:
        await monitor.update()
        return {**item, **cache[key]}
    
    product_name = item.get('product_name', '') or item.get('name', '')
    barcode = item.get('barcode', '')
    
    if not product_name:
        await monitor.update()
        return item
        
    prompt = PROMPT_TEMPLATE.format(product_name=product_name, barcode=barcode)
    
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.1,
        "max_tokens": 512,
        "response_format": {"type": "json_object"}
    }
    
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    
    retry_count = 0
    max_retries = 3
    
    while retry_count < max_retries:
        try:
            async with session.post(CHAT_ENDPOINT, json=payload, headers=headers) as response:
                if response.status == 200:
                    data = await response.json()
                    content = data['choices'][0]['message']['content']
                    try:
                        result = json.loads(content)
                        # 标准化结果
                        processed_res = {}
                        for k, v in FIELD_MAP.items():
                            val = result.get(k, '')
                            if isinstance(val, list):
                                val = '|'.join(str(x) for x in val)
                            processed_res[v] = str(val).strip()
                        
                        # 更新缓存
                        cache[key] = processed_res
                        await monitor.update()
                        return {**item, **processed_res}
                    except json.JSONDecodeError:
                        print(f"JSON Parse Error for {product_name}: {content}")
                        break
                elif response.status == 429:
                    retry_count += 1
                    wait_time = random.uniform(1, 3) * retry_count
                    print(f"Rate limit hit for {product_name}, retrying in {wait_time:.1f}s...")
                    await asyncio.sleep(wait_time)
                else:
                    print(f"API Error {response.status}: {await response.text()}")
                    break
        except Exception as e:
            print(f"Request failed: {e}")
            retry_count += 1
            await asyncio.sleep(1 * retry_count)
            
    await monitor.update()
    return item

async def process_item(session: aiohttp.ClientSession, item: Dict, cache: Dict, monitor: ProgressMonitor, sem: asyncio.Semaphore):
    async with sem:
        return await process_item_impl(session, item, cache, monitor)

async def main():
    # 读取输入
    items = []
    # Try reading with utf-8-sig (for standard csv) or gbk (for potential legacy csv)
    try:
        with open(INPUT_FILE, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            items = list(reader)
    except UnicodeDecodeError:
         with open(INPUT_FILE, 'r', encoding='gbk') as f:
            reader = csv.DictReader(f)
            items = list(reader)
    
    print(f"共加载 {len(items)} 条数据")
    
    # 加载缓存
    cache = load_cache()
    monitor = ProgressMonitor(len(items))
    
    # 并发处理
    print("Starting processing...")
    sem = asyncio.Semaphore(CONCURRENCY)
    async with aiohttp.ClientSession() as session:
        print("Session created.")
        tasks = [process_item(session, item, cache, monitor, sem) for item in items]
        print(f"Created {len(tasks)} tasks.")
        results = await asyncio.gather(*tasks)
    print("Processing finished.")
    
    # 保存缓存
    save_cache(cache)
    
    # 写入结果
    with open(OUTPUT_FILE, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_HEADER)
        writer.writeheader()
        for res in results:
            # 展平结果
            row = {
                "barcode": res.get('barcode', ''),
                "product_name": res.get('product_name', '') or res.get('name', ''),
            }
            # 填充提取字段
            for k, v in FIELD_MAP.items():
                row[v] = res.get(v, '')
            writer.writerow(row)
            
    print(f"\n完成! 结果已保存至 {OUTPUT_FILE}")

if __name__ == "__main__":
    # Windows下aiohttp可能需要此策略
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    asyncio.run(main())
