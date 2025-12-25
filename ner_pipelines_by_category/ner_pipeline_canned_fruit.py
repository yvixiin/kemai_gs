#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
水果罐头NER识别 - DeepSeek V3 优化版 (高并发单条模式)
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
INPUT_FILE = r"..\category_csv\水果罐头.csv"
OUTPUT_FILE = "ner_results_canned_fruit.csv"
CACHE_FILE = "ner_cache_canned_fruit.json"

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

# --- 优化后的提示词 (水果罐头专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【水果罐头】类商品标题进行NER识别，严格提取关键属性。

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
   - **核心冲突规避**：如果“黄桃”、“草莓”等词汇已经是 **[品类]**（如“黄桃罐头”）的一部分，则 **严禁** 再将其单独提取为 **[口味]**。

3. **保持完整语义（避免拆分）**：
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：林家铺子、欢乐家、真心、黄桃、真心、桃金娘、天喔、梅林、味品堂、真心、蒙水、信钻、甘竹、多鲜、喜多多、亲亲。
   - **[子品牌/系列]**：产品系列名。
     - 常见：糖水、什锦。
   - **[品类]**：核心产品形态。
     - 常见：水果罐头、黄桃罐头、桔子罐头、草莓罐头、菠萝罐头、梨罐头、杨梅罐头、葡萄罐头、什锦罐头、椰果罐头、荔枝罐头、山楂罐头、枇杷罐头。
   - **[口味1]** / **[口味2]** / **[口味3]**：**指具体风味描述** (水果罐头通常口味即品类，如有特殊口味可填)。
     - 常见：糖水、冰糖、低糖、原味。
   - **[加工工艺]**：
     - 常见：去皮、对开、切块、切片、整果。
   - **[认证/标准]**：认证/标准。
   - **[特性1]** / **[特性2]** / **[特性3]**：(如有多个特性，依次填入)
     - 常见：开盖即食、新鲜、大果肉、无核、去核、休闲、解馋、清凉。
   - **[功能1]** / **[功能2]** / **[功能3]**：(如有多个功能，依次填入)
     - 常见：补充维生素、润肺、开胃。
   - **[设计类型]**：通常留空。
   - **[套装/组合]**：套装/组合，如整箱、家庭装、组合装、实惠装、促销装、礼盒装。
   - **[包装类型]**：如罐装、瓶装、杯装、袋装、易拉罐。
   - **[包装材质]**：如玻璃瓶、马口铁。
   - **[包装数量]**：如*2、x6、425g*6、整箱、4罐、6瓶。
   - **[包装单位]**：如罐、瓶、杯、袋、箱。
   - **[规格]**：净含量（425g、300g、580g、880g、200g、1kg等）。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：通常留空。
   - **[产地]**：产地。
   - **[等级]**：通常留空。
   - **[纯度]**：通常留空。
   - **[适用人群/对象]**：如儿童、成人。
   - **[场景]**：如休闲、送礼、探望病人、下午茶。
   - **[型号]**：通常留空。

参考示例（Few-Shot）：
1. 「林家铺子冰糖黄桃罐头425g*6罐整箱」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "林家铺子", "子品牌/系列": "", "品类": "黄桃罐头", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "冰糖", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "整箱", "包装类型": "罐装", "包装材质": "", "包装数量": "6", "包装单位": "罐", 
       "规格": "425g", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

2. 「欢乐家糖水橘子罐头900g大瓶装」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "欢乐家", "子品牌/系列": "糖水", "品类": "橘子罐头", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "大瓶装", "包装类型": "瓶装", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "900g", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

3. 「真心对开黄桃罐头880g大果肉」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "真心", "子品牌/系列": "", "品类": "黄桃罐头", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "对开", "认证/标准": "", 
       "特性1": "大果肉", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "罐装", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "880g", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

4. 「喜多多椰果王罐头200g*12罐礼盒装」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "喜多多", "子品牌/系列": "椰果王", "品类": "罐头", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "礼盒装", "包装类型": "罐装", "包装材质": "", "包装数量": "12", "包装单位": "罐", 
       "规格": "200g", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "送礼", "型号": ""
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
    "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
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
    "纯度": "purity",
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
                        
                        # 后处理清洗
                        # 1. 包装数量仅保留数字
                        if processed_res.get('pack_quantity'):
                            digits = re.findall(r'\d+', processed_res['pack_quantity'])
                            processed_res['pack_quantity'] = digits[-1] if digits else ""
                        
                        # 2. 容量强制留空 (食品规范)
                        processed_res['capacity'] = ""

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
