#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
水产佐餐小菜NER识别 - DeepSeek V3 优化版 (高并发单条模式)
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
INPUT_FILE = r"c:\Users\Administrator\Desktop\kemai\category_csv\水产佐餐小菜.csv"
OUTPUT_FILE = "ner_results_aquatic_side_dishes.csv"
CACHE_FILE = "ner_cache_aquatic_side_dishes.json"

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

# --- 优化后的提示词 (水产佐餐小菜专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【水产佐餐小菜】类商品标题进行NER识别，严格提取关键属性。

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
   - **核心冲突规避**：如果“香辣”、“麻辣”等词汇已经是 **[品类]**（如“香辣小鱼”）的一部分，则 **严禁** 再将其单独提取为 **[口味]**。

3. **保持完整语义（避免拆分）**：
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：鱼泉、海欣、洞庭渔郡、吉香居、饭扫光、湘岳、口水娃、劲仔、良品铺子、百草味。
   - **[子品牌/系列]**：产品系列名。
   - **[品类]**：核心产品形态。
     - 常见：海带丝、裙带菜、小鱼干、泥螺、蟹糊、虾酱、鱼排、鱿鱼丝、鳗鱼丝、下饭菜（若含水产）。
   - **[口味1]** / **[口味2]** / **[口味3]**：**指具体风味描述**。
     - 常见：香辣、麻辣、酸辣、鲜甜、原味、蒜蓉、五香、烧烤味、泡椒味。
     - **注意**：如果标题中包含多个口味描述，依次填入。
   - **[加工工艺]**：
     - 常见：腌制、脱水、烘烤、烟熏、风干、油炸。
   - **[认证/标准]**：认证/标准，如有机认证。
   - **[特性1]** / **[特性2]** / **[特性3]**：**指产品的特点、属性**。
     - 常见：下饭、开胃、佐餐、去头、去内脏、手撕、无骨、低脂、高蛋白。
   - **[功能1]** / **[功能2]** / **[功能3]**：**指产品的功能功效**。
   - **[设计类型]**：设计类型。
   - **[套装/组合]**：如礼盒装、组合装。
   - **[包装类型]**：如袋装、罐装、盒装、桶装、瓶装。
   - **[包装材质]**：如玻璃瓶、塑料袋。
   - **[包装数量]**：如*2、x3、100g*3、整箱、5袋、2罐。
   - **[包装单位]**：如袋、罐、盒、桶、包、瓶。
   - **[规格]**：净含量（100g、500g、250g、108g、160g、80g、200g等）。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：通常留空。
   - **[产地]**：产地（如“宁波”、“舟山”、“大连”）。
   - **[等级]**：通常留空。
   - **[纯度]**：通常留空。
   - **[适用人群/对象]**：通常留空。
   - **[场景]**：如休闲、佐餐、家庭、聚会。
   - **[型号]**：通常留空。

参考示例（Few-Shot）：
1. 「鱼泉香辣海带丝80g下饭菜」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "鱼泉", "子品牌/系列": "", "品类": "海带丝", 
       "口味1": "香辣", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "下饭菜", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "80g", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

2. 「宁波特产泥螺250g瓶装即食」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "宁波特产", "子品牌/系列": "", "品类": "泥螺", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "即食", "认证/标准": "", 
       "特性1": "", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "瓶装", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "250g", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "宁波", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

3. 「劲仔深海小鱼干麻辣味15g*20包」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "劲仔", "子品牌/系列": "", "品类": "小鱼干", 
       "口味1": "麻辣味", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "深海", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "包", "包装材质": "", "包装数量": "20", "包装单位": "包", 
       "规格": "15g", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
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
    sem = asyncio.Semaphore(CONCURRENCY)
    async with aiohttp.ClientSession() as session:
        tasks = [process_item(session, item, cache, monitor, sem) for item in items]
        results = await asyncio.gather(*tasks)
        
    # 保存缓存
    save_cache(cache)
    
    # 写入结果
    with open(OUTPUT_FILE, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_HEADER)
        writer.writeheader()
        for item in results:
            # 过滤掉原始CSV中多余的字段，只保留OUTPUT_HEADER中的字段
            filtered_item = {k: item.get(k, '') for k in OUTPUT_HEADER}
            writer.writerow(filtered_item)
            
    print(f"处理完成，结果已保存至 {OUTPUT_FILE}")

if __name__ == "__main__":
    asyncio.run(main())
