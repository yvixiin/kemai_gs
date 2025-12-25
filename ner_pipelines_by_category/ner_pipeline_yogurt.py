#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
冷藏酸奶NER识别 - DeepSeek V3 优化版 (高并发单条模式)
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
INPUT_FILE = "test_yogurt.csv"
OUTPUT_FILE = "ner_results_yogurt.csv"
CACHE_FILE = "ner_cache_yogurt.json"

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

# --- 优化后的提示词 (冷藏酸奶专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【冷藏酸奶】类商品标题进行NER识别，严格提取关键属性。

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
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念（如“红丝绒蛋糕风味”）拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：光明、天友、蒙牛、伊利、君乐宝、卡士、简爱、乐纯、北海牧场、吾岛、认养一头牛、新希望、三元、完达山、卫岗、燕塘、明治、优诺。
   - **[子品牌/系列]**：产品系列名。
     - 常见：畅优、如实、莫斯利安、纯甄、安慕希、冠益乳、优益C、每日活菌、炭烧、0蔗糖、裸酸奶、简醇、畅轻、碧悠、纯享、健能。
   - **[品类]**：核心产品形态。
     - 常见：酸奶、发酵乳、风味发酵乳、酸牛奶、酸奶饮品、优酪乳、希腊酸奶、老酸奶、乳酸菌饮品、益生菌饮品。
   - **[口味]**：
     - 常见：原味、草莓、蔓越莓、红丝绒、茉莉、白桃、黄桃、燕麦、蓝莓、芒果、芦荟、红枣、芝士、巧克力、香草、椰子、海盐。
   - **[加工工艺]**：
     - 常见：净燃烧、浓缩、巴氏杀菌、慢发酵、炭烧。
   - **[功能特性]** / **[附加功能特性]**：
     - **兜底字段**。任何无法归类但具备描述性的词汇（如：0脂肪、低脂、无糖、活菌、益生菌、高蛋白、无添加、纯净、儿童、宝宝、早餐、代餐、以及其他未知描述）都放入这里。
   - **[包装类型]**：如罐装、听装、袋装、盒装等。
     - **注意**：单字“袋”通常是[包装单位]，**严禁**填入此字段。
   - **[包装数量]**：如*12、x6等（表示包装数量）。
   - **[包装单位]**：如桶、瓶、袋、罐等。
   - **[规格]**：如12g、50g、5L等（重量/体积）。
   - **[容量]**：如 1TB、300mAh等（存储/电池容量）。
   - **[尺寸]**：如160mm×200mm等。
   - **[颜色]**：如雅川青、黑色、白色等。
   - **[材质]**：如纯棉、不锈钢、塑料等。
   - **[等级]**：如一级、特级等。
   - **[场景]**：如家庭装、旅行装、餐饮装等。
   - **[型号]**：如FS928等。

参考示例（Few-Shot）：
1. 「光明畅优风味发酵乳原味100g*8」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "光明", "子品牌/系列": "畅优", "品类": "风味发酵乳", "口味": "原味", "附加口味": "", 
       "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "8", "包装单位": "", 
       "规格": "100g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「光明莫斯利安酸牛奶草莓蔓越莓纽约红丝绒蛋糕风」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "光明", "子品牌/系列": "莫斯利安", "品类": "酸牛奶", "口味": "草莓", "附加口味": "蔓越莓", 
       "加工工艺": "", "功能特性": "红丝绒蛋糕风", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "纽约", "等级": "", "场景": "", "型号": ""
   }}

3. 「天友净燃烧酸奶208g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "天友", "子品牌/系列": "净燃烧", "品类": "酸奶", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", 
       "规格": "208g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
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
            row = {
                "barcode": res.get('barcode', ''),
                "product_name": res.get('product_name', '') or res.get('name', '')
            }
            for k, v in FIELD_MAP.items():
                row[v] = res.get(k, '')
            writer.writerow(row)
            
    print(f"\n完成! 结果已保存至 {OUTPUT_FILE}")

if __name__ == "__main__":
    # Windows下aiohttp可能需要此策略
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    asyncio.run(main())
