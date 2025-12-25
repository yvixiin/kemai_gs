#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
奶粉（甜奶粉/全脂奶粉）NER识别 - 提示词优化测试脚本
模型: Pro/deepseek-ai/DeepSeek-V3 (SiliconFlow)
针对: 成人奶粉.csv
"""

import csv
import json
import os
import sys
import asyncio
import aiohttp
import time
import random
from typing import Dict, List, Any

# --- 用户指定配置 ---
MODEL_NAME = "Pro/deepseek-ai/DeepSeek-V3"
API_KEY = "sk-rxtfeeajhzggovvqowryvuresvyceokafnsfkuvfrojabyot"
API_BASE = "https://api.siliconflow.cn/v1"
CHAT_ENDPOINT = f"{API_BASE}/chat/completions"

# --- 运行配置 ---
CONCURRENCY = 15      # 并发请求数
INPUT_FILE = r"c:\Users\Administrator\Desktop\kemai\category_csv\成人奶粉.csv"
OUTPUT_FILE = r"c:\Users\Administrator\Desktop\kemai\ner_pipelines_by_category\ner_results_成人奶粉.csv"
CACHE_FILE = r"c:\Users\Administrator\Desktop\kemai\ner_pipelines_by_category\ner_cache_成人奶粉.json"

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

# --- 优化后的提示词 (奶粉/甜奶粉专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【奶粉】类商品标题进行NER识别，严格提取关键属性。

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
   - **核心冲突规避**：如果“甜味”、“高钙”等词汇已经是 **[品类]**（如“甜奶粉”、“高钙奶粉”）的一部分，则 **严禁** 再将其单独提取为 **[口味]** 或 **[功能特性]**。

3. **保持完整语义（避免拆分）**：
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：新希望、完达山、秦俑、伊利、蒙牛、雀巢、安佳、飞鹤、光明、红星、龙丹、海河、南山。
   - **[子品牌/系列]**：产品系列名。
     - 常见：蝶泉、阳坪、欣活、怡养、金装、中老年、学生。
   - **[品类]**：核心产品形态。
     - 常见：奶粉。
   - **[口味1]** / **[口味2]** / **[口味3]**：**指具体风味描述**。
     - 常见：甜、原味、甜味（若未包含在品类中）、香草、蜂蜜。
     - **注意**：如果标题中包含多个口味描述，依次填入。
   - **[加工工艺]**：
     - 常见：、配方、速溶。
   - **[认证/标准]**：认证/标准，如有机认证。
   - **[特性1]** / **[特性2]** / **[特性3]**：**指产品的特点、属性**。
     - 常见：营养、高钙、高铁、全脂、低脂、脱脂、无糖、富硒、多维、免疫、易吸收、加锌、加铁。
   - **[功能1]** / **[功能2]** / **[功能3]**：**指产品的功能功效**。
   - **[设计类型]**：如礼盒装。
   - **[套装/组合]**：如双罐装。
   - **[包装类型]**：如袋装、罐装、盒装、桶装、瓶装。
   - **[包装材质]**：如铁罐、塑料袋。
   - **[包装数量]**：如*2、x3、100g*3、整箱、5袋、2罐。
   - **[包装单位]**：如袋、罐、盒、桶、包、瓶。
   - **[规格]**：净含量（400g、350g、500g、1kg、900g等）。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：通常留空。
   - **[产地]**：产地。
   - **[等级]**：通常留空。
   - **[纯度]**：通常留空。
   - **[适用人群/对象]**：如中老年、学生、女士。
   - **[场景]**：如休闲、早餐、家庭、送礼。
   - **[型号]**：通常留空。

参考示例（Few-Shot）：
1. 「新希望蝶泉全脂甜奶粉400g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "新希望", "子品牌/系列": "蝶泉", "品类": "奶粉", 
       "口味1": "甜", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "全脂", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "400g", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

2. 「秦俑营养甜奶粉350g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "秦俑", "子品牌/系列": "", "品类": "奶粉", 
       "口味1": "甜", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "营养", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "350g", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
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
    
    # 检查缓存 (如果需要强制重跑可以注释掉这里，但为了效率还是保留，因为是新脚本，缓存应该是新的)
    if key in cache:
        await monitor.update()
        return {**item, **cache[key]}
    
    product_name = item.get('product_name', '') or item.get('name', '')
    barcode = item.get('barcode', '')
    
    if not product_name:
        await monitor.update()
        return item

    # 构造提示词
    prompt = PROMPT_TEMPLATE.format(product_name=product_name, barcode=barcode)
    
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.1,
        "top_p": 0.95,
        "frequency_penalty": 0,
        "max_tokens": 1024,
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
            async with session.post(CHAT_ENDPOINT, json=payload, headers=headers, timeout=30) as response:
                if response.status == 200:
                    result = await response.json()
                    content = result['choices'][0]['message']['content']
                    
                    try:
                        data = json.loads(content)
                        # 映射字段
                        processed_item = item.copy()
                        for cn_key, en_key in FIELD_MAP.items():
                            processed_item[en_key] = data.get(cn_key, "")
                        
                        # 更新缓存
                        cache[key] = {en_key: data.get(cn_key, "") for cn_key, en_key in FIELD_MAP.items()}
                        await monitor.update()
                        return processed_item
                    except json.JSONDecodeError:
                        print(f"JSON解析失败: {content}")
                else:
                    err_text = await response.text()
                    if response.status == 429: # Rate limit
                        await asyncio.sleep(2 * (retry_count + 1))
                    else:
                        print(f"API Error {response.status}: {err_text}")
        except Exception as e:
            print(f"Request failed: {e}")
            
        retry_count += 1
        await asyncio.sleep(1)

    await monitor.update()
    return item

async def main():
    print(f"Processing {INPUT_FILE}...")
    
    # 读取输入文件
    items = []
    try:
        with open(INPUT_FILE, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            items = list(reader)
    except Exception as e:
        print(f"Error reading input file: {e}")
        return

    print(f"Total items: {len(items)}")
    
    cache = load_cache()
    monitor = ProgressMonitor(len(items))
    
    async with aiohttp.ClientSession() as session:
        tasks = [process_item_impl(session, item, cache, monitor) for item in items]
        results = await asyncio.gather(*tasks)
    
    # 保存缓存
    save_cache(cache)
    
    # 写入结果
    try:
        with open(OUTPUT_FILE, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=OUTPUT_HEADER, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(results)
        print(f"\nDone! Results saved to {OUTPUT_FILE}")
    except Exception as e:
        print(f"Error writing output file: {e}")

if __name__ == "__main__":
    if sys.platform.startswith('win'):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
