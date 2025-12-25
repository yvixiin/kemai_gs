#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
女性卫生用品NER识别 - DeepSeek V3 优化版 (高并发单条模式)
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
INPUT_FILE = "test_feminine_care.csv"
OUTPUT_FILE = "ner_results_feminine_care.csv"
CACHE_FILE = "ner_cache_feminine_care.json"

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

# --- 优化后的提示词 (女性卫生用品专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【女性卫生用品】类商品标题进行NER识别，严格提取关键属性。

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
   - **特别注意**：如果“袋”、“盒”、“包”等词已经被提取为 **[包装单位]**，则 **绝不能** 再填入 **[包装类型]**。
   - **核心冲突规避**：如果“纯棉”、“丝柔”等词汇已经是 **[子品牌/系列]**（如“纯棉系列”）的一部分，则 **严禁** 再将其单独提取为 **[材质]** 或 **[功能特性]**。

3. **保持完整语义（避免拆分）**：
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：护舒宝(Whisper)、七度空间(Space7)、苏菲(Sofy)、安尔乐(Anerle)、高洁丝(Kotex)、ABC、洁婷、乐而雅(Laurier)、怡丽、自由点、倍舒特、Free(飞)、好舒爽、淘淘氧棉、贵爱娘、花王(Kao)、娇爽、月月舒。
   - **[子品牌/系列]**：产品系列名。
     - 常见：云感棉、未来感、极护、优雅系列、少女系列、纯棉系列、瞬吸蓝、超熟睡、裸感、幻彩、KISS、透气好眠、口袋魔法、零触感、极薄、日用系列、夜用系列。
   - **[品类]**：核心产品形态。
     - 常见：卫生巾、护垫、安睡裤、甜睡裤、考拉裤、月经裤、安心裤、液体卫生巾、棉条、私处护理液。
   - **[口味1]** / **[口味2]** / **[口味3]**：
     - **严禁填入**。女性卫生用品属于非食品类，没有“口味”属性。所有类似“薰衣草味”等香型描述，**必须**填入 **[特性]** 字段。
   - **[加工工艺]**：通常留空。
   - **[认证/标准]**：认证/标准，如。
   - **[特性1]** / **[特性2]** / **[特性3]**：(如有多个特性，依次填入)
     - 包含产品的材质、特点或功能属性。
     - 常见：日用、夜用、日+夜、量多、量少、加长、超长、超薄、纤巧、极薄、迷你、贴身、防侧漏、透气、瞬吸、无感、纯棉表层、网面、棉柔、丝柔、空气感、液体材料。
     - **注意**：“日用”、“夜用”是核心功能特性，必须提取。
   - **[功能1]** / **[功能2]** / **[功能3]**：(如有多个功能，依次填入)
     - 如抑菌、清凉、暖宫。
   - **[设计类型]**：设计类型，如。
   - **[套装/组合]**：套装/组合，如组合装、特惠装、量贩装、促销装、便携装、独立包装。
   - **[包装类型]**：如袋装、盒装、包。
   - **[包装材质]**：如“塑料袋”。
   - **[包装数量]**：如*10、10片、8片、20片、32片、2包、3包。
   - **[包装单位]**：如包、盒、袋、箱、组。
   - **[规格]**：长度规格（240mm、245mm、275mm、284mm、290mm、338mm、410mm、420mm、180mm）。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空（若规格中包含长度，优先填入规格）。
   - **[颜色]**：通常留空。
   - **[材质]**：如纯棉、棉柔、网面（若已在功能特性中提取，则不重复）。
   - **[产地]**：产地。
   - **[等级]**：通常留空。
   - **[适用人群/对象]**：如女士、少女。
   - **[场景]**：如经期、日常、旅行、产后。
   - **[型号]**：通常留空。

参考示例（Few-Shot）：
1. 「护舒宝云感棉贴身量多日用+夜用卫生巾284mm10」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "护舒宝", "子品牌/系列": "云感棉", "品类": "卫生巾", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "贴身", "特性2": "量多", "特性3": "日用+夜用", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "10", "包装单位": "", 
       "规格": "284mm", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

2. 「七度空间优雅系列卫生巾丝柔表层夜用透气超薄275mm10片」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "七度空间", "子品牌/系列": "优雅系列", "品类": "卫生巾", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "丝柔表层", "特性2": "夜用", "特性3": "透气超薄", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "10", "包装单位": "片", 
       "规格": "275mm", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

3. 「安尔乐纤柔护垫80片」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "安尔乐", "子品牌/系列": "", "品类": "护垫", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "纤柔", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "80", "包装单位": "片", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

4. 「七度空间超薄甜睡裤型卫生巾2片」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "七度空间", "子品牌/系列": "", "品类": "裤型卫生巾", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "超薄", "特性2": "甜睡", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "2", "包装单位": "片", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

请返回单个JSON对象：
{{
    "id": "{barcode}",
    "企业": "", "品牌": "", "子品牌/系列": "", "品类": "", 
    "口味1": "", "口味2": "", "口味3": "", 
    "加工工艺": "", "认证/标准": "", 
    "特性1": "", "特性2": "", "特性3": "", 
    "功能1": "", "功能2": "", "功能3": "", 
    "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
    "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
    "产地": "", "等级": "", "适用人群/对象": "", "场景": "", "型号": ""
}}
"""

# 字段映射
FIELD_MAP = {
    "企业": "enterprise",
    "品牌": "brand",
    "子品牌/系列": "sub_brand",
    "品类": "category",
    "口味1": "flavor_1",
    "口味2": "flavor_2",
    "口味3": "flavor_3",
    "加工工艺": "process",
    "认证/标准": "certification",
    "特性1": "attribute_1",
    "特性2": "attribute_2",
    "特性3": "attribute_3",
    "功能1": "function_1",
    "功能2": "function_2",
    "功能3": "function_3",
    "设计类型": "design_type",
    "套装/组合": "bundle_type",
    "包装类型": "pack_type",
    "包装材质": "pack_material",
    "包装数量": "pack_quantity",
    "包装单位": "pack_unit",
    "规格": "spec",
    "容量": "capacity",
    "尺寸": "size",
    "颜色": "color",
    "材质": "material",
    "产地": "origin",
    "等级": "grade",
    "适用人群/对象": "target_user",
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
