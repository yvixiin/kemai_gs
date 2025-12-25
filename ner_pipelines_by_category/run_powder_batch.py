#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
粉末类商品通用NER识别脚本 - DeepSeek V3
处理类别：核桃粉、儿童/学生奶粉、婴幼儿羊奶粉、孕产妇奶粉
"""

import csv
import json
import os
import sys
import asyncio
import aiohttp
import time
from typing import Dict, List, Any

# --- 配置 ---
MODEL_NAME = "Pro/deepseek-ai/DeepSeek-V3"
API_KEY = "sk-rxtfeeajhzggovvqowryvuresvyceokafnsfkuvfrojabyot"
API_BASE = "https://api.siliconflow.cn/v1"
CHAT_ENDPOINT = f"{API_BASE}/chat/completions"
CONCURRENCY = 15

# --- 任务列表 ---
# (文件名, 类别名称)
TASKS = [
    ("核桃粉.csv", "核桃粉"),
    ("儿童_学生奶粉.csv", "儿童/学生奶粉"),
    ("婴幼儿羊奶粉.csv", "婴幼儿羊奶粉"),
    ("孕产妇奶粉.csv", "孕产妇奶粉")
]

BASE_CSV_DIR = r"..\category_csv"
OUTPUT_DIR = r"."  # 当前目录

# --- 提示词模板 ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【{category_name}】类商品标题进行NER识别，严格提取关键属性。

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
   - **核心冲突规避**：如果“草莓”、“燕麦”等词汇已经是 **[品类]**（如“草莓酸奶”）的一部分，则 **严禁** 再将其单独提取为 **[口味]**。

3. **保持完整语义（避免拆分）**：
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
   - **[子品牌/系列]**：产品系列名。
   - **[品类]**：核心产品形态（如奶粉、核桃粉、羊奶粉）。
   - **[口味]**：**指具体风味描述**。
   - **[附加口味]**：
     - 如果标题中包含多个口味描述，将**第一个**填入[口味]，**其余所有**填入此处（用|分隔）。
   - **[加工工艺]**：如研磨、喷粉、干湿复合。
   - **[功能特性]**：**指第一个被识别到的功能属性**。
     - 如：1段、2段、3段、4段、有机、高钙、无糖、益生菌、DHA、孕产妇、学生。
   - **[附加功能特性]**：
     - 如果标题中包含多个功能特性描述，将**第一个**填入[功能特性]，**其余所有**填入此处（用|分隔）。
   - **[包装类型]**：如罐装、袋装、盒装、礼盒装。
   - **[包装数量]**：如*2、x3、100g*3、整箱。
   - **[包装单位]**：如罐、袋、盒。
   - **[规格]**：净含量（如900g、500g、25g*10）。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：通常留空。
   - **[等级]**：通常留空。
   - **[场景]**：如早餐、送礼。
   - **[型号]**：通常留空。

参考示例（Few-Shot）：
1. 「爱他美卓萃3段幼儿配方奶粉900g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "爱他美", "子品牌/系列": "卓萃", "品类": "配方奶粉", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "3段", "附加功能特性": "幼儿", "包装类型": "罐装", "包装数量": "", "包装单位": "", 
       "规格": "900g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「智力红枣核桃粉600g袋装」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "智力", "子品牌/系列": "", "品类": "核桃粉", "口味": "红枣味", "附加口味": "", 
       "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "600g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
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

# --- 类定义 ---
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

# --- 缓存管理 ---
def load_cache(cache_file) -> Dict[str, Any]:
    if os.path.exists(cache_file):
        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except json.JSONDecodeError:
            print(f"缓存文件 {cache_file} 损坏，重新开始...")
            return {}
    return {}

def save_cache(cache_file, cache: Dict[str, Any]):
    with open(cache_file, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)

def get_cache_key(item: Dict) -> str:
    b = str(item.get('barcode', '')).strip()
    n = str(item.get('product_name', '')).strip() 
    if not n:
        n = str(item.get('name', '')).strip()
    return f"{b}_{n}"

# --- 核心处理 ---
async def process_item(session: aiohttp.ClientSession, item: Dict, cache: Dict, monitor: ProgressMonitor, category_name: str):
    key = get_cache_key(item)
    
    if key in cache:
        await monitor.update()
        return {**item, **cache[key]}
    
    product_name = item.get('product_name', '') or item.get('name', '')
    barcode = item.get('barcode', '')
    
    if not product_name:
        await monitor.update()
        return item
        
    prompt = PROMPT_TEMPLATE.format(category_name=category_name, product_name=product_name, barcode=barcode)
    
    payload = {
        "model": MODEL_NAME,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "max_tokens": 512,
        "response_format": {"type": "json_object"}
    }
    
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    
    for _ in range(3):
        try:
            async with session.post(CHAT_ENDPOINT, json=payload, headers=headers) as response:
                if response.status == 200:
                    data = await response.json()
                    content = data['choices'][0]['message']['content']
                    try:
                        result = json.loads(content)
                        processed_res = {}
                        for k, v in FIELD_MAP.items():
                            val = result.get(k, '')
                            if isinstance(val, list):
                                val = '|'.join(str(x) for x in val)
                            processed_res[v] = str(val).strip()
                        
                        cache[key] = processed_res
                        await monitor.update()
                        return {**item, **processed_res}
                    except json.JSONDecodeError:
                        print(f"JSON Error for {product_name}")
                else:
                    print(f"API Error {response.status}")
        except Exception as e:
            print(f"Request failed: {e}")
        await asyncio.sleep(1)
    
    await monitor.update()
    return item

async def run_task(csv_file, category_name):
    input_path = os.path.join(BASE_CSV_DIR, csv_file)
    output_file = f"ner_results_{csv_file.replace('.csv', '')}.csv"
    cache_file = f"ner_cache_{csv_file.replace('.csv', '')}.json"
    
    print(f"==================================================")
    print(f"Processing: {category_name}")
    print(f"Input: {input_path}")
    print(f"Output: {output_file}")
    
    if not os.path.exists(input_path):
        print(f"Error: Input file not found: {input_path}")
        return

    items = []
    with open(input_path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        items = list(reader)
    
    if not items:
        print("No items found.")
        return

    cache = load_cache(cache_file)
    monitor = ProgressMonitor(len(items))
    
    async with aiohttp.ClientSession() as session:
        tasks = [process_item(session, item, cache, monitor, category_name) for item in items]
        results = await asyncio.gather(*tasks)
    
    save_cache(cache_file, cache)
    
    with open(output_file, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_HEADER)
        writer.writeheader()
        for item in results:
            row = {k: item.get(k, '') for k in OUTPUT_HEADER}
            writer.writerow(row)
            
    print(f"Completed {csv_file}")
    print(f"==================================================\n")

async def main():
    print(f"Starting batch processing for {len(TASKS)} powder categories...")
    for csv_file, category_name in TASKS:
        await run_task(csv_file, category_name)
        time.sleep(2)  # Cooldown between files
    print("All tasks completed.")

if __name__ == "__main__":
    asyncio.run(main())
