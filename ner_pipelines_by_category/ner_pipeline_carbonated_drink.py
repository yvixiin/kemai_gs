#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
碳酸饮料NER识别 - DeepSeek V3 优化版 (高并发单条模式)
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
INPUT_FILE = "test_carbonated_drink.csv"
OUTPUT_FILE = "ner_results_carbonated_drink.csv"
CACHE_FILE = "ner_cache_carbonated_drink.json"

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

# --- 优化后的提示词 (碳酸饮料专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【碳酸饮料】类商品标题进行NER识别，严格提取关键属性。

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
   - **特别注意**：如果“袋”、“盒”、“桶”等词已经被提取为 **[包装单位]**，则 **绝不能** 再填入 **[包装类型]**。

3. **保持完整语义（避免拆分）**：
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：可口可乐、百事可乐、雪碧、芬达、七喜、美年达、健力宝、北冰洋、娃哈哈、非常、崂山、冰峰、大窑、屈臣氏、怡泉、元气森林、汉口二厂、峨眉雪、西凉、雪菲力。
   - **[子品牌/系列]**：产品系列名。
     - 常见：零度、极度、激浪、醒目、纤维+、微泡。
   - **[品类]**：核心产品形态。
     - 常见：碳酸饮料、汽水、可乐、苏打水、气泡水、沙示。
   - **[口味]**：
     - 常见：无糖、原味、柠檬味、橙味、苹果味、葡萄味、蜜桃味、荔枝味、姜味、香草味、樱桃味、西柚味、白桃味、卡曼橘味、莫吉托味。
   - **[加工工艺]**：
     - 常见：充气。
   - **[功能特性]** / **[附加功能特性]**：
     - **兜底字段**。任何无法归类但具备描述性的词汇（如：零卡、膳食纤维、含气、干姜、经典、怀旧、网红、以及其他未知描述）都放入这里。
   - **[包装类型]**：如罐装、听装、瓶装、玻璃瓶、摩登罐、迷你罐等。
     - **注意**：单字“袋”、“盒”、“桶”通常是[包装单位]，**严禁**填入此字段。
   - **[包装数量]**：如*12、x6、*24等（表示包装数量）。
   - **[包装单位]**：如桶、瓶、袋、罐、听、箱、排、组等。
   - **[规格]**：如330ml、500ml、2L、1.25L、200ml等（重量/体积）。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：通常留空。
   - **[等级]**：通常留空。
   - **[场景]**：如聚会、餐饮、运动等。
   - **[型号]**：通常留空。

参考示例（Few-Shot）：
1. 「西凉姜饮碳酸饮料姜味听装500ml*12」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "西凉", "子品牌/系列": "姜饮", "品类": "碳酸饮料", "口味": "姜味", "附加口味": "", 
       "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "听装", "包装数量": "12", "包装单位": "", 
       "规格": "500ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「娃哈哈非常可乐碳酸饮料500ml」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "娃哈哈", "子品牌/系列": "非常可乐", "品类": "碳酸饮料", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", 
       "规格": "500ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

3. 「雪菲力盐汽水柠檬味600ml」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "雪菲力", "子品牌/系列": "", "品类": "盐汽水", "口味": "柠檬味", "附加口味": "", 
       "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", 
       "规格": "600ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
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
async def process_item(session: aiohttp.ClientSession, item: Dict, cache: Dict, monitor: ProgressMonitor):
    key = get_cache_key(item)
    
    # 检查缓存
    if key in cache:
        await monitor.update()
        return {**item, **cache[key]}

    product_name = str(item.get('product_name', '')).strip()
    if not product_name:
        product_name = str(item.get('name', '')).strip()
        
    if not product_name:
        await monitor.update()
        return item

    # 构造Prompt
    prompt = PROMPT_TEMPLATE.format(product_name=product_name, barcode=item.get('barcode', ''))
    
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.0,
        "max_tokens": 512,
        "response_format": {"type": "json_object"}
    }

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }

    retry_count = 0
    max_retries = 5
    
    while retry_count < max_retries:
        try:
            async with session.post(CHAT_ENDPOINT, json=payload, headers=headers, timeout=30) as response:
                if response.status == 200:
                    result = await response.json()
                    content = result['choices'][0]['message']['content']
                    try:
                        parsed = json.loads(content)
                        # 结果写入缓存
                        cache[key] = parsed
                        await monitor.update()
                        return {**item, **parsed}
                    except json.JSONDecodeError:
                        print(f"JSON解析失败: {content}")
                        break
                elif response.status == 429:
                    retry_count += 1
                    wait_time = random.uniform(1, 3) * retry_count
                    print(f"Rate limit hit, retrying in {wait_time:.1f}s...")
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

async def main():
    # 读取输入
    items = []
    with open(INPUT_FILE, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        items = list(reader)
    
    print(f"共加载 {len(items)} 条数据")
    
    # 加载缓存
    cache = load_cache()
    monitor = ProgressMonitor(len(items))
    
    # 并发处理
    async with aiohttp.ClientSession() as session:
        tasks = [process_item(session, item, cache, monitor) for item in items]
        results = await asyncio.gather(*tasks)
    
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
                "product_name": res.get('product_name', '') or res.get('name', '')
            }
            # 填充提取字段
            for k, v in FIELD_MAP.items():
                row[v] = res.get(k, '')
            writer.writerow(row)
            
    print(f"\n完成! 结果已保存至 {OUTPUT_FILE}")

if __name__ == "__main__":
    # Windows下aiohttp可能需要此策略
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    asyncio.run(main())
