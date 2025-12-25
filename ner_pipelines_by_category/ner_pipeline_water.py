#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
瓶装水/饮用水NER识别 - DeepSeek V3 优化版 (高并发单条模式)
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
INPUT_FILE = "test_water.csv"
OUTPUT_FILE = "ner_results_water.csv"
CACHE_FILE = "ner_cache_water.json"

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

# --- 优化后的提示词 (水专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【瓶装水/饮用水】类商品标题进行NER识别，严格提取关键属性。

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
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念（如“天然弱碱性”）拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：农夫山泉、怡宝(C'estbon)、百岁山(Ganten)、娃哈哈、康师傅、冰露(Ice Dew)、恒大冰泉、景田、依云(Evian)、巴黎水(Perrier)、圣培露、屈臣氏(Watsons)、昆仑山、西藏5100、雀巢(Nestle)、崂山、可口可乐、泉阳泉、洞庭山、天地精华、今麦郎、农夫果园。
   - **[子品牌/系列]**：产品系列名。
     - 常见：茶π、东方树叶、力量帝、维他命水、优悦、纯悦、凉白开、喝开水、水霸王、长白山、莫涯泉。
   - **[品类]**：核心产品形态。
     - 常见：矿泉水、纯净水、天然水、饮用水、苏打水、气泡水、蒸馏水、白开水、熟水、山泉水、冰川水、雪山水。
   - **[口味]**：通常指风味（水类多为原味/无味，部分苏打水有口味）。
     - 常见：原味、柠檬味、青柠味、西柚味、蜜桃味、无糖、无味。
   - **[加工工艺]**：通常留空。
   - **[功能特性]** / **[附加功能特性]**：
     - **兜底字段**。任何无法归类但具备描述性的词汇（如：弱碱性、天然、含气、无气、低钠、母婴水、婴儿水、泡茶水、运动盖、学生水、加锌、富氢、小分子团、高端、进口、以及其他未知描述）都放入这里。
   - **[包装类型]**：如瓶装、桶装、罐装、袋装、箱装、整箱。
     - **注意**：单字“袋”通常是[包装单位]，**严禁**填入此字段。
   - **[包装数量]**：如*12、x24、12瓶、24支、整箱、1桶。
   - **[包装单位]**：如瓶、桶、箱、罐、包、提、排。
   - **[规格]**：如550ml、350ml、1.5L、4L、5L、12L、18.9L等（重量/体积）。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：如玻璃瓶、PET。
   - **[等级]**：通常留空。
   - **[场景]**：如会议、办公、家庭、户外、运动、泡茶。
   - **[型号]**：通常留空。

参考示例（Few-Shot）：
1. 「农夫山泉饮用天然水550ml/瓶」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "农夫山泉", "子品牌/系列": "", "品类": "饮用天然水", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "瓶装", "包装数量": "", "包装单位": "瓶", 
       "规格": "550ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「康师傅喝开水熟水饮用水550ml*12」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "康师傅", "子品牌/系列": "喝开水", "品类": "饮用水", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "熟水", "附加功能特性": "", "包装类型": "", "包装数量": "12", "包装单位": "", 
       "规格": "550ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

3. 「屈臣氏苏打汽水无糖330ml/罐」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "屈臣氏", "子品牌/系列": "", "品类": "苏打汽水", "口味": "无糖", "附加口味": "", 
       "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "罐装", "包装数量": "", "包装单位": "罐", 
       "规格": "330ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

4. 「伊利伊刻活泉火山低温活泉矿泉水520ml」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "伊利", "子品牌/系列": "伊刻活泉", "品类": "矿泉水", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "火山低温活泉", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", 
       "规格": "520ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

请返回单个JSON对象：
{{
    "id": "{barcode}",
    "企业": "", "品牌": "", "子品牌/系列": "", "品类": "",
    "口味1": "", "口味2": "", "口味3": "",
    "加工工艺": "", "认证/标准": "",
    "特性1": "", "特性2": "", "特性3": "",
    "功能1": "", "功能2": "", "功能3": "",
    "设计类型": "", "套装/组合": "",
    "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "",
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
